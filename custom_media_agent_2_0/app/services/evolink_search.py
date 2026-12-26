"""Read-only case browsing across V2 libraries. Creative retrieval stays in case_intelligence."""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache
from threading import Lock

from app.providers.evolinkai import EVOLINKAI_PROVIDER_ID
from app.repositories import repository
from app.schemas import EvolinkCaseSearchRequest, EvolinkCaseSearchResponse, PromptCase
from app.services.bootstrap import bootstrap_v2_repository
from app.services import case_discovery
from app.services.case_search_timing import mark
from app.services.case_intelligence import _case_has_facet, _case_summary, _excluded_by_risk
from app.services.evolink_search_terms import (
    GRID_LAYOUTS, ITEMIZED_FORMS, SUBTYPES, english_title_words, evidence_terms, fields_text,
    normalize, priced_entries, term_label, terms,
)
from app.services.structured_templates import get_structured_case, structured_case_references, structured_template_catalog

_CURSOR = re.compile(r"([a-f0-9]{20})\.([a-f0-9]{16})\.([1-9][0-9]{0,8})")
_QUERY_FILLER = re.compile(r"帮我(?:找|搜)|我想(?:找|做)|想找|找一下|适合|適合|一张|一張|一个|一個|类似|類似|风格|風格|设计|設計|的|关于|關於|模板|排版$|多一点|多一點")
_SECTION_LAYOUTS = {"layout.two columns", "layout.three columns"}
_RANKING_VERSION = "form-and-topic-v3"


_translations = case_discovery.translations


class CaseSearchCursorError(ValueError):
    def __init__(self, *, stale: bool = False):
        self.stale = stale


@dataclass(frozen=True)
class _CaseFields:
    case: PromptCase
    titles: set[str]
    weights: dict[str, int]
    group: str = ""
    listed_menu: bool = False

    @cached_property
    def display(self):
        # Bound to this published case, never to a user's query, upload or score.
        return _case_summary(self.case)

    def summary(self, *, why_selected: str, score: float | None = None):
        return self.display.model_copy(deep=True, update={"why_selected": why_selected, "score": score})


def _evidence(*values: str) -> set[str]:
    # Never form multiword aliases across independent fields.
    return set().union(*(evidence_terms(value) for value in values if value))


def _index_fields(case: PromptCase, *, group: str = "", source_title: str = "", shared_title: bool = False,
                  categories: tuple[str, ...] = (), slots: tuple[str, ...] = ()) -> _CaseFields:
    translations = _translations()
    titles = {normalize(s) for s in (case.title, translations.get(case.title)) if s}
    aliases = {normalize(s) for s in (source_title, translations.get(source_title)) if s}
    title_terms = _evidence(*titles)
    # Shared source headings describe whole collections. Keep them available
    # for direct lookup but do not mix their terms into individual cards.
    source = set() if shared_title else _evidence(*(aliases - titles))
    atoms = case.prompt_atoms
    subject = evidence_terms(fields_text(atoms.get("subject")))
    if not group:
        subject.update(term for term in terms(case.category) if term.startswith("subject."))
    layout = _evidence(fields_text(atoms.get("composition")), fields_text(case.visual_features.get("composition_type")))
    if (title_terms | layout) & _SECTION_LAYOUTS:
        layout.add("layout.multi panel")
    tags = categories if group else (case.category, *case.style_tags, *case.use_case_tags)
    metadata = _evidence(*tags, *(translations.get(name, "") for name in categories),
                         *(fields_text(atoms.get(key)) for key in (
                             "material_texture", "lighting", "color_palette", "mood", "style")))
    metadata.update(term for term in _evidence(*slots) if not term.startswith("layout."))
    summary = evidence_terms(case.summary)
    # A structured prompt contains synthetic coordinates for its 12x12 layout.
    # Search the published card and original source instead of those instructions.
    description = "" if group else case.raw_prompt[:4000]
    body = evidence_terms(description) if description else set()
    # A document may describe the list in its layout, while its primary
    # subject is the mascot, a dish or a product. A body-only mention also
    # needs an actual item layout and independent visual confirmation.
    listed_menu = ("subject.menu" in body and priced_entries(description) and any(
        {"subject.menu", "layout.grid"} <= evidence_terms(line)
        for line in re.split(r"[.!?\n。！？]", description)
    ))
    if any(priced_entries(text) for text in (case.summary, fields_text(atoms.get("composition")),
                                            fields_text(atoms.get("style"))) if text):
        layout.add("layout.price list")
    # Do not turn a reference prop, navigation menu, or a negative prompt into
    # a primary subject. Explicit grids in descriptions are layout evidence.
    primary = title_terms | subject | source
    if group or not any(term.startswith("subject.") for term in primary):
        primary.update(summary)
    else:
        for parent, children in SUBTYPES.items():
            if parent in primary:
                primary.update(summary & children)
    explicit_grid = (title_terms | layout) & GRID_LAYOUTS
    weights = {**dict.fromkeys(body, 1), **dict.fromkeys(summary, 2), **dict.fromkeys(metadata, 3), **dict.fromkeys(source, 4),
               **dict.fromkeys(subject | layout, 6), **dict.fromkeys(title_terms, 8)}
    for term in list(weights):
        if term.startswith("subject.") and term not in primary:
            del weights[term]
        elif term in GRID_LAYOUTS and explicit_grid and term not in explicit_grid:
            del weights[term]
        elif weights[term] == 1 and term.startswith(("purpose.", "style.")):
            del weights[term]
    return _CaseFields(case, titles | aliases, weights, group, listed_menu)


