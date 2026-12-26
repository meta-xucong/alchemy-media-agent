"""Versioned, precomputed V2 discovery data. Never changes creative retrieval or selected cases."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import zipfile
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from app.config import settings
from app.services import case_sample_evidence as evidence, case_vectors as vectors
from app.services.case_preview_urls import case_preview_asset_path
from app.services.case_search_timing import mark
from app.services.evolink_search_terms import (
    GRID_DIRECTIONS, GRID_LAYOUTS, ITEMIZED_FORMS, OUTPUT_FORMS, SUBTYPES, evidence_terms,
    priced_entries, supported_context, term_label,
)
from app.services.structured_templates import DATA_DIR

logger = logging.getLogger(__name__)
INDEX = "case_search_v2.npz"
FORMAT = "clip-minilm-appearance-v2"
_SAME_SPATIAL = .999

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
        "handwritten": "手写|手寫|书法|handwritten|handwriting|hand lettering|hand lettered|calligraphy",
        "illustrated": "插画|illustration|illustrated",
        "film": "胶片|film", "photography": "摄影|photograph|photography",
    }.items()
}


@lru_cache(maxsize=1)
def translations():
    return json.loads((DATA_DIR / "search_titles_en.json").read_text(encoding="utf-8"))


def fingerprint(case):
    facts = [FORMAT, case.case_id, case.title, case.summary, case_preview_asset_path(case.preview_url),
             case.category, case.style_tags, case.use_case_tags, case.raw_prompt, case.prompt_atoms,
             translations().get(case.title, "")]
    return hashlib.sha256(json.dumps(facts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Sample:
    signature: str
    digest: str
    tags: frozenset[str]
    vision: np.ndarray
    text: np.ndarray
    appearance: np.ndarray
    grid: str = ""
    clear_grid: bool = False
    subjects: frozenset[str] = frozenset()
    title_fit: float = 0.
    frame: np.ndarray | None = None


class _LegacyIndex(ValueError):
    """The previous binary schema has no spatial or caption checks."""


def read_samples(path):
    with np.load(path, allow_pickle=False) as arrays:
        if str(arrays["version"]) == "clip-minilm-appearance-v1":
            raise _LegacyIndex("Rebuild the legacy search index")
        if str(arrays["version"]) != FORMAT:
            raise ValueError("Wrong discovery format")
        keys = arrays["keys"]
        # Optional v2 column. Existing managed indexes remain readable until
        # the next refresh can backfill colors from the published originals.
        frames = arrays["frames"] if "frames" in arrays else None
        if frames is not None and (frames.shape != (len(keys), 16, 16, 3) or frames.dtype != np.uint8):
            raise ValueError("Bad sample colors")
        columns = [arrays[k] for k in ("signatures", "digests", "tags", "grids", "clear_grids", "subjects", "title_fit")]
        if not np.isfinite(columns[-1]).all() or len(set(keys)) != len(keys):
            raise ValueError("Invalid sample evidence")
        # Quantized rows lose unit length in the persisted float16 snapshot.
        features = [vectors.unit(arrays[k].astype(np.float32)) for k in ("vision", "text", "appearance")]
        for values, width in zip(features, (512, 384, 144)):
            if values.shape != (len(keys), width) or not np.isfinite(values).all():
                raise ValueError("Bad search vector")
        return {str(key): Sample(str(sig), str(digest), frozenset(str(tags).split()), v, t, a,
                                 str(grid), bool(clear), frozenset(str(subjects).split("|")) - {""}, float(fit),
                                 frames[i] if frames is not None else None)
                for i, (key, sig, digest, tags, grid, clear, subjects, fit, v, t, a)
                in enumerate(zip(keys, *columns, *features, strict=True))}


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
    if not stamp:
        return {}
    try:
        try:
            return read_samples(path)
        except _LegacyIndex:
            # A pinned pre-upgrade V2_SEARCH_INDEX must never make the new
            # evidence disappear. Discovery checks every catalog signature.
            logger.warning("Legacy search index, using matching bundled samples until rebuilt")
            return read_samples(DATA_DIR / INDEX)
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
    try:
        previous = read_samples(baseline) if baseline.is_file() and (require_models or baseline == output) else {}
    except _LegacyIndex:
        previous = {}
    seen = {}
    pending = []
    backfilled = False
    labels = vectors.encode_text([text for pair in PROBES.values() for text in pair], labels=True)
    if require_models and labels is None:
        raise RuntimeError("Install the local search encoders before building the index")
    captions = []
    for case in sorted(cases, key=lambda c: c.case_id):
        if not case.is_active:
            continue
        key = case.case_id
        captions.append(translations().get(case.title) or case.title)
        data = read_photo(case)
        sig, digest = fingerprint(case), hashlib.sha256(data).hexdigest()
        old = previous.get(key)
        if old and old.signature == sig and old.digest == digest and (not require_models or (old.text.any() and old.vision.any())):
            if old.frame is None:
                frame = (seen[digest].frame if digest in seen
                         else vectors.color_grid(vectors.decode_image(data, sample=True)))
                old = replace(old, frame=frame)
                backfilled = True
            rows[key] = old
            seen[digest] = old
            continue
        if digest in seen:
            visual = seen[digest]
            tags, clip, appearance = visual.tags, visual.vision, visual.appearance
            grid, clear = visual.grid, visual.clear_grid
            frame = visual.frame
        else:
            image = vectors.decode_image(data, sample=True)
            frame = vectors.color_grid(image)
            appearance, tags = vectors.appearance(image)
            grid, clear = evidence.grid_geometry(image)
            clip = vectors.encode_vision(image)
            if clip is None:
                if require_models:
                    raise RuntimeError("Missing image encoder")
                clip = np.zeros(512, dtype=np.float32)
            tags.update(_classify(clip, labels))
        seen[digest] = rows[key] = Sample(sig, digest, frozenset(tags), clip, np.zeros(384, np.float32),
                                          appearance, grid, clear, frame=frame)
        terms = [case.title, translations().get(case.title, ""), *(VISUAL[t] for t in sorted(tags)), case.summary[:220]]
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
    changed = bool(pending) or rows.keys() != previous.keys()
    if not changed and not backfilled and baseline == output:
        return len(rows), 0
    # Scores depend on the comparison population, including removed cases.
    # Never recalibrate an unchanged bundle on export. For a mixed refresh,
    # use the same precision for fresh and cached samples.
    if changed and labels is not None:
        stored = np.asarray([row.vision for row in rows.values()], dtype=np.float16)
        facts = evidence.calibrate(vectors.unit(stored.astype(np.float32)), captions)
        if facts is None and require_models:
            raise RuntimeError("Missing sample label encoder")
        if facts is not None:
            rows = {key: replace(row, subjects=subjects, title_fit=fit)
                    for (key, row), (subjects, fit) in zip(rows.items(), facts, strict=True)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        with temporary.open("wb") as file:
            np.savez_compressed(file, version=FORMAT, keys=list(rows), signatures=[r.signature for r in rows.values()],
                                digests=[r.digest for r in rows.values()], tags=[" ".join(sorted(r.tags)) for r in rows.values()],
                                grids=[r.grid for r in rows.values()],
                                clear_grids=[r.clear_grid for r in rows.values()],
                                frames=np.stack([r.frame for r in rows.values()]),
                                subjects=["|".join(sorted(r.subjects)) for r in rows.values()],
                                title_fit=[r.title_fit for r in rows.values()],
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
        self.version = hashlib.sha256(json.dumps([
            (r.signature, r.digest, sorted(r.tags), r.grid, r.clear_grid, sorted(r.subjects), r.title_fit)
            for _, r in sorted(self.assets.items())
        ]).encode()).hexdigest()
        # A shared preview alone is legitimate. Only discount an unsupported
        # caption when an alternative for these exact pixels is substantially
        # better grounded. A low score in isolation is inconclusive.
        best_caption = {}
        for key, row in self.assets.items():
            if row.digest not in best_caption or row.title_fit > self.assets[best_caption[row.digest]].title_fit:
                best_caption[row.digest] = key
        self.conflicts = set()
        for key, row in self.assets.items():
            other = best_caption[row.digest]
            if row.title_fit >= 2 or self.assets[other].title_fit < max(2.5, row.title_fit + 2):
                continue
            if not any(min(cases[x].weights.get(t, 0) for x in (key, other)) >= 4 for t in row.subjects):
                self.conflicts.add(key)
        self.positions = {key: i for i, key in enumerate(self.ids)}
        # One ordering per published anchor in this index only. Never retain
        # upload vectors, visibility predicates or a user's filtered page.
        self._tie_order = np.array(sorted(range(len(self.ids)), key=lambda i: (
            self.ids[i] in self.conflicts, self.ids[i]
        )), dtype=np.intp)
        self._catalog_order = lru_cache(maxsize=64)(self._order_for_anchor)
        if self.ids:
            self.text = np.stack([row.text for row in self.assets.values()])
            self.vision = np.stack([row.vision for row in self.assets.values()])
            self.spatial = np.stack([row.appearance for row in self.assets.values()])

    def validated_weights(self, key, raw):
        """Apply evidence only to discovery. IDs and full titles remain addressable."""
        sample = self.assets.get(key)
        if not sample:
            return raw
        if key in self.conflicts:
            return {}
        # A summary, slot or tag can describe a prop or an example. It
        # needs corroboration, unlike the authored title and primary subject.
        supported = set(sample.subjects)
        for parent, subtypes in SUBTYPES.items():
            if parent in sample.subjects and raw.get(parent, 0) >= 4:
                supported.update(subtypes.intersection(raw))
        weights = {term: weight for term, weight in raw.items()
                   if weight >= 4 or not term.startswith("subject.") or term in supported}
        if self.cases[key].listed_menu and "subject.menu" in sample.subjects:
            for term in ITEMIZED_FORMS:
                weights.setdefault(term, 2)
        counts = GRID_LAYOUTS.intersection(raw)
        named_grid = max(raw.get("layout.grid", 0), raw.get("layout.storyboard", 0)) >= 6
        if counts or (named_grid and sample.clear_grid):
            # Only accept a counted layout where there is both textual
            # intent and physical support. The pixels decide orientation.
            if counts:
                for term in GRID_LAYOUTS | GRID_DIRECTIONS | {"layout.grid", "layout.multi panel"}:
                    weights.pop(term, None)
            verified = evidence_terms(sample.grid)
            if verified and (not counts or counts.intersection(verified)):
                for term in verified:
                    weights[term] = max(6, raw.get(term, 0))
        return weights

    def allowed(self, key, filters):
        return not filters or (key in self.assets and self.assets[key].tags.issuperset(filters))

    @staticmethod
    def _same_design(spatial, content):
        # Near-identical whole-frame palette AND edge layout, corroborated
        # by CLIP. A similar subject alone is not a duplicate.
        return (spatial >= _SAME_SPATIAL) & (content >= .95)

    def variants(self, first, eligible):
        """Keep the alternative template IDs for the leading image without duplicating cards."""
        _, variants = self._catalog_order(first)
        return [key for key in variants if eligible(key)]

    def _distinct(self, ranked, omitted, limit):
        seen = {self.assets[k].digest for k in omitted if k in self.assets}
        kept = [self.positions[k] for k in omitted if k in self.positions]
        output = []
        for key, reason in ranked:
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

    def _published_copy(self, image, spatial):
        """Only reuse an indexed vector for a single unambiguous design."""
        scores = self.spatial @ spatial
        nearby = np.flatnonzero(scores >= _SAME_SPATIAL)
        if not len(nearby):
            return None
        colors = vectors.color_grid(image)
        hits = []
        for i in nearby:
            sample = self.assets[self.ids[i]]
            if sample.frame is None:
                return None
            if vectors.matches_colors(colors, sample.frame):
                hits.append(i)
        if not hits:
            return None
        best = min(hits, key=lambda i: (-scores[i], self.ids[i] in self.conflicts, self.ids[i]))
        row = self.assets[self.ids[best]]
        for i in hits:
            other = self.assets[self.ids[i]]
            if other.digest != row.digest and not self._same_design(
                    other.appearance @ row.appearance, other.vision @ row.vision):
                return None
        return self.ids[best]

    def _order_for_anchor(self, key):
        row = self.assets[key]
        order, near = self._visual_order(row.appearance, row.vision)
        variants = tuple(sorted(k for j, k in enumerate(self.ids)
                                if k != key and (near[j] or self.assets[k].digest == row.digest)))
        return order, variants

    def _visual_order(self, spatial, visual):
        scores = self.spatial @ spatial
        near = np.zeros(len(self.ids), dtype=bool)
        if visual is not None and visual.any():
            content = self.vision @ visual
            near = self._same_design(scores, content)
            # When retrieving a resized original, prefer fidelity of the
            # complete frame to minor differences in the model's center crop.
            scores = np.where(near, 1 + scores, .72 * content + .28 * scores)
        # Stable sorting preserves the original conflict flag and ID tiebreaks.
        return self._tie_order[np.argsort(-scores[self._tie_order], kind="stable")], near

    def neighbors(self, request, eligible):
        anchor = request.similar_case_id
        if not self.ids:
            if request.image_base64:
                vectors.query_image(request.image_base64)  # still validate the upload
            return []
        if anchor:
            if anchor not in self.assets:
                return []
            order, _ = self._catalog_order(anchor)
        else:
            # Neither the request bitmap nor its vector enters any cache.
            image = vectors.query_image(request.image_base64)
            mark("decode")
            spatial, _ = vectors.appearance(image)
            copy = self._published_copy(image, spatial)
            mark("reuse" if copy is not None else "features")
            if copy is not None:
                # Unlike an ID search, the matched card remains selectable.
                order, _ = self._catalog_order(copy)
            else:
                visual = _encode(vectors.encode_vision, image)
                mark("vision" if visual is not None else "novision")
                order, _ = self._visual_order(spatial, visual)
        ranked = (self.ids[i] for i in order)
        visible = ((key, "相似设计") for key in ranked if key != anchor and eligible(key))
        return self._distinct(visible, {anchor},
                              request.related_limit or min(request.limit, 24))

    def suggest(self, query, terms, importance, excluded, limit, eligible):
        if not terms:
            return []
        # Merge evidence per case before deduplication. Text similarity never
        # expands the strict result set, changes its counts, or affects paging.
        embedding = None
        if self.ids and self.text.any():
            mark("match")
            embedding = _encode(vectors.encode_text, [query[:500]])
            mark("text" if embedding is not None else "notext")
        similarities = self.text @ embedding[0] if embedding is not None else None
        semantic_floor = max(.42, float(similarities.mean() + 2.5 * similarities.std())) if similarities is not None else 1.
        total = sum(importance.values())
        ranked = []
        subjects = {t for t in terms if t.startswith("subject.") and t not in ITEMIZED_FORMS}
        family = {parent for parent, children in SUBTYPES.items() if subjects & children}
        layouts = terms & (GRID_LAYOUTS | GRID_DIRECTIONS)
        forms = terms & OUTPUT_FORMS
        if not forms and priced_entries(query):
            forms.add("layout.price list")
        visuals = {k for k, pattern in _ATTRIBUTES.items() if pattern.search(query)}
        best = {}
        for key, item in self.cases.items():
            if key in excluded or key in self.conflicts or not eligible(key):
                continue
            i = self.positions.get(key)
            similarity = float(similarities[i]) if i is not None and similarities is not None else 0.
            matched = terms.intersection(item.weights)
            strong = subjects & matched
            form_hits = forms.intersection(item.weights)
            sample = self.assets.get(key)
            visual_hits = visuals & sample.tags if sample else set()
            listed = bool(forms & ITEMIZED_FORMS and "layout.price list" in item.weights)
            # A picture of the requested topic cannot stand in for a list.
            # A different kind of list is reusable as a reference only.
            if forms & ITEMIZED_FORMS and not (form_hits & ITEMIZED_FORMS or listed):
                continue
            context = supported_context(subjects - strong, item.weights, sample.subjects) if sample else set()
            if context is None:
                continue
            # A visually verified subject may have a different name in
            # the catalog. Only offer that *reference* when the complete
            # requested grid and the card's own subject are also supported.
            visually_related = bool(subjects and layouts and layouts <= matched and sample
                                    and subjects <= sample.subjects
                                    and any(item.weights.get(t, 0) >= 4 for t in sample.subjects))
            if subjects and not (strong or form_hits or listed or context or visually_related
                                 or family.intersection(item.weights)):
                continue
            if layouts and not layouts.intersection(item.weights) and (
                    not strong or GRID_LAYOUTS.intersection(item.weights)):
                continue
            if not matched and not (context or listed or visual_hits) and similarity <= semantic_floor:
                continue
            overlap = sum(importance[t] * (.55 + .45 * item.weights[t] / 8) for t in sorted(matched)) / total
            score = .48 * overlap + .52 * similarity + .18 * bool(strong)
            score += .38 * len(visual_hits) / max(1, len(visuals))
            if sample:
                supported = subjects if visually_related else strong
                score += .18 * len(supported & sample.subjects) / max(1, len(subjects))
            evidence = matched | context | form_hits
            if listed:
                evidence.add("layout.price list")
            labels = sorted(evidence, key=lambda t: (t not in form_hits, t not in strong, -item.weights[t], t))
            hints = list(map(term_label, labels[:3])) + [VISUAL[t].split()[0] for t in sorted(visual_hits)]
            reason = "相关参考" if not hints else "部分匹配 " + " · ".join(list(dict.fromkeys(hints))[:3])
            # An explicitly requested document or grid is more reusable than
            # an unrelated format depicting the same topic. Similarity and
            # diversity only break ties within a given structural match.
            priority = (len(form_hits) + len(layouts & matched), listed)
            ranked.append((priority, score, key, reason))
            for anchor in strong:
                if anchor not in best or (priority, score) > best[anchor][:2]:
                    best[anchor] = (priority, score, key)
        first = {key for _, _, key in best.values()} if len(best) > 1 else set()
        ranked.sort(key=lambda r: (-r[0][0], not r[0][1], r[2] not in first, -r[1], r[2]))
        return self._distinct(((key, why) for _, _, key, why in ranked), excluded, limit)
