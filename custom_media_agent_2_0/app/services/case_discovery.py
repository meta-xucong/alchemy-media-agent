"""Versioned, precomputed V2 discovery data. Never changes creative retrieval or selected cases."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from app.config import settings
from app.services import case_vectors as vectors
from app.services.case_preview_urls import case_preview_asset_path
from app.services.evolink_search_terms import GRID_LAYOUTS, SUBTYPES, term_label
from app.services.structured_templates import DATA_DIR

logger = logging.getLogger(__name__)
INDEX = "case_search_v1.npz"
FORMAT = "clip-minilm-appearance-v1"

# Independent zero-shot decisions on the actual sample. Opposing prompts are
# scored in pairs, so scene type cannot force the font, composition or light.
PROBES = {
    "airy": ("a minimalist design with large empty space", "a busy full composition packed with detail"),
    "centered": ("a single centered subject, symmetrical composition", "an asymmetric scene with several subjects"),
    "overhead": ("flat lay photographed from directly above", "eye level front view photograph"),
    "softlight": ("soft diffused natural daylight", "dramatic hard lighting and sharp shadows"),
    "backlight": ("a backlit subject, light coming from behind", "a front lit subject"),
    "editorial": ("editorial magazine spread with typography", "a plain scene without typography"),
    "serif": ("elegant printed serif lettering on a poster", "bold sans serif typography on a poster"),
    "handwritten": ("handwritten calligraphy or playful handwritten notes", "machine printed lettering"),
    "illustrated": ("a drawing, illustrated artwork", "a realistic professional photograph"),
    "film": ("a vintage analog film photograph with film grain", "a clean digital graphic or product render"),
    "typography": ("a poster with prominent typography and text", "a photo without text"),
    "photography": ("a realistic photograph", "a stylized cartoon illustration"),
}
# These stable names also back the UI filters. Suggestions remain distinct
# from literal evidence, even when a visual classifier is very confident.
VISUAL = {
    "red": "红色 red", "orange": "橙色 orange", "yellow": "黄色 yellow", "green": "绿色 green",
    "blue": "蓝色 blue", "purple": "紫色 purple", "cream": "奶油色 米色 cream beige",
    "muted": "低饱和 柔和色调 muted pastel", "light": "浅色 明亮 bright light background",
    "dark": "暗调 深色 dark background", "airy": "极简 大面积留白 minimal negative space",
    "centered": "居中 中心构图 centered", "overhead": "俯拍 平铺 flat lay overhead",
    "softlight": "柔光 自然光 soft daylight", "backlight": "逆光 backlit",
    "editorial": "杂志排版 图文混排 magazine editorial typography", "film": "复古胶片 analog film",
    "serif": "宋体 衬线 serif", "handwritten": "手写字 handwritten", "illustrated": "插画 illustration",
    "photography": "写实摄影 photography", "typography": "文字排版 typography",
}
_ATTRIBUTES = {
    key: re.compile("|".join(r"\b" + re.escape(word) + r"\b" if word.isascii() else re.escape(word)
                            for word in words.split("|")))
    for key, words in {
        **{k: v.split()[0] + "|" + k for k, v in VISUAL.items()},
        "cream": "奶油色|米色|cream background|beige", "airy": "留白|minimal|airy|negative space",
        "dark": "深色|暗调|dark", "light": "浅色|明亮|bright", "muted": "低饱和|淡雅|muted|pastel",
        "centered": "居中|中心构图|centred|centered", "overhead": "俯拍|平铺|flat lay|overhead",
        "softlight": "柔光|自然光|soft light|natural light|diffused|daylight", "backlight": "逆光|backlit",
        "editorial": "杂志|图文混排|editorial|magazine", "serif": "宋体|衬线|serif",
        "handwritten": "手写|handwritten", "illustrated": "插画|illustration|illustrated",
        "film": "胶片|film", "photography": "摄影|photograph|photography",
    }.items()
}


def fingerprint(case):
    facts = [FORMAT, case.case_id, case.title, case.summary, case_preview_asset_path(case.preview_url),
             case.category, case.style_tags, case.use_case_tags, case.raw_prompt, case.prompt_atoms]
    return hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Sample:
    signature: str
    digest: str
    tags: frozenset[str]
    vision: np.ndarray
    text: np.ndarray
    appearance: np.ndarray


def read_samples(path):
    with np.load(path, allow_pickle=False) as arrays:
        if str(arrays["version"]) != FORMAT:
            raise ValueError("Wrong discovery format")
        keys = arrays["keys"]
        columns = [arrays[k] for k in ("signatures", "digests", "tags")]
        # Quantized rows lose unit length in the persisted float16 snapshot.
        features = [vectors.unit(arrays[k].astype(np.float32)) for k in ("vision", "text", "appearance")]
        for values, width in zip(features, (512, 384, 144)):
            if values.shape != (len(keys), width) or not np.isfinite(values).all():
                raise ValueError("Bad search vector")
        return {str(key): Sample(str(sig), str(digest), frozenset(str(tags).split()), v, t, a)
                for key, sig, digest, tags, v, t, a in zip(keys, *columns, *features, strict=True)}


def published_index():
    override = os.getenv("V2_SEARCH_INDEX")
    if override:
        return Path(override)
    local = settings.data_dir / INDEX
    return local if local.is_file() else DATA_DIR / INDEX


def index_stamp():
    path = published_index()
    try:
        return path, path.stat().st_mtime_ns
    except OSError:
        return path, 0


@lru_cache(maxsize=1)
def samples(path, stamp):
    try:
        return read_samples(path) if stamp else {}
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
        logger.warning("V2 visual index unavailable, retaining text search")
        return {}


def _classify(clip, axes):
    if axes is None:
        return set()
    margins = (axes @ clip).reshape(-1, 2)
    hits = {name for name, (positive, negative) in zip(PROBES, margins) if positive - negative > .012}
    if "typography" not in hits:
        hits -= {"serif", "handwritten"}
    return hits


def build_index(cases, read_photo, output, *, require_models=True, progress=None, before_publish=None):
    """Offline only. Do not publish a partial catalog if any required sample fails."""
    rows = {}
    baseline = output if output.is_file() else DATA_DIR / INDEX
    previous = read_samples(baseline) if baseline.is_file() and (require_models or baseline == output) else {}
    seen = {}
    pending = []
    labels = vectors.encode_text([text for pair in PROBES.values() for text in pair], labels=True)
    if require_models and labels is None:
        raise RuntimeError("Install the local search encoders before building the index")
    translations = json.loads((DATA_DIR / "search_titles_en.json").read_text(encoding="utf-8"))
    for case in sorted(cases, key=lambda c: c.case_id):
        if not case.is_active:
            continue
        key = case.case_id
        data = read_photo(case)
        sig, digest = fingerprint(case), hashlib.sha256(data).hexdigest()
        old = previous.get(key)
        if old and old.signature == sig and old.digest == digest and (not require_models or (old.text.any() and old.vision.any())):
            rows[key] = old
            seen[digest] = old
            continue
        if digest in seen:
            visual = seen[digest]
            tags, clip, appearance = visual.tags, visual.vision, visual.appearance
        else:
            image = vectors.decode_image(data, sample=True)
            appearance, tags = vectors.appearance(image)
            clip = vectors.encode_vision(image)
            if clip is None:
                if require_models:
                    raise RuntimeError("Missing image encoder")
                clip = np.zeros(512, dtype=np.float32)
            tags.update(_classify(clip, labels))
        seen[digest] = rows[key] = Sample(sig, digest, frozenset(tags), clip, np.zeros(384, np.float32), appearance)
        terms = [case.title, translations.get(case.title, ""), *(VISUAL[t] for t in sorted(tags)), case.summary[:220]]
        pending.append((key, " ".join(terms)))
        if progress and len(pending) % 100 == 0:
            progress(len(pending))
    for start in range(0, len(pending), 12):
        group = pending[start:start + 12]
        embeddings = vectors.encode_text([text for _, text in group])
        if embeddings is None:
            if require_models:
                raise RuntimeError("Missing language encoder")
            break
        for (key, _), vector in zip(group, embeddings, strict=True):
            rows[key].text[:] = vector
    if not rows:
        raise ValueError("Empty case index")
    if not pending and baseline == output and rows.keys() == previous.keys():
        return len(rows), 0
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        with temporary.open("wb") as file:
            np.savez_compressed(file, version=FORMAT, keys=list(rows), signatures=[r.signature for r in rows.values()],
                                digests=[r.digest for r in rows.values()], tags=[" ".join(sorted(r.tags)) for r in rows.values()],
                                **{k: np.asarray([getattr(r, k) for r in rows.values()], dtype=np.float16)
                                   for k in ("vision", "text", "appearance")})
        read_samples(temporary)
        if before_publish:
            before_publish()
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return len(rows), len(pending)


def _encode(encoder, value):
    # A missing or damaged optional encoder must not break ID or keyword search.
    try:
        return encoder(value)
    except Exception:
        logger.warning("Search encoder unavailable: %s", encoder.__name__)
        return None


def prewarm():
    if _encode(vectors.encode_text, ["design"]) is None:
        logger.warning("V2 search is using local metadata and sample features only")


class Discovery:
    def __init__(self, cases, stamp):
        self.cases = cases
        source = samples(*stamp)
        self.assets = {key: source[key] for key, item in cases.items()
                       if key in source and source[key].signature == fingerprint(item.case)}
        self.ids = list(self.assets)
        self.version = hashlib.sha256("".join(
            r.signature + r.digest + ",".join(sorted(r.tags)) for _, r in sorted(self.assets.items())
        ).encode()).hexdigest()
        self.positions = {key: i for i, key in enumerate(self.ids)}
        if self.ids:
            self.text = np.stack([row.text for row in self.assets.values()])
            self.vision = np.stack([row.vision for row in self.assets.values()])
            self.spatial = np.stack([row.appearance for row in self.assets.values()])

    def allowed(self, key, filters):
        return not filters or (key in self.assets and self.assets[key].tags.issuperset(filters))

    @staticmethod
    def _same_design(spatial, content):
        # Near-identical whole-frame palette AND edge layout, corroborated
        # by CLIP. A similar subject alone is not a duplicate.
        return (spatial >= .999) & (content >= .95)

    def variants(self, first, eligible):
        """Keep the alternative template IDs for the leading image without duplicating cards."""
        i = self.positions[first]
        near = self._same_design(self.spatial @ self.spatial[i], self.vision @ self.vision[i])
        digest = self.assets[first].digest
        return sorted(k for j, k in enumerate(self.ids) if k != first
                      and (near[j] or self.assets[k].digest == digest) and eligible(k))

    def _distinct(self, ranked, omitted, limit):
        seen = {self.assets[k].digest for k in omitted if k in self.assets}
        kept = [self.positions[k] for k in omitted if k in self.positions]
        output = []
        for _, key, reason in sorted(ranked, key=lambda row: (-row[0], row[1])):
            digest = self.assets[key].digest if key in self.assets else key
            if digest not in seen:
                if key in self.positions:
                    i = self.positions[key]
                    if kept and self._same_design(self.spatial[kept] @ self.spatial[i],
                                                  self.vision[kept] @ self.vision[i]).any():
                        continue
                    kept.append(i)
                output.append((key, reason))
                seen.add(digest)
                if len(output) >= limit:
                    break
        return output

    def neighbors(self, request, eligible):
        anchor = request.similar_case_id
        if anchor:
            if anchor not in self.assets:
                return []
            row = self.assets[anchor]
            visual, spatial = row.vision, row.appearance
        else:
            # Neither the request bitmap nor its vector enters any cache.
            image = vectors.query_image(request.image_base64)
            spatial, _ = vectors.appearance(image)
            visual = _encode(vectors.encode_vision, image)
        if not self.ids:
            return []
        scores = self.spatial @ spatial
        if visual is not None and visual.any():
            content = self.vision @ visual
            # When retrieving a resized original, prefer fidelity of the
            # complete frame to minor differences in the model's center crop.
            scores = np.where(self._same_design(scores, content), 1 + scores,
                              .72 * content + .28 * scores)
        ranked = [(float(scores[i]), key, "相似设计") for i, key in enumerate(self.ids)
                  if key != anchor and eligible(key)]
        return self._distinct(ranked, {anchor}, request.related_limit or min(request.limit, 24))

    def suggest(self, query, terms, importance, excluded, limit, eligible):
        if not terms:
            return []
        # Merge evidence per case before deduplication. Text similarity never
        # expands the strict result set, changes its counts, or affects paging.
        embedding = _encode(vectors.encode_text, [query[:500]]) if self.ids and self.text.any() else None
        similarities = self.text @ embedding[0] if embedding is not None else None
        semantic_floor = max(.42, float(similarities.mean() + 2.5 * similarities.std())) if similarities is not None else 1.
        total = sum(importance.values())
        ranked = []
        subjects = {t for t in terms if t.startswith("subject.")}
        family = {parent for parent, children in SUBTYPES.items() if subjects & children}
        layouts = terms & (GRID_LAYOUTS | {"layout.2x3", "layout.3x2"})
        visuals = {k for k, pattern in _ATTRIBUTES.items() if pattern.search(query)}
        best = {}
        for key, item in self.cases.items():
            if key in excluded or not eligible(key):
                continue
            i = self.positions.get(key)
            similarity = float(similarities[i]) if i is not None and similarities is not None else 0.
            matched = terms.intersection(item.weights)
            strong = subjects & matched
            visual_hits = visuals & self.assets[key].tags if key in self.assets else set()
            if subjects and not strong and not family.intersection(item.weights):
                continue
            if layouts and not layouts.intersection(item.weights) and (
                    not strong or GRID_LAYOUTS.intersection(item.weights)):
                continue
            if not matched and not visual_hits and similarity <= semantic_floor:
                continue
            overlap = sum(importance[t] * (.55 + .45 * item.weights[t] / 8) for t in sorted(matched)) / total
            score = .48 * overlap + .52 * similarity + .18 * bool(strong)
            score += .38 * len(visual_hits) / max(1, len(visuals))
            labels = sorted(matched, key=lambda t: (t not in strong, -item.weights[t], t))
            hints = list(map(term_label, labels[:3])) + [VISUAL[t].split()[0] for t in sorted(visual_hits)]
            reason = "相关参考" if not hints else "部分匹配 " + " · ".join(list(dict.fromkeys(hints))[:3])
            ranked.append((score, key, reason))
            for anchor in strong:
                if anchor not in best or score > best[anchor][0]:
                    best[anchor] = (score, key)
        if len(best) > 1:
            # A missing combination should offer at least one example per
            # subject before repeating the most common direction.
            first = {key for _, key in best.values()}
            ranked = [(score + 2 * (key in first), key, reason) for score, key, reason in ranked]
        return self._distinct(ranked, excluded, limit)