def _structured_fields() -> tuple[_CaseFields, ...]:
    refs = {row["source_id"]: row for row in structured_case_references()["cases"]}
    names = Counter(row["title"] for row in refs.values())
    fields = []
    for group in structured_template_catalog()["groups"]:
        for card in group["cases"]:
            case = get_structured_case(card["case_id"])
            if not case or not case.is_active:
                continue
            ref = refs.get(card["source_id"], {})
            source_title = ref.get("title", "")
            fields.append(_index_fields(
                case, group=group["id"], source_title=source_title, shared_title=names[source_title] > 1,
                categories=(group["title"], ref.get("category", "")),
                slots=tuple(card["replaceable"]),
            ))
    return tuple(fields)


def _one_edit(left: str, right: str) -> bool:
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right)) == 1
    short, long = sorted((left, right), key=len)
    if len(long) != len(short) + 1:
        return False
    index = next((i for i, (a, b) in enumerate(zip(short, long)) if a != b), len(short))
    return long[:index] + long[index + 1:] == short


class EvolinkCaseIndex:
    def __init__(self, cases: list[PromptCase], revision: str, *, indexed: tuple[_CaseFields, ...] = ()):
        self.catalog_revision = revision
        self.store_stamp: bytes | None = None
        self.raw_cases = {
            case.case_id: _index_fields(case)
            for case in cases
            if case.is_active and case.provider_id == EVOLINKAI_PROVIDER_ID and not case.case_id.startswith("case_structured_")
        }
        self.raw_cases.update((item.case.case_id, item) for item in indexed)
        self.cases = self.raw_cases.copy()
        self.sample_stamp = case_discovery.index_stamp()
        self.discovery = case_discovery.Discovery(self.cases, self.sample_stamp)
        self.revision = hashlib.sha256((_RANKING_VERSION + revision + self.discovery.version).encode()).hexdigest()[:20]
        self.index_version = max((item.case.index_version for item in self.cases.values()), default=None)
        self.postings: dict[str, set[str]] = defaultdict(set)
        self.titles: dict[str, set[str]] = defaultdict(set)
        self.case_ids = {key.casefold(): key for key in self.cases}
        self.title_words: dict[str, str] = {}
        for key, item in self.raw_cases.items():
            weights = self.discovery.validated_weights(key, item.weights)
            if weights != item.weights:
                self.cases[key] = replace(item, weights=weights)
            for title in sorted(item.titles):
                self.titles[title].add(key)
                self.title_words.update(english_title_words(title))
            for term in weights:
                self.postings[term].add(key)

    def _query_terms(self, query: str) -> set[str]:
        query_terms = terms(_QUERY_FILLER.sub(" ", query))
        missing = {term for term in query_terms if re.fullmatch(r"[a-z]{5,}", term) and term not in self.postings}
        for term in missing:
            matches = {key for word, key in self.title_words.items() if word.startswith(term)}
            if not matches:
                matches = {key for word, key in self.title_words.items() if _one_edit(term, word)}
            if len(matches) == 1:
                query_terms.difference_update({term})
                query_terms.update(matches)
        return query_terms

    def search(self, request: EvolinkCaseSearchRequest) -> EvolinkCaseSearchResponse:
        mark("index")
        offset, query_fingerprint = self._page_offset(request)
        def eligible(key):
            item = self.cases[key]
            return (_matches_filters(item.case, request) and self.discovery.allowed(key, request.visual_filters))

        def in_facet(item):
            return not request.facet or request.facet == "all" or (
                item.group == request.facet if item.group else _case_has_facet(item.case, request.facet))

        def related(rows):
            return [self.cases[key].summary(why_selected=reason) for key, reason in rows
                    if eligible(key) and in_facet(self.cases[key])]

        if request.similar_case_id or request.image_base64:
            def visible(key):
                library = "structured" if self.cases[key].group else "evolink"
                return request.library in ("all", library) and eligible(key) and in_facet(self.cases[key])

            rows = self.discovery.neighbors(request, visible)
            variants = self.discovery.variants(rows[0][0], visible) if rows and request.image_base64 else []
            return EvolinkCaseSearchResponse(
                cases=[], total=0, next_cursor=None, has_more=False, facets=[], index_version=self.index_version,
                first_match_variants=related([(key, "同款样图") for key in variants]),
                related_cases=related(rows), ranking_explanation="Visual references only. No exact matches requested.",
            )
        query = normalize(request.query_text)
        identifier = unicodedata.normalize("NFKC", request.query_text).strip().casefold()
        if re.fullmatch(r"#\d+", identifier):
            identifier = "case_structured_" + identifier[1:]
        exact_id = self.case_ids.get(identifier)
        is_case_id = identifier.startswith("case_")
        exact_titles = self.titles.get(query, set()) if not is_case_id else set()
        query_terms = self._query_terms(query) if query and not is_case_id else set()
        importance = {
            term: 1 + math.log1p(len(self.cases) / max(1, len(self.postings.get(term, ()))))
            for term in query_terms
        }
        if is_case_id:
            candidate_ids = {exact_id} if exact_id else set()
        elif not request.query_text.strip():
            candidate_ids = self.cases.keys()
        else:
            # Intersect every independent constraint, even if no case covers
            # the whole request. Weak matches must never expand the result set.
            lists = sorted((self.postings.get(term, set()) for term in query_terms), key=len)
            candidate_ids = set(exact_titles)
            if lists:
                candidate_ids.update(lists[0].intersection(*lists[1:]))
        ranked = []

        for key in candidate_ids:
            item = self.cases[key]
            if not eligible(key):
                continue
            exact = 2 if key == exact_id else int(key in exact_titles)
            present = query_terms.intersection(item.weights)
            coverage = sum(item.weights[t] >= 6 for t in present)
            score = sum(item.weights[term] * importance[term] for term in sorted(present))
            sample = self.discovery.assets.get(key)
            if sample and present:
                score += sum(importance[t] for t in sorted(sample.subjects & present))
            # Reusable price lists outrank single-offer examples even when
            # the latter mention the requested format in the headline.
            listed = bool(present & ITEMIZED_FORMS and "layout.price list" in item.weights)
            order = (-exact, not listed, -coverage, -score, -item.case.quality_score, key)
            ranked.append((order, exact, score, item, present))

        ranked.sort(key=lambda row: row[0])
        facets: Counter[str] = Counter()
        for _, _, _, item, _ in ranked:
            case = item.case
            facets.update({item.group} if item.group else {case.category, *case.style_tags, *case.use_case_tags} - {""})
        if request.facet and request.facet != "all":
            ranked = [row for row in ranked if in_facet(row[3])]

        total = len(ranked)
        end = offset + request.limit
        max_score = max(1.0, sum((9 if t.startswith("subject.") else 8) * w for t, w in importance.items()))
        suggestions = []
        if (request.related_limit and not offset and query and not is_case_id and not exact_titles
                and total < request.limit):
            suggestions = related(self.discovery.suggest(
                query, query_terms, importance, candidate_ids, request.related_limit,
                lambda key: eligible(key) and in_facet(self.cases[key]),
            ))
        return EvolinkCaseSearchResponse(
            related_cases=suggestions,
            cases=[
                item.summary(
                    score=1.0 if exact else round(min(0.9999, score / max_score), 4) if query else item.case.quality_score,
                    why_selected=_match_reason(exact, item, present),
                )
                for _, exact, score, item, present in ranked[offset:end]
            ],
            ranking_explanation="Exact ID or title first, then cases covering every search term, ranked by field evidence.",
            index_version=self.index_version, total=total, has_more=end < total,
            next_cursor=f"{self.revision}.{query_fingerprint}.{end}" if end < total else None,
            facets=[{"value": value, "count": count} for value, count in sorted(facets.items(), key=lambda pair: (-pair[1], pair[0]))],
        )

    def _page_offset(self, request: EvolinkCaseSearchRequest) -> tuple[int, str]:
        scope = [request.library, request.query_text.strip().casefold(), request.facet or "all", sorted(request.category_filters),
                 sorted(request.style_filters), sorted(request.use_case_filters), sorted(request.risk_filters),
                 sorted(set(request.visual_filters))]
        query_fingerprint = hashlib.sha256(json.dumps(scope, ensure_ascii=False).encode()).hexdigest()[:16]
        if not request.cursor:
            return 0, query_fingerprint
        match = _CURSOR.fullmatch(request.cursor)
        if not match or match[2] != query_fingerprint:
            raise CaseSearchCursorError()
        if match[1] != self.revision:
            raise CaseSearchCursorError(stale=True)
        return int(match[3]), query_fingerprint


def _matches_filters(case: PromptCase, request: EvolinkCaseSearchRequest) -> bool:
    return (
        (not request.category_filters or case.category in request.category_filters)
        and (not request.style_filters or bool(set(request.style_filters).intersection(case.style_tags)))
        and (not request.use_case_filters or bool(set(request.use_case_filters).intersection(case.use_case_tags)))
        and not _excluded_by_risk(request.risk_filters, case)
    )


def _match_reason(exact: int, item: _CaseFields, present: set[str]) -> str:
    if exact == 2:
        return "案例 ID 完全匹配"
    if exact == 1:
        return "标题完全匹配"
    matches = sorted(present, key=lambda term: (not term.startswith(("subject.", "layout.")), -item.weights[term], term))
    return "匹配 " + " · ".join(term_label(term) for term in matches[:4]) if matches else ""


_LOCK = Lock()
_index: EvolinkCaseIndex | None = None


def _structured_index() -> EvolinkCaseIndex:
    return _structured_snapshot(case_discovery.index_stamp())


@lru_cache(maxsize=1)
def _structured_snapshot(stamp) -> EvolinkCaseIndex:
    payload = [structured_template_catalog(), structured_case_references(), _translations()]
    revision = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:20]
    return EvolinkCaseIndex([], revision, indexed=_structured_fields())


@lru_cache(maxsize=1)
def _combined_index(ordinary: EvolinkCaseIndex) -> EvolinkCaseIndex:
    structured = _structured_index()
    revision = hashlib.sha256((ordinary.revision + structured.revision).encode()).hexdigest()[:20]
    combined = EvolinkCaseIndex([], revision, indexed=(*ordinary.raw_cases.values(), *structured.raw_cases.values()))
    combined.index_version = revision
    return combined


def _current_index() -> EvolinkCaseIndex:
    bootstrap_v2_repository(seed_cases=True)
    global _index
    with _LOCK:
        samples_changed = _index is None or _index.sample_stamp != case_discovery.index_stamp()
        stamp, raw = repository.active_case_search_snapshot(
            EVOLINKAI_PROVIDER_ID, None if samples_changed else _index.store_stamp,
        )
        if raw is None:
            return _index
        # Cursor identity stays content-based, even after a no-op publication.
        revision = hashlib.sha256("\n".join(raw).encode()).hexdigest()[:20]
        if samples_changed or _index.catalog_revision != revision:
            _index = EvolinkCaseIndex([PromptCase.model_validate_json(row) for row in raw], revision)
        _index.store_stamp = stamp
        return _index


def prewarm_evolink_search_index() -> int:
    index = _current_index()
    combined = _combined_index(index)
    case_discovery.prewarm()
    # The legacy profile cache is smaller than the combined catalog. Materialize
    # the public summaries once on the very snapshot that serves image searches,
    # off the request path. Scores, selection reasons and filters stay per request.
    for item in combined.cases.values():
        _ = item.display
    return len(index.cases)


def search_evolink_cases(request: EvolinkCaseSearchRequest) -> EvolinkCaseSearchResponse:
    if request.similar_case_id:
        # The chosen library limits results, not the case used as a visual reference.
        source = "structured" if request.similar_case_id.startswith("case_structured_") else "evolink"
        if source != request.library:
            return _combined_index(_current_index()).search(request)
    if request.library == "structured":
        return _structured_index().search(request)
    index = _current_index()
    return (_combined_index(index) if request.library == "all" else index).search(request)
