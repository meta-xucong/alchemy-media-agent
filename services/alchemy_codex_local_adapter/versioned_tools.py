"""HTTP MCP workbench for V1, V2, V3 and Alchemy Lab.

This module is intentionally an outlet: it knows public HTTP contracts and
safe transport rules, but imports no application service, provider, billing,
queue, or storage implementation.
"""
from __future__ import annotations

import base64
from hashlib import sha256
from http.client import HTTPException as HTTPClientError
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from uuid import uuid4
from urllib.request import HTTPRedirectHandler, Request

from .mcp_http import CATALOG_POOL, TASK_POOL, client_transport, request_json

if __package__ == "alchemy_api_mcp":
    from .alchemy_settlement import with_settlement
else:
    from alchemy_settlement import with_settlement

MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
_ID = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$"


def _tool(name: str, description: str, required: list[str], **properties: Any) -> dict:
    return {"name": name, "description": description, "inputSchema": {"type": "object", "additionalProperties": False, "required": required, "properties": properties}}


_TEXT = {"type": "string", "minLength": 1}
_ID_SCHEMA = {"type": "string", "pattern": _ID}
# Preset transport sizes mirror exact_canvas_size, never a pixel delivery lock.
_PRESET_SIZE = {"1:1": "1024x1024", "2:3": "1024x1536", "3:2": "1536x1024",
                "3:4": "1152x1536", "4:3": "1536x1152", "4:5": "1280x1600",
                "5:4": "1600x1280", "9:16": "864x1536", "16:9": "1536x864"}
_RATIO = {"type": "string", "enum": list(_PRESET_SIZE)}
_WORKBENCH_PRODUCT = {"type": "string", "enum": ["v1", "v2", "v3", "lab"]}
_V3_PATH = "/api/v3/creative-agent"
_IDS = {"type": "array", "items": _ID_SCHEMA}
_QUALITY = {"type": "string", "enum": ["auto", "low", "medium", "high"]}
_FORMAT = {"type": "string", "enum": ["png", "jpeg", "webp"]}
_INTENSITY = {"type": "string", "enum": ["swift", "balanced", "studio", "atelier"]}
_V2_TRANSFORM = {"type": "string", "enum": ["auto", "stable", "enhanced", "exploration"]}
_V2_VARIABLE_LABELS = {"subject": "替换主体", "style": "想要的感觉", "use_case": "使用场景"}
_LAB_QUALITY = {"type": "string", "enum": ["auto", "off", "balanced", "curated"]}
_LAB_ASPECT = {"1:1": "square", "2:3": "portrait", "3:2": "landscape"}
_LAB_SETTINGS = {
    "target_count": {"type": "integer", "minimum": 1, "maximum": 12},
    "generation_interval_seconds": {"type": "integer", "minimum": 0, "maximum": 60},
    "mode": {"type": "string", "enum": ["minimal", "product", "character", "poster", "scene", "material-series"]},
    "style_family": {"type": "string", "enum": ["film", "fashion", "product", "photography", "illustration", "graphic",
                                              "craft", "digital", "space", "material"]},
    "freshness": {"type": "string", "enum": ["high", "normal"]},
    "intent_director": {"type": "string", "enum": ["auto", "off"]},
    "seed": {"type": "integer", "minimum": 0, "maximum": 9007199254740991},
}
_V3_MODE = {"type": "string", "enum": ["auto", "selection_candidates", "delivery_suite", "creative_exploration", "format_layout_adaptation"]}
_V3_REFERENCE_SWITCHES = ("preserve_person_identity", "preserve_product_appearance", "preserve_scene_consistency")
_V3_BRAND_FIELDS = ("brand_or_project_name", "visual_tone")
_WEB_SELECTION_FIELDS = {
    "v1": {"work_intensity"}, "v2": {"prompt_transform_mode", *_V2_VARIABLE_LABELS},
    "v3": {*_V3_REFERENCE_SWITCHES, *_V3_BRAND_FIELDS}, "lab": set(_LAB_SETTINGS),
}
_SUBMISSION_ID = {
    "type": "string",
    "pattern": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89aAbB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$",
}
_SELECTION_PARAMETERS = _tool("", "", ["product"], product=_WORKBENCH_PRODUCT, aspect_ratio=_RATIO,
    template_case_id=_ID_SCHEMA, count={"type": "integer", "minimum": 1, "maximum": 10},
    selected_style_ids={"type": "array", "items": _ID_SCHEMA},
    images_per_style={"type": "integer", "minimum": 1, "maximum": 4},
    quality=_QUALITY, output_format=_FORMAT, quality_enhancement=_LAB_QUALITY,
    project_id=_ID_SCHEMA, variation_mode=_V3_MODE, work_intensity=_INTENSITY, prompt_transform_mode=_V2_TRANSFORM,
    **{key: _TEXT for key in (*_V2_VARIABLE_LABELS, *_V3_BRAND_FIELDS)},
    **{key: {"type": "boolean"} for key in _V3_REFERENCE_SWITCHES},
    **_LAB_SETTINGS)["inputSchema"]
_STRENGTH = {"type": "string", "enum": ["required", "strong", "soft"]}
_V1_INTENT = _tool("", "", ["asset_id", "role"], asset_id=_ID_SCHEMA,
    role={"type": "string", "enum": ["style_reference", "subject_reference", "logo_overlay", "portrait_identity",
                                    "background_reference", "composition_reference", "local_edit", "negative_reference"]},
    notes=_TEXT, priority={"type": "integer", "minimum": 1, "maximum": 100},
    strength={"type": "number", "minimum": 0, "maximum": 1},
    preservation={"type": "string", "enum": ["loose", "medium", "strict", "exact"]},
    consent=_tool("", "", [], **{field: {"type": "boolean"} for field in (
        "user_confirmed_rights", "portrait_identity_allowed", "logo_or_trademark_allowed", "commercial_use_allowed",
    )})["inputSchema"])["inputSchema"]
_V1_INTENTS = {"type": "array", "items": _V1_INTENT}
_V2_ROLE = {"type": "string", "enum": ["style_reference", "subject_reference", "logo_reference", "face_reference",
                                      "background_reference", "composition_reference", "color_reference", "negative_reference"]}
_V2_ASSET = _tool("", "", ["asset_id"], asset_id=_ID_SCHEMA, role=_V2_ROLE, notes=_TEXT,
    reference_mode={"type": "string", "enum": ["preserve", "replace_slot", "style_only", "extract_content", "avoid"]},
    constraint_strength=_STRENGTH)["inputSchema"]
_V2_ASSETS = {"type": "array", "items": _V2_ASSET}
_REFERENCE = _tool("", "", ["asset_id"], asset_id=_ID_SCHEMA,
    role={"type": "string", "enum": ["subject_reference", "product_reference", "logo_reference",
                                    "style_material_reference", "composition_reference", "negative_reference"]},
    constraint_strength=_STRENGTH,
    notes=_TEXT)["inputSchema"]
_SELECTION = _tool("", "", ["selection_id", "parameters"], selection_id=_SUBMISSION_ID,
                   settings_version={"type": "integer", "minimum": 2, "maximum": 2},
                   parameters=_SELECTION_PARAMETERS)["inputSchema"]
_VISUAL_FILTERS = ["red", "orange", "yellow", "green", "blue", "purple", "cream", "muted", "light", "dark",
                   "airy", "centered", "overhead", "softlight", "backlight", "editorial", "serif", "handwritten",
                   "illustrated", "film", "typography", "photography"]
_DISCOVERY_FIELDS = {
    "related_limit": {"type": "integer", "minimum": 0, "maximum": 24},
    "similar_case_id": {"type": "string", "pattern": "^case_[A-Za-z0-9_-]{1,123}$"},
    "image_base64": {"type": "string", "maxLength": 699052, "pattern": "^[A-Za-z0-9+/]+={0,2}$"},
    "visual_filters": {"type": "array", "items": {"type": "string", "enum": _VISUAL_FILTERS}, "maxItems": 8},
}

_SURFACES = {
    "v1": [
        _tool("alchemy_v1_create_session", "Create a V1 session. Save a UUID v4 selection_id first for receipt recovery.", ["project_id"], project_id=_ID_SCHEMA, title=_TEXT, selection_id=_SUBMISSION_ID),
        _tool("alchemy_v1_upload_asset", "Upload one explicitly selected local image to V1.", ["file_path", "user_confirmed_rights"], file_path=_TEXT, user_confirmed_rights={"type": "boolean"}, role={"type": "string"}),
        _tool("alchemy_v1_create_image_job", "May charge. Save a UUID v4 selection_id before submitting once. Use asset_ids or per-image asset_intents with role and notes. Never infer rights.",
              ["session_id", "prompt"], session_id=_ID_SCHEMA, prompt=_TEXT, asset_ids=_IDS, asset_intents=_V1_INTENTS,
              count={"type": "integer", "minimum": 1, "maximum": 10}, size={"type": "string"}, aspect_ratio=_RATIO, selection_id=_SUBMISSION_ID),
        _tool("alchemy_v1_get_image_job", "Read only. Pass job_id, or session_id and the original image selection_id. For an edit use source_job_id and selection_id. To recover only the original session pass session_selection_id alone.",
              [], job_id=_ID_SCHEMA, session_id=_ID_SCHEMA, source_job_id=_ID_SCHEMA,
              selection_id=_SUBMISSION_ID, session_selection_id=_SUBMISSION_ID),
        _tool("alchemy_v1_list_history", "List account-scoped V1 image history.", [], limit={"type": "integer", "minimum": 1, "maximum": 200}, offset={"type": "integer", "minimum": 0}),
        _tool("alchemy_v1_revise_image", "May charge. Save a new UUID v4 selection_id for this revision. On timeout look up source_job_id and this key. Never resubmit.", ["job_id", "output_id", "feedback"], job_id=_ID_SCHEMA, output_id=_ID_SCHEMA, feedback=_TEXT, selection_id=_SUBMISSION_ID),
    ],
    "v2": [
        _tool("alchemy_v2_create_creative_run", "For V2 uploads, templates or document reflow use this tool. "
              "Use asset_ids or assets with per-image role, notes and reference_mode. Only for editing one selected "
              "original, set edit_source_asset_id to that upload's ID in the same list. Omit it for new compositions. "
              "With references or a selection_id "
              "it queues one run. Poll the returned run_id. Never start a second image job for it.",
              ["user_prompt"], user_prompt=_TEXT, template_case_id=_ID_SCHEMA, count={"type": "integer", "minimum": 1, "maximum": 8},
              asset_ids=_IDS, assets=_V2_ASSETS, edit_source_asset_id=_ID_SCHEMA,
              selection_id=_SUBMISSION_ID, aspect_ratio=_RATIO),
        _tool("alchemy_v2_get_creative_run", "Read exactly one V2 creative run.", ["run_id"], run_id=_ID_SCHEMA),
        _tool("alchemy_v2_upload_asset", "Upload one explicitly selected local image to V2.", ["file_path"], file_path=_TEXT, role=_V2_ROLE, intended_use=_TEXT, constraint_strength=_STRENGTH),
        _tool("alchemy_v2_create_image_job", "Low-level V2 job for an already composed prompt. For document copy "
              "or template planning use alchemy_v2_create_creative_run. Save selection_id and reuse only with identical inputs.",
              ["prompt"], prompt=_TEXT, run_id=_ID_SCHEMA, count={"type": "integer", "minimum": 1, "maximum": 10},
              size=_TEXT, aspect_ratio=_RATIO, provider_hint=_TEXT, asset_ids=_IDS, assets=_V2_ASSETS, selection_id=_SUBMISSION_ID),
        _tool("alchemy_v2_get_image_job", "Read exactly one V2 image job.", ["job_id"], job_id=_ID_SCHEMA),
        _tool("alchemy_v2_list_history", "List account-scoped V2 image history.", [], limit={"type": "integer", "minimum": 1, "maximum": 200}, offset={"type": "integer", "minimum": 0}),
        _tool("alchemy_v2_search_cases", "Search V2 cases. Use library=all for both catalogs, structured for structured templates, "
              "or evolink (default) for original cases. Reuse query and filters with next_cursor. Set related_limit to "
              "return separate related_cases. For similar designs send similar_case_id or raw image_base64 (512 KiB max) "
              "without query or cursor. Image search lists alternative IDs for the top design in first_match_variants. "
              "Read only, never generates.", [],
              library={"type": "string", "enum": ["evolink", "structured", "all"]},
              query_text={"type": "string", "minLength": 0}, limit={"type": "integer", "minimum": 1, "maximum": 50},
              cursor={"type": "string", "maxLength": 64}, facet={"type": "string", "maxLength": 128}, **_DISCOVERY_FIELDS),
        _tool("alchemy_v2_get_case", "Read one V2 prompt case.", ["case_id"], case_id=_ID_SCHEMA),
    ],
    "lab": [
        _tool("alchemy_lab_list_modules", "List enabled Alchemy Lab modules.", []),
        _tool("alchemy_lab_list_styles", "List enabled Alchemy Lab styles.", []),
        _tool("alchemy_lab_search_styles", "Search Alchemy Lab styles.", [], query={"type": "string"}),
        _tool("alchemy_lab_upload_reference", "Upload one explicitly selected local Lab reference image.", ["file_path", "user_confirmed_rights"], file_path=_TEXT, user_confirmed_rights={"type": "boolean"}, role={"type": "string"}),
        _tool("alchemy_lab_create_session", "Create one Lab session. Pass uploaded references as reference_assets. "
              "Keep the same UUID v4 selection_id for the same task. On lost acknowledgement use alchemy_lab_get_session.",
              ["idea"], idea=_TEXT, selected_style_ids=_IDS, aspect_ratio=_RATIO, quality_enhancement=_LAB_QUALITY,
              images_per_style={"type": "integer", "minimum": 1, "maximum": 4}, selection_id=_SUBMISSION_ID,
              reference_assets={"type": "array", "items": _REFERENCE}, **_LAB_SETTINGS),
        _tool("alchemy_lab_get_session", "Read one Lab session by session_id OR recover a lost receipt by selection_id. Never writes.",
              [], session_id=_ID_SCHEMA, selection_id=_SUBMISSION_ID),
        _tool("alchemy_lab_list_history", "List account-scoped Alchemy Lab history, newest first. Use offset to read older records.", [], limit={"type": "integer", "minimum": 1, "maximum": 200}, offset={"type": "integer", "minimum": 0}),
        _tool("alchemy_lab_update_favorites", "Update favorites for one account-owned Lab session.", ["session_id", "variant_ids"], session_id=_ID_SCHEMA, variant_ids={"type": "array", "items": _ID_SCHEMA}),
    ],
}
VERSIONED_TOOL_SCHEMAS = [item for group in _SURFACES.values() for item in group]
VERSIONED_TOOL_SCHEMAS.insert(0, _tool("alchemy_list_capabilities", "List the API and MCP surfaces available to the authenticated account.", []))
WORKBENCH_IMAGE_TOOL = "alchemy_read_workbench_image"
VERSIONED_TOOL_SCHEMAS.extend([
    _tool("alchemy_get_balance", "Read the current wallet balance of the API key owner. "
          "Shared across products. Read only, no charge or generation.", []),
    _tool("alchemy_open_workbench",
          "Open the returned one-time URL now in the Codex browser. Uses the installed API key to open the visual "
          "workbench and grants read-only access. Does not submit work. Treat the URL as a private short-lived link.", []),
    _tool("alchemy_generate_workbench",
          "Only call after the user explicitly asks to generate in chat. Read the confirmed selection using the page "
          "tool alchemy_read_selection, or use the pasted selection. Pass it unchanged with the user's brief and "
          "user_confirmed=true. Reuse the same selection_id on receipt loss. Stop polling on polling_paused. "
          "Otherwise check alchemy_get_workbench_run for the original run, then use alchemy_read_workbench_image with rendition=both "
          "for each returned output and attach the native media in chat. For explicitly requested reference images, "
          "upload through the selected product's tool. Use asset_ids for V1/V2/V3, or for per-image purposes use "
          "V1 asset_intents, V2 assets (extract_content for source entries, style_only for style), LAB lab_reference_assets. "
          "For V2 edits only, set edit_source_asset_id to the chosen original in the same list. Never infer it from order. "
          "Use only one list and preserve ordering. Never infer consent. On LAB receipt loss use alchemy_lab_get_session "
          "by selection_id.", ["selection", "prompt", "user_confirmed"],
          selection=_SELECTION, prompt=_TEXT, user_confirmed={"type": "boolean"}, asset_ids=_IDS,
          asset_intents=_V1_INTENTS, assets=_V2_ASSETS, edit_source_asset_id=_ID_SCHEMA,
          lab_reference_assets={"type": "array", "items": _REFERENCE}),
    _tool("alchemy_get_workbench_run",
          "Read the original workbench run. Stop on polling_paused and ask the user to check the original payment. "
          "Only poll this same ID while neither paused nor terminal. Never resubmit for a missing result. "
          "For each terminal output, call alchemy_read_workbench_image with rendition=both and return the preview "
          "and original attachment to the user, including when the result needs review. "
          "Use run_id OR recover a lost receipt with the original selection_id (GET only). "
          "For V3 supply project_id when using an existing project or polling by run_id.",
          ["product"], product=_WORKBENCH_PRODUCT, run_id=_ID_SCHEMA, project_id=_ID_SCHEMA, session_id=_ID_SCHEMA, selection_id=_SUBMISSION_ID),
])
VERSIONED_TOOL_SCHEMAS.append(_tool(
    WORKBENCH_IMAGE_TOOL,
    "Read a generated V1, V2, V3 or LAB output. Use both for native preview plus original attachment in one result. "
    "Original saves the unchanged file in the configured local output directory "
    "and returns its path for the user; without that directory it returns an embedded resource.",
    ["product", "output_id"],
    product=_WORKBENCH_PRODUCT,
    output_id=_ID_SCHEMA,
    rendition={"type": "string", "enum": ["preview", "original", "both"]},
))
VERSIONED_TOOL_NAMES = frozenset(item["name"] for item in VERSIONED_TOOL_SCHEMAS)


class VersionedToolError(ValueError):
    def __init__(self, code: str, *, http_status: int | None = None, outcome_unknown: bool = False):
        super().__init__(code)
        self.code = code
        self.http_status = http_status
        self.outcome_unknown = outcome_unknown
        self.context: dict[str, Any] = {}

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "automatic_retry": False, **self.context}
        if self.http_status is not None:
            result["http_status"] = self.http_status
        if self.outcome_unknown:
            if self.context.get("product") == "lab" and "selection_id" in self.context:
                instruction = ("Use alchemy_lab_get_session with the same selection_id to recover the receipt. "
                               "A missing receipt is not proof of failure. Do not submit again.")
            elif self.context.get("product") == "v1" and "session_selection_id" in self.context:
                instruction = "Use alchemy_v1_get_image_job with only session_selection_id. This confirms the session only."
            elif self.context.get("product") == "v1" and "selection_id" in self.context and (
                    "session_id" in self.context or "source_job_id" in self.context):
                instruction = "Use alchemy_v1_get_image_job with this selection_id and session_id or source_job_id. Do not resubmit."
            elif "selection_id" in self.context:
                instruction = ("Use alchemy_get_workbench_run with product and the same selection_id. "
                               "Include the original project_id for an existing V3 project. Do not submit again.")
            else:
                instruction = "Do not repeat the write; query the existing resource first."
            result.update({"outcome_unknown": True, "instruction": instruction})
        elif self.code in {"workbench_run_id_mismatch", "workbench_delivery_unavailable"}:
            result["instruction"] = ("Keep the original receipt. Verify the operation and delivery on this same job. "
                                     "Do not generate again or substitute a different output.")
        elif self.code in {"workbench_original_integrity_failed", "workbench_original_verification_missing",
                           "workbench_original_save_failed", "workbench_output_already_exists"}:
            reason = {
                "workbench_original_verification_missing": "Check server version and original verification headers.",
                "workbench_original_save_failed": "Check free space, write access and local hard link support.",
                "workbench_output_already_exists": "Preserve the existing file and choose a different directory.",
            }.get(self.code, "The original failed verification.")
            result["instruction"] = (reason + " Retry alchemy_read_workbench_image with the same product, "
                                     "output_id and rendition=original. Do not generate again.")
        elif self.http_status == 401:
            result["instruction"] = "Use a valid Alchemy API key or existing account session."
        elif "retry_after_seconds" in self.context or self.context.get("read_failure") not in (None, "http_error"):
            wait = "Wait retry_after_seconds, then " if "retry_after_seconds" in self.context else ""
            tool = self.context.get("read_tool", "alchemy_get_workbench_run")
            result["instruction"] = f"{wait}Repeat {tool} with the same identifiers. Do not submit a new generation."
        return result


def _validate(value: Any, schema: dict[str, Any]) -> None:
    kind = schema.get("type")
    if kind == "object":
        valid = type(value) is dict and not (set(value) - set(schema.get("properties", {}))) and all(key in value for key in schema.get("required", []))
        if valid:
            for key, item in value.items():
                _validate(item, schema["properties"][key])
    elif kind == "array":
        valid = type(value) is list and schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value))
        if valid:
            for item in value:
                _validate(item, schema["items"])
    elif kind == "string":
        valid = (type(value) is str and len(value.strip()) >= schema.get("minLength", 1)
                 and len(value) <= schema.get("maxLength", len(value))
                 and (not schema.get("enum") or value in schema["enum"])
                 and (not schema.get("pattern") or re.fullmatch(schema["pattern"], value) is not None))
    elif kind == "integer":
        valid = type(value) is int and schema.get("minimum", value) <= value <= schema.get("maximum", value)
    elif kind == "number":
        valid = type(value) in (int, float) and schema["minimum"] <= value <= schema["maximum"]
    elif kind == "boolean":
        valid = type(value) is bool
    else:
        valid = True
    if not valid:
        raise VersionedToolError("versioned_tool_invalid_arguments")


def discovery_fields(args):
    fields = {key: args[key] for key in _DISCOVERY_FIELDS if key in args}
    for key, value in fields.items():
        _validate(value, _DISCOVERY_FIELDS[key])
    if ("similar_case_id" in fields or "image_base64" in fields) and (
        args.get("query_text", "").strip() or args.get("cursor") or {"image_base64", "similar_case_id"} <= fields.keys()
    ):
        raise VersionedToolError("invalid_case_reference", http_status=422)
    return fields


def _compact(value: Any) -> Any:
    blocked = {"password", "secret", "token", "api_key", "digest", "storage_path", "file_path", "authorization", "cookie"}
    if isinstance(value, list):
        return [_compact(item) for item in value]
    if not isinstance(value, dict):
        return value
    result: dict[str, Any] = {}
    for key, item in value.items():
        lowered = str(key).lower()
        if any(term in lowered for term in blocked):
            continue
        if key.endswith("_url") and isinstance(item, str) and not item.startswith(("/v1/", "/api/v2/", "/api/v3/", "/api/lab/", "http://", "https://")):
            continue
        result[key] = _compact(item)
    return result


def _check_references(product, args):
    allowed = {"v1": {"asset_ids", "asset_intents"}, "v2": {"asset_ids", "assets"},
               "v3": {"asset_ids"}, "lab": {"lab_reference_assets"}}
    supplied = {field for field in ("asset_ids", "asset_intents", "assets", "lab_reference_assets") if args.get(field)}
    if len(supplied) > 1 or not supplied.issubset(allowed[product]):
        raise VersionedToolError("workbench_reference_type_invalid")
    if source := args.get("edit_source_asset_id"):
        if product != "v2":
            raise VersionedToolError("workbench_reference_type_invalid")
        refs = args.get("assets") or args.get("asset_ids") or []
        if not any((item["asset_id"] if isinstance(item, dict) else item) == source for item in refs):
            raise VersionedToolError("v2_edit_source_unavailable")


_V2_BINDING_ERRORS = {
    "v2_edit_source_required": "Choose the original to edit and include its edit_source_asset_id. For a new composition describe the references without selecting an edit base.",
    "v2_edit_source_unavailable": "The edit_source_asset_id must be a ready V2 upload in this request.",
    "v2_reference_unavailable": "Check that all V2 references belong to this account and are ready.",
    "v2_reference_not_bound": "A required reference could not be attached. Keep the original run_id and contact support.",
}


def _reviewed_output(output_id, image):
    review = image.get("review") or image.get("visual_review") or (image.get("metadata") or {}).get("visual_review")
    verdict = review.get("review_status") or review.get("decision") if isinstance(review, dict) else None
    needs_review = {"ready": False, "pass": False, "needs_review": True, "failed": True}.get(verdict)
    return {"output_id": output_id, "review": review, "needs_review": needs_review}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class VersionedTools:
    def __init__(self, base_url: str, session_token: str, *, opener: Any = None, output_directory: str = ""):
        try:
            parsed = urlsplit(base_url)
            valid = parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment and parsed.path in {"", "/"} and (parsed.scheme == "https" or parsed.hostname in {"127.0.0.1", "localhost", "::1"})
        except ValueError:
            valid = False
        if not valid or any(ord(char) <= 32 for char in base_url):
            raise VersionedToolError("product_api_url_invalid")
        if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,8192}", session_token or ""):
            raise VersionedToolError("product_session_required")
        self.base_url = base_url.rstrip("/")
        self._token = session_token
        self._opener, self._ingress = client_transport(self.base_url, opener, _NoRedirect())
        self._catalog_opener = opener or CATALOG_POOL
        self._task_opener = opener or TASK_POOL
        self._output_directory = output_directory

    @classmethod
    def from_environment(cls) -> "VersionedTools":
        return cls(os.environ.get("ALCHEMY_PRODUCT_API_BASE_URL", ""), os.environ.get("ALCHEMY_PRODUCT_SESSION_TOKEN", ""),
                   output_directory=os.environ.get("ALCHEMY_WORKBENCH_OUTPUT_DIR", ""))

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None, *,
                 submission_id: str | None = None, timeout: int = 60) -> dict[str, Any]:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        request = Request(self.base_url + path, data=data, method=method, headers={"Accept": "application/json", "Content-Type": "application/json", "Authorization": "Bearer " + self._token})
        if submission_id is not None:
            request.add_header("Idempotency-Key", submission_id)
        return request_json(self._opener, request, timeout=timeout, limit=MAX_RESPONSE_BYTES,
                            error_type=VersionedToolError, token=self._token,
                            invalid_code="product_api_unavailable", catalog_opener=self._catalog_opener,
                            task_opener=self._task_opener)

    def _read_workbench_image(self, args: dict[str, Any]) -> dict[str, Any]:
        if args.get("rendition") == "both":
            preview = self._read_workbench_image({**args, "rendition": "preview"})["content"]
            original = self._read_workbench_image({**args, "rendition": "original"})["content"]
            return {"content": [original[0], preview[1], original[1]]}
        product, output_id = args["product"], args["output_id"]
        original = args.get("rendition", "preview") == "original"
        if product == "v2":
            path = (f"/api/v2/outputs/{output_id}/download?direct=true" if original
                    else f"/api/v2/image/history/{output_id}/preview")
        else:
            prefix = {"v1": "/v1", "v3": _V3_PATH, "lab": "/api/lab"}[product]
            variant = "download" if original else "preview"
            path = f"{prefix}/outputs/{output_id}/{variant}"
        request = Request(self.base_url + path, headers={
            "Authorization": "Bearer " + self._token,
            "Accept": "image/png, image/jpeg, image/webp",
        })
        if original:
            request.add_header("X-Alchemy-Verify-Original", "1")
        mime_extensions = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
        for attempt in range(2):
            try:
                with self._opener.open(request, timeout=30) as response:
                    if original:
                        if getattr(response, "status", 200) != 200 or "Content-Range" in response.headers:
                            raise VersionedToolError("workbench_original_integrity_failed")
                        size = response.headers.get("X-Alchemy-Original-Bytes")
                        digest = response.headers.get("X-Alchemy-Original-SHA256")
                    mime = response.headers.get_content_type()
                    if mime not in mime_extensions:
                        raise VersionedToolError("workbench_image_type_invalid")
                    advertised = response.headers.get("Content-Length", "")
                    expected = int(advertised) if advertised.isascii() and advertised.isdecimal() else None
                    if expected is not None and expected > MAX_RESPONSE_BYTES:
                        raise VersionedToolError("workbench_image_too_large")
                    content = response.read(MAX_RESPONSE_BYTES + 1)
                    if expected is not None and len(content) != expected:
                        raise HTTPClientError("incomplete image")
                break
            except HTTPError as exc:
                try:
                    if original and exc.code == 502:
                        # A rejected original is conclusive, unlike a transport outage.
                        try:
                            body = json.loads(exc.read(65536).decode("utf-8"))
                        except (OSError, ValueError, HTTPClientError):
                            body = None
                        if isinstance(body, dict) and any(
                            isinstance(item, dict) and item.get("code") == "original_image_invalid"
                            for item in (body.get("diagnostic"), body.get("detail"))
                        ):
                            raise VersionedToolError("workbench_original_integrity_failed", http_status=502) from None
                finally:
                    exc.close()
                if attempt == 0 and exc.code in {408, 502, 503, 504}:
                    continue
                raise VersionedToolError("workbench_image_unavailable", http_status=exc.code) from None
            except (URLError, OSError, HTTPClientError):
                if attempt == 1:
                    raise VersionedToolError("workbench_image_unavailable") from None
        if len(content) > MAX_RESPONSE_BYTES:
            raise VersionedToolError("workbench_image_too_large")
        signatures = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff", "image/webp": b"RIFF"}
        if not content.startswith(signatures[mime]) or (mime == "image/webp" and content[8:12] != b"WEBP"):
            raise VersionedToolError("workbench_image_type_invalid")
        receipt = {"product": product, "output_id": output_id, "rendition": "original" if original else "preview",
                   "bytes": len(content)}
        if original:
            if not size or not digest:
                raise VersionedToolError("workbench_original_verification_missing")
            complete = {
                "image/png": content.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82"),
                "image/jpeg": content.endswith(b"\xff\xd9"),
                "image/webp": int.from_bytes(content[4:8], "little") == len(content) - 8,
            }
            if not complete[mime] or size != str(len(content)) or digest != sha256(content).hexdigest():
                raise VersionedToolError("workbench_original_integrity_failed")
            receipt["sha256"] = digest
            filename = output_id + "." + mime_extensions[mime]
            if self._output_directory:
                saved = self._save_workbench_original(product, filename, content)
                receipt.update(saved_original=str(saved), instruction="Attach this exact local file using an absolute Markdown file link.")
                media = {"type": "resource_link", "uri": saved.as_uri(), "name": filename, "mimeType": mime}
            else:
                media = {"type": "resource", "resource": {
                    "uri": f"alchemy://original/{product}/{filename}", "mimeType": mime,
                    "blob": base64.b64encode(content).decode("ascii"),
                }}
        else:
            media = {"type": "image", "mimeType": mime, "data": base64.b64encode(content).decode("ascii")}
        return {"content": [{"type": "text", "text": json.dumps(receipt)}, media]}

    def _save_workbench_original(self, product: str, filename: str, content: bytes) -> Path:
        directory = Path(self._output_directory)
        if not directory.is_absolute() or str(directory).startswith(("\\\\", "//")):
            raise VersionedToolError("workbench_output_directory_invalid")
        try:
            directory = directory.resolve(strict=True)
            if not directory.is_dir():
                raise ValueError
            path = directory / (product + "-" + filename)
            stream = NamedTemporaryFile(dir=directory, suffix=".part", delete=False)
            temporary = Path(stream.name)
            try:
                with stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                if temporary.read_bytes() != content:
                    raise VersionedToolError("workbench_original_save_failed")
                try:
                    # Publish only the verified bytes, never replace an existing destination.
                    os.link(temporary, path)
                except FileExistsError:
                    if (path.is_symlink() or not path.is_file()
                            or path.stat().st_size != len(content) or path.read_bytes() != content):
                        raise VersionedToolError("workbench_output_already_exists") from None
            finally:
                temporary.unlink(missing_ok=True)
        except (OSError, ValueError) as exc:
            if isinstance(exc, VersionedToolError):
                raise
            raise VersionedToolError("workbench_original_save_failed") from None
        return path

    def _upload(self, *, path: str, args: dict[str, Any], consent_key: str | None = None) -> dict[str, Any]:
        file_path = Path(args["file_path"])
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(file_path.suffix.lower())
        try:
            if not file_path.is_absolute() or str(file_path).startswith(("\\\\", "//")) or not mime or not file_path.is_file():
                raise ValueError
            content = file_path.read_bytes()
            signature_ok = content.startswith(b"\x89PNG\r\n\x1a\n") if mime == "image/png" else content.startswith(b"\xff\xd8\xff") if mime == "image/jpeg" else content[:4] == b"RIFF" and content[8:12] == b"WEBP"
            if not content or len(content) > MAX_UPLOAD_BYTES or not signature_ok:
                raise ValueError
        except (OSError, ValueError):
            raise VersionedToolError("product_upload_file_invalid") from None
        payload: dict[str, Any] = {"filename": file_path.name, "mime_type": mime, "size_bytes": len(content)}
        for key in ("intended_use", "constraint_strength"):
            if key in args:
                payload[key] = args[key]
        if "role" in args:
            payload["declared_role" if path.startswith("/v1/") else "role"] = args["role"]
        if consent_key:
            payload["consent"] = {"user_confirmed_rights": bool(args[consent_key])}
        # V1 creates an upload ticket at an action URL. Content and completion
        # belong to the asset resource, regardless of the returned upload URL.
        ticket = path + "/upload-url" if path == "/v1/assets" else path
        created = self._request("POST", ticket, payload)
        asset_id = created.get("asset_id")
        if not isinstance(asset_id, str) or not re.fullmatch(_ID, asset_id):
            raise VersionedToolError("product_api_response_invalid", outcome_unknown=True)
        try:
            if created.get("status") not in {None, "upload_requested"}:
                return _compact(created)
            stored = self._request("PUT", f"{path}/{asset_id}/content", {"content_base64": base64.b64encode(content).decode("ascii"), "mime_type": mime})
            if stored.get("status") in {"failed", "rejected", "scan_failed", "normalize_failed", "analysis_failed"}:
                return _compact(stored)
            completed = self._request("POST", f"{path}/{asset_id}/complete", {})
            if path == "/v1/assets":
                if completed.get("id", asset_id) != asset_id or completed.get("asset_id", asset_id) != asset_id:
                    raise VersionedToolError("product_api_response_invalid", outcome_unknown=True)
                completed["asset_id"] = asset_id
            return _compact(completed)
        except VersionedToolError as exc:
            exc.context["asset_id"] = asset_id
            raise

    def _submit_with_receipt(self, product, path, payload, key):
        key = (key or str(uuid4())).lower()
        try:
            if product == "v2" and path in ("/api/v2/creative/runs", "/api/v2/image/jobs"):
                result = self._direct_v2(path, payload, key)
            else:
                result = self._request("POST", path, payload, submission_id=key)
            if product == "lab":
                self._receipt_id((result.get("session") or {}).get("id"))
            else:
                self._receipt_id(result.get("job_id" if path == "/api/v2/image/jobs" else "run_id"))
        except VersionedToolError as exc:
            exc.context.update(product=product, selection_id=key)
            # Direct V2 already recovers inside _direct_v2. Never change modes.
            if self._ingress and exc.outcome_unknown and (product == "lab" or path.endswith("/runs/async")):
                try:
                    receipt = self._request("GET", ("/api/lab/rare-style-explorer/submissions/" if product == "lab"
                                                   else "/api/v2/creative/submissions/") + key, timeout=8)
                    if product == "lab":
                        self._workbench_run(product, receipt)
                    else:
                        self._receipt_id(receipt.get("run_id"))
                    return {**receipt, "selection_id": key}
                except VersionedToolError:
                    pass
            raise
        return {**result, "selection_id": key}

    def _direct_v2(self, path, payload, key):
        """One write. Recover a missing receipt, then read only its bound resource."""
        image = path.endswith("/image/jobs")
        field = "job_id" if image else "run_id"
        try:
            row = self._request("POST", path, payload, submission_id=key)
        except VersionedToolError as failure:
            if not failure.outcome_unknown:
                raise
            try:
                row = self._request("GET", "/api/v2/creative/submissions/" + key, timeout=8)
            except VersionedToolError:
                raise failure from None
            if row.get("run_id" if image else "job_id") is not None:
                raise VersionedToolError("workbench_run_id_mismatch", outcome_unknown=True)
            row = {field: self._receipt_id(row.get(field)), "status": "queued"}
        identifier = self._receipt_id(row.get(field))
        if row.get("status") == "queued":
            # Do not tie the MCP tool's lifetime to a multi-minute generation.
            # A failed status read must not discard a verified receipt.
            try:
                current = self._request("GET", path + "/" + identifier, timeout=8)
            except VersionedToolError as exc:
                if exc.http_status is not None and exc.http_status < 500 and exc.http_status not in (408, 429):
                    exc.context.update({field: identifier})
                    raise
                row = {**row, "read_error": exc.code}
            else:
                if current.get(field) != identifier or not current.get("status"):
                    raise VersionedToolError("workbench_run_id_mismatch", outcome_unknown=True)
                row = current
        if row.get("status") == "pending_confirmation":
            return {**row, "polling_paused": True,
                    "follow_up": "Keep the original ID for manual verification. Do not resubmit."}
        if row.get("status") in {"queued", "planning", "retrieving_cases", "composing_prompt",
                                "safety_checking", "running", "generating", "reviewing"}:
            tool = "alchemy_v2_get_image_job" if image else "alchemy_v2_get_creative_run"
            return {**row, "follow_up": f"Poll {tool} with the original {field} until terminal or polling_paused. Do not resubmit."}
        return row

    def _v2_job_inputs(self, args):
        # A low-level job has no creative run to resolve IDs. Use only ready
        # uploads visible to this account. No client URLs or storage paths.
        images = []
        for ref in args.get("assets") or [{"asset_id": item} for item in args.get("asset_ids", [])]:
            asset_id = ref["asset_id"]
            uploaded = self._request("GET", f"/api/v2/uploads/{asset_id}")
            if uploaded.get("asset_id") != asset_id or uploaded.get("status") != "ready":
                raise VersionedToolError("v2_reference_not_ready")
            role = ref.get("role") or uploaded.get("role") or (uploaded.get("brief") or {}).get("role") or "subject_reference"
            _validate(role, _V2_ROLE)
            images.append({
                "asset_id": asset_id, "mime_type": uploaded.get("mime_type"), "role": role,
                "role_source": "user_explicit" if ref.get("role") else uploaded.get("role_source", "system_suggestion"),
                "constraint_strength": ref.get("constraint_strength") or uploaded.get("constraint_strength") or "strong",
                "reference_mode": ref.get("reference_mode") or uploaded.get("reference_mode") or "preserve",
                "prompt_instruction": ref.get("notes", ""), "provider_input_required": True,
                "reference_index": len(images) + 1,
            })
        return images

    def _generate_workbench(self, args):
        if not args["user_confirmed"]:
            raise VersionedToolError("workbench_generation_requires_instruction")
        selection = args["selection"]
        key, params = selection["selection_id"].lower(), selection["parameters"]
        web_settings = selection.get("settings_version") == 2
        product = params["product"]
        ratio = {"aspect_ratio": params["aspect_ratio"]} if "aspect_ratio" in params else {}
        _check_references(product, args)
        assets = args.get("assets") or args.get("asset_ids", [])
        references = args.get("lab_reference_assets", [])
        allowed = {
            "v1": {"count", "quality", "output_format"},
            "v2": {"count", "template_case_id"},
            "v3": {"count", "project_id", "variation_mode"},
            "lab": {"selected_style_ids", "images_per_style", "quality_enhancement"},
        }
        allowed_fields = allowed[product] | (_WEB_SELECTION_FIELDS[product] if web_settings else set())
        count = params.get("count", 0)
        limit = {"v1": 10, "v2": 4 if web_settings else 8, "v3": 4}.get(product)
        if (set(params) - {"product", "aspect_ratio"} - allowed_fields
                or limit is not None and not 1 <= count <= limit):
            raise VersionedToolError("workbench_selection_invalid")
        size = _PRESET_SIZE.get(params.get("aspect_ratio"))
        if product == "v2":
            case_id = params.get("template_case_id")
            payload = {"user_prompt": args["prompt"], "output": {"count": count, **ratio}}
            if case_id:
                payload.update(template_case_id=case_id, mode_hint="template_customize")
            if web_settings:
                variables = [label + "：" + params[field].strip() for field, label in _V2_VARIABLE_LABELS.items() if field in params]
                output = {"count": count, "quality": "high", "output_format": "png", "provider_hint": "auto"}
                if size:
                    output["aspect_ratio"] = size
                if (transform := params.get("prompt_transform_mode", "auto")) != "auto":
                    output["prompt_transform_mode"] = transform
                payload.update(output=output, user_prompt="\n".join([args["prompt"].strip(), *variables]),
                               mode_hint="template_customize" if case_id else "smart_enhance", template_case_id=case_id)
            if assets:
                payload["assets"] = assets
            if args.get("edit_source_asset_id"):
                payload["edit_source_asset_id"] = args["edit_source_asset_id"]
            path = "/api/v2/creative/runs/async"
        elif product == "lab":
            styles, per_style = params.get("selected_style_ids", []), params.get("images_per_style", 0)
            count = len(styles) * per_style
            if len(styles) > 8 or len(set(styles)) != len(styles):
                raise VersionedToolError("workbench_lab_selection_invalid")
            payload = {"idea": args["prompt"], "selected_style_ids": styles,
                       "images_per_style": per_style, "target_count": count, **ratio}
            if web_settings:
                target = params.get("target_count", 0)
                if not per_style or not target or (styles and target > count):
                    raise VersionedToolError("workbench_lab_selection_invalid")
                payload.update({field: params[field] for field in _LAB_SETTINGS if field in params})
                payload.update(aspect_ratio=_LAB_ASPECT.get(params.get("aspect_ratio"), params.get("aspect_ratio", "square")),
                               avoid_generic=True, reference_mode="guided" if references else "off")
            elif not 1 <= count <= 24:
                raise VersionedToolError("workbench_lab_selection_invalid")
            if "quality_enhancement" in params:
                payload["quality_enhancement"] = params["quality_enhancement"]
            if references:
                payload["reference_assets"] = references
            path = "/api/lab/rare-style-explorer/sessions"
        try:
            if product == "v1":
                session = self._request("POST", "/v1/sessions", {"project_id": "codex-workbench"}, submission_id=key)
                session_id = self._receipt_id(session.get("id"))
                payload = {"session_id": session_id, "prompt": args["prompt"], "count": count,
                           "quality": params.get("quality", "high"), "output_format": params.get("output_format", "png"),
                           "asset_ids": assets, "idempotency_key": key}
                if args.get("asset_intents"):
                    payload.pop("asset_ids")
                    payload.update(asset_mode="advanced", asset_intents=args["asset_intents"])
                if size:
                    payload["size"] = size
                    payload["size_mode"] = "aspect"
                if web_settings:
                    payload["work_intensity"] = params.get("work_intensity", "balanced")
                result = self._workbench_run(product, self._request("POST", "/v1/image/jobs", payload))
            elif product == "v3":
                result = self._submit_v3_workbench(args["prompt"], params, size, assets, key)
            else:
                result = self._workbench_run(product, self._request("POST", path, payload, submission_id=key))
        except VersionedToolError as exc:
            exc.context.update(selection_id=key, product=product)
            if not self._ingress or not exc.outcome_unknown:
                raise
            try:
                result = self._recover_workbench(product, key, params.get("project_id"))
                self._receipt_id(result.get("run_id"))
            except VersionedToolError:
                raise exc from None
        return {**result, "selection_id": key,
                "follow_up": result.get("follow_up") or "Poll alchemy_get_workbench_run with this product, run_id and project_id when present. Stop on polling_paused. When terminal, "
                             "send each output with alchemy_read_workbench_image, rendition=both."}

    @staticmethod
    def _receipt_id(value):
        if not isinstance(value, str) or not re.fullmatch(_ID, value):
            raise VersionedToolError("workbench_run_id_mismatch", outcome_unknown=True)
        return value

    def _submit_v3_workbench(self, prompt, params, size, assets, key):
        project_id = params.get("project_id")
        if not project_id:
            project = self._request("POST", f"{_V3_PATH}/projects",
                                    {"user_goal": prompt, "primary_template_id": "general_template"}, submission_id=key)
            project_id = self._receipt_id((project.get("project") or {}).get("project_id"))
        metadata = {"require_real_images": True, "requested_image_count": params["count"], "v3_user_initiated_generation": True}
        if size:
            metadata["requested_image_size"] = size
        mode = params.get("variation_mode", "auto")
        if mode != "auto":
            metadata.update(variation_mode=mode, variation_mode_override=mode,
                            effective_variation_mode=mode, variation_mode_source="manual")
        metadata.update({field: params[field].strip() for field in _V3_BRAND_FIELDS if field in params})
        controls = {field: params[field] for field in _V3_REFERENCE_SWITCHES if field in params}
        if controls:
            metadata["advanced_reference_controls"] = controls
        result = self._request("POST", f"{_V3_PATH}/projects/{project_id}/jobs", {
            "user_input": prompt, "template_id": "general_template", "use_project_context": True,
            "uploaded_asset_ids": assets, "metadata": metadata,
            **({"advanced_reference_controls": controls} if controls else {}),
            "auto_generate": {"quality_mode": "standard", "metadata": metadata},
        }, submission_id=key)
        operation = (result.get("metadata") or {}).get("current_operation") or {}
        run_id = self._receipt_id(operation.get("operation_id"))
        return {"product": "v3", "project_id": project_id, "run_id": run_id,
                "status": operation.get("state"), "terminal": False, "outputs": []}

    def _read_v1_job(self, job_id, session_id=None):
        job = self._request("GET", f"/v1/image/jobs/{job_id}?read_only=true")
        if job.get("id") != job_id or (session_id and job.get("session_id") not in (None, session_id)):
            raise VersionedToolError("workbench_run_id_mismatch")
        return job

    def _lookup_v1(self, args):
        fields = set(args)
        if fields == {"session_selection_id"}:
            session = self._request("GET", "/v1/session-submissions/" + args["session_selection_id"].lower())
            return {"session_id": self._receipt_id(session.get("session_id"))}
        if fields == {"job_id"}:
            return self._read_v1_job(args["job_id"])
        if fields == {"source_job_id", "selection_id"}:
            source = self._read_v1_job(args["source_job_id"])
            parent = self._receipt_id(source.get("session_id"))
        elif fields == {"session_id", "selection_id"}:
            parent = args["session_id"]
        else:
            raise VersionedToolError("versioned_tool_invalid_arguments")
        key = args["selection_id"].lower()
        record = self._request("GET", f"/v1/sessions/{parent}/image-submissions/{key}")
        if record.get("session_id") != parent:
            raise VersionedToolError("workbench_run_id_mismatch")
        job = self._read_v1_job(self._receipt_id(record.get("job_id")), parent)
        if "source_job_id" in args:
            output_id = job.get("version_parent_id")
            if not output_id or not any(isinstance(output, dict) and output.get("id") == output_id
                                        for output in source.get("outputs") or []):
                raise VersionedToolError("workbench_run_id_mismatch")
        return job

    def _recover_workbench(self, product, key, project_id=None, session_id=None):
        if product == "lab":
            payload = self._request("GET", "/api/lab/rare-style-explorer/submissions/" + key)
            return self._workbench_run(product, payload)
        if product == "v1":
            parent = session_id or self._lookup_v1({"session_selection_id":key})["session_id"]
            job = self._lookup_v1({"session_id":parent, "selection_id":key})
            return self._workbench_run(product, job, job["id"])
        if product == "v2":
            record = self._request("GET", "/api/v2/creative/submissions/" + key)
            if record.get("job_id") and not record.get("run_id"):
                return {"product": product, "job_id": self._receipt_id(record["job_id"]),
                        "follow_up": "Read this original job with alchemy_v2_get_image_job."}
            run_id = self._receipt_id(record.get("run_id"))
            return self._workbench_run(product, self._read_v2_run(run_id, compact=True), run_id)
        if not project_id:
            project = self._request("GET", f"{_V3_PATH}/project-submissions/{key}")
            project_id = self._receipt_id(project.get("project_id"))
        record = self._request("GET", f"{_V3_PATH}/projects/{project_id}/job-submissions/{key}")
        if record.get("project_id") != project_id:
            raise VersionedToolError("workbench_run_id_mismatch")
        return {"product": product, "project_id": project_id, "run_id": self._receipt_id(record.get("operation_id")),
                "terminal": False, "follow_up": "Use alchemy_get_workbench_run with this project_id and run_id for status."}

    @staticmethod
    def _check_v3_binding(record, project_id, operation_id, job_id=None):
        if not isinstance(record, dict):
            raise VersionedToolError("workbench_run_id_mismatch")
        expected = {"project_id": project_id, "operation_id": operation_id, "job_id": job_id}
        for source in (record, record.get("metadata") or {}):
            if not isinstance(source, dict) or any(
                value is not None and source.get(key) not in (None, value) for key, value in expected.items()
            ):
                raise VersionedToolError("workbench_run_id_mismatch")

    def _v3_job_outputs(self, project_id, run_id, job_id):
        # The scoped export, unlike the most recent project images, belongs to exactly one job.
        reply = self._request("GET", f"{_V3_PATH}/jobs/{job_id}/export?include_review=true")
        manifest = reply.get("manifest") or {}
        for record in (reply, manifest):
            self._check_v3_binding(record, project_id, run_id, job_id)
        seen, outputs = set(), []
        for field in ("generated_assets", "review_items"):
            items = manifest.get(field, [])
            if not isinstance(items, list):
                raise VersionedToolError("workbench_delivery_unavailable")
            for item in items:
                self._check_v3_binding(item, project_id, run_id, job_id)
                # Older authenticated exports can lack output_id. Only the exact canonical
                # path on this job's manifest may supply it. Never follow a returned URL.
                url = item.get("download_url")
                match = isinstance(url, str) and re.fullmatch(rf"{_V3_PATH}/outputs/({_ID[1:-1]})/download", url)
                if not match or item.get("output_id") not in (None, match[1]) or match[1] in seen:
                    raise VersionedToolError("workbench_run_id_mismatch")
                output_id = match[1]
                seen.add(output_id)
                review = item.get("review")
                if review is None and item.get("review_reason"):
                    review = {"reason": item["review_reason"]}
                if review is None and item.get("review_status"):
                    review = {"status": item["review_status"]}
                needs_review = (field == "review_items" or item.get("needs_review") is True
                                or item.get("review_only") is True or item.get("review_status") == "manual_review")
                outputs.append({"output_id": output_id, "needs_review": needs_review, "review": review})
        if not outputs:
            raise VersionedToolError("workbench_delivery_unavailable")
        return outputs

    def _read_v3_workbench_run(self, project_id, run_id):
        if not project_id:
            raise VersionedToolError("workbench_project_id_required")
        operation = self._request("GET", f"{_V3_PATH}/projects/{project_id}/planning-operations/{run_id}")
        self._check_v3_binding(operation, project_id, run_id)
        if operation.get("operation_id") != run_id:
            raise VersionedToolError("workbench_run_id_mismatch")
        result = {"product": "v3", "project_id": project_id, "run_id": run_id, "status": operation.get("state"),
                  "terminal": bool(operation.get("terminal")), "outputs": []}
        if operation.get("failure_code"):
            result["error"] = operation["failure_code"]
        job_id = operation.get("job_id")
        if not job_id:
            if result["terminal"] and result["status"] == "completed":
                raise VersionedToolError("workbench_run_id_mismatch")
            return result
        self._receipt_id(job_id)
        try:
            job = self._request("GET", f"{_V3_PATH}/jobs/{job_id}?read_only=true&view=compact")
        except VersionedToolError as exc:
            exc.context.update(job_id=job_id)
            raise
        self._check_v3_binding(job, project_id, run_id, job_id)
        if job.get("job_id") != job_id:
            raise VersionedToolError("workbench_run_id_mismatch")
        status = job.get("status")
        metadata = job.get("metadata") or {}
        terminal = (status in {"generated", "selected", "completed", "failed", "blocked", "not_found", "cancelled", "canceled"}
                    and not metadata.get("delivery_settling")
                    and (metadata.get("image_billing") or {}).get("status") != "pending")
        result.update(job_id=job_id, status=status, terminal=terminal)
        if terminal and status in {"generated", "selected", "completed"}:
            result["outputs"] = self._v3_job_outputs(project_id, run_id, job_id)
            if metadata.get("post_generation_review"):
                result["review"] = metadata["post_generation_review"]
        return with_settlement("v3", job, result, workbench=True)

    @staticmethod
    def _workbench_run(product, payload, expected_id=None):
        if product == "v1":
            run_id, status = payload.get("id"), payload.get("status")
            terminal = {"ready", "failed", "rejected", "canceled", "provider_not_configured"}
            selected = []
            outputs = [_reviewed_output(image.get("id"), image) for image in payload.get("outputs", [])]
        elif product == "v2":
            run_id, status = payload.get("run_id"), payload.get("status")
            terminal = {"completed", "failed", "cancelled", "blocked_by_policy", "waiting_for_user"}
            delivered = [image for job in payload.get("generation_jobs", []) for image in job.get("outputs", [])]
            selected = [item.get("case_id") for item in payload.get("selected_cases", [])]
            outputs = [{"output_id": image.get("output_id"), "review": image.get("review")} for image in delivered]
        else:
            session, board = payload.get("session") or {}, payload.get("board") or {}
            run_id, status = session.get("id"), session.get("status") or board.get("status")
            if board.get("session_id") not in (None, run_id):
                raise VersionedToolError("workbench_run_id_mismatch")
            terminal = {"completed", "partial_success", "failed", "cancelled", "canceled"}
            selected = [item.get("id") for item in session.get("style_presets", [])]
            cards = {c.get("variant_id"): c for g in board.get("groups", []) for c in g.get("cards", [])}
            outputs, item_errors = [], []
            for variant in session.get("variants", []):
                variant_id = variant.get("id")
                if variant.get("status") == "failed":
                    error = variant.get("error") or {}
                    code = error.get("code") if isinstance(error, dict) else None
                    item_errors.append({"variant_id": variant_id, "code": code if isinstance(code, str)
                                        and re.fullmatch(r"(?!alk_|awb_)[a-z0-9_]{1,64}", code) else "task_failed"})
                    continue
                if variant.get("status") not in (None, "succeeded"):
                    continue
                asset = variant.get("asset") or {}
                output_id = asset.get("output_id")
                if not output_id:
                    url = asset.get("url") or cards.get(variant_id, {}).get("image_url") or ""
                    match = re.fullmatch(rf"/(?:v1|api/lab)/outputs/({_ID[1:-1]})/(?:download|preview|thumbnail)", url)
                    output_id = match.group(1) if match else None
                if isinstance(output_id, str):
                    outputs.append(_reviewed_output(output_id, asset))
        if not isinstance(run_id, str) or not re.fullmatch(_ID, run_id) or expected_id is not None and expected_id != run_id:
            raise VersionedToolError("workbench_run_id_mismatch", outcome_unknown=expected_id is None)
        result = {"product": product, "run_id": run_id, "status": status, "terminal": status in terminal,
                  "selected_ids": [value for value in selected if value],
                  "outputs": [item for item in outputs if re.fullmatch(_ID, item.get("output_id") or "")]}
        if product == "lab" and item_errors:
            result["item_errors"] = item_errors
        if product == "v2" and status == "pending_confirmation":
            result.update(polling_paused=True, follow_up="Keep this original ID for manual confirmation. Do not resubmit.")
        if product == "v2" and status == "failed":
            reason = payload.get("failure_code")
            if payload.get("generation_jobs") == [] and isinstance(reason, str) and reason in _V2_BINDING_ERRORS:
                result["error"] = {"code": reason, "message": _V2_BINDING_ERRORS[reason]}
                result["follow_up"] = "No image request was sent. Explain the issue and do not resubmit automatically."
            for job in payload.get("generation_jobs", []):
                error = job.get("error") or {}
                detail = error.get("detail") or {}
                code = detail.get("attention_code")
                message = error.get("message")
                if (error.get("error_code") == "bridge_terminal" and code == "codex_image_tool_arguments_rejected"
                        and isinstance(message, str)):
                    result["error"] = {"code": code, "message": message}
                    break
        return with_settlement(product, payload, result, workbench=True)

    def _read_v2_run(self, run_id: str, *, compact=False) -> dict[str, Any]:
        path = f"/api/v2/creative/runs/{run_id}"
        if compact:
            try:
                return self._request("GET", path + "?view=compact")
            except VersionedToolError as exc:
                if exc.http_status not in {400, 422}:
                    raise
        # Explicit detail requests and older deployments keep the full view.
        return self._request("GET", path + "?view=full")

    def call(self, name: str, arguments: Any) -> dict[str, Any]:
        schema = next((item["inputSchema"] for item in VERSIONED_TOOL_SCHEMAS if item["name"] == name), None)
        if schema is None:
            raise VersionedToolError("versioned_tool_unknown")
        _validate(arguments, schema)
        args = dict(arguments)
        if name == "alchemy_lab_get_session" or (name == "alchemy_get_workbench_run" and args.get("product") == "lab"):
            field = "session_id" if name == "alchemy_lab_get_session" else "run_id"
            if re.fullmatch(r"ses_lab_[A-Za-z0-9_-]+", args.get(field, "")):
                args[field] = args[field].removeprefix("ses_")
        v1_key = args.get("selection_id", "").lower() if name.startswith("alchemy_v1_") else ""
        if args.get("size") and args.get("aspect_ratio"):
            raise VersionedToolError("ambiguous_canvas_request")
        try:
            if name == WORKBENCH_IMAGE_TOOL:
                return self._read_workbench_image(args)
            if name == "alchemy_open_workbench":
                result = self._request("POST", "/api/access/workbench/open")
                path = result.get("open_path", "")
                if not re.fullmatch(r"/codex-workbench#ticket=awt_[A-Za-z0-9_-]{43}", path):
                    raise VersionedToolError("workbench_open_path_invalid")
                return {"open_url": self.base_url + path}
            elif name == "alchemy_generate_workbench":
                result = self._generate_workbench(args)
            elif name == "alchemy_get_workbench_run":
                product, run_id = args["product"], args.get("run_id")
                if (("run_id" in args) == ("selection_id" in args) or
                        ("session_id" in args and (product != "v1" or not args.get("selection_id"))) or
                        ("project_id" in args and product != "v3")):
                    raise VersionedToolError("versioned_tool_invalid_arguments")
                if "selection_id" in args:
                    result = self._recover_workbench(product, args["selection_id"].lower(), args.get("project_id"), args.get("session_id"))
                elif product == "v3":
                    result = self._read_v3_workbench_run(args.get("project_id"), run_id)
                elif product == "v2":
                    result = self._workbench_run(product, self._read_v2_run(run_id, compact=True), run_id)
                elif product == "v1":
                    result = self._workbench_run(product, self._read_v1_job(run_id), run_id)
                else:
                    result = self._workbench_run(product, self._request("GET", "/api/lab/rare-style-explorer/sessions/" + run_id), run_id)
            elif name == "alchemy_list_capabilities":
                result = self._request("GET", "/api/access/capabilities")
            elif name == "alchemy_get_balance":
                amount = self._request("GET", "/api/access/balance").get("balance")
                if type(amount) not in (int, float) or not math.isfinite(amount):
                    raise VersionedToolError("balance_unavailable")
                return {"balance": amount}
            elif name == "alchemy_v1_create_session":
                result = self._request("POST", "/v1/sessions", {key: args[key] for key in ("project_id", "title") if key in args},
                                       submission_id=v1_key or None)
            elif name == "alchemy_v1_upload_asset":
                result = self._upload(path="/v1/assets", args=args, consent_key="user_confirmed_rights")
            elif name == "alchemy_v1_create_image_job":
                _check_references("v1", args)
                body = {k: args[k] for k in ("session_id", "prompt", "asset_ids", "count", "size") if k in args}
                if args.get("asset_intents"):
                    body.pop("asset_ids", None)
                    body.update(asset_mode="advanced", asset_intents=args["asset_intents"])
                if args.get("aspect_ratio"):
                    body.update(size=_PRESET_SIZE[args["aspect_ratio"]], size_mode="aspect")
                if v1_key:
                    body["idempotency_key"] = v1_key
                result = self._request("POST", "/v1/image/jobs", body)
            elif name == "alchemy_v1_get_image_job":
                result = self._lookup_v1(args)
            elif name == "alchemy_v1_list_history":
                result = self._request("GET", "/v1/image/history?" + urlencode({key: args[key] for key in ("limit", "offset") if key in args}))
            elif name == "alchemy_v1_revise_image":
                body = {key: args[key] for key in ("output_id", "feedback")}
                if v1_key:
                    body["idempotency_key"] = v1_key
                result = self._request("POST", f"/v1/image/jobs/{args['job_id']}/revise", body)
            elif name == "alchemy_v2_create_creative_run":
                _check_references("v2", args)
                output = {"count": args.get("count", 1)}
                if args.get("aspect_ratio"):
                    output["aspect_ratio"] = _PRESET_SIZE[args["aspect_ratio"]]
                body = {"user_prompt": args["user_prompt"], "template_case_id": args.get("template_case_id"), "output": output}
                refs = args.get("assets") or args.get("asset_ids")
                if refs:
                    body["assets"] = refs
                if args.get("edit_source_asset_id"):
                    body["edit_source_asset_id"] = args["edit_source_asset_id"]
                if refs or args.get("selection_id"):
                    result = self._submit_with_receipt("v2", "/api/v2/creative/runs/async", body, args.get("selection_id"))
                else:
                    result = self._submit_with_receipt("v2", "/api/v2/creative/runs", body, None)
            elif name == "alchemy_v2_get_creative_run":
                result = self._read_v2_run(args["run_id"])
                if result.get("run_id") != args["run_id"]:
                    raise VersionedToolError("workbench_run_id_mismatch")
            elif name == "alchemy_v2_upload_asset":
                result = self._upload(path="/api/v2/uploads", args=args)
            elif name == "alchemy_v2_create_image_job":
                _check_references("v2", args)
                plan = {"plan_id": "mcp_plan", "mode": "smart_enhance", "prompt": args["prompt"],
                        "provider_parameters": {"count": args.get("count", 1),
                                                "size": args.get("size") or _PRESET_SIZE[args.get("aspect_ratio", "1:1")]}}
                if not args.get("size"):
                    plan["user_variables"] = {"size_mode": "aspect"}
                body = {"run_id": args.get("run_id"), "prompt_plan": plan, "provider_hint": args.get("provider_hint")}
                if inputs := self._v2_job_inputs(args):
                    body["input_images"] = inputs
                result = self._submit_with_receipt("v2", "/api/v2/image/jobs", body, args.get("selection_id"))
            elif name == "alchemy_v2_get_image_job":
                result = self._request("GET", f"/api/v2/image/jobs/{args['job_id']}")
                if result.get("job_id") != args["job_id"]:
                    raise VersionedToolError("workbench_run_id_mismatch")
            elif name == "alchemy_v2_list_history":
                result = self._request("GET", "/api/v2/image/history?" + urlencode({key: args[key] for key in ("limit", "offset") if key in args}))
            elif name == "alchemy_v2_search_cases":
                search = {"query_text": args.get("query_text", ""), "limit": args.get("limit", 24)}
                search.update({key: args[key] for key in ("cursor", "facet", "library") if key in args})
                search.update(discovery_fields(args))
                result = self._request("POST", "/api/v2/prompt-cases/search", search)
            elif name == "alchemy_v2_get_case":
                result = self._request("GET", f"/api/v2/prompt-cases/{args['case_id']}")
            elif name == "alchemy_lab_list_modules":
                result = self._request("GET", "/api/lab/modules")
            elif name == "alchemy_lab_list_styles":
                result = self._request("GET", "/api/lab/rare-style-explorer/styles")
            elif name == "alchemy_lab_search_styles":
                result = self._request("POST", "/api/lab/rare-style-explorer/styles/search", {"query_text": args.get("query", "")})
            elif name == "alchemy_lab_upload_reference":
                result = self._upload(path="/api/lab/uploads", args=args, consent_key="user_confirmed_rights")
            elif name == "alchemy_lab_create_session":
                body = dict(args)
                key = body.pop("selection_id", None)
                if body.get("reference_assets"):
                    body["reference_mode"] = "guided"
                result = self._submit_with_receipt("lab", "/api/lab/rare-style-explorer/sessions", body, key)
            elif name == "alchemy_lab_get_session":
                if len(args) != 1:
                    raise VersionedToolError("versioned_tool_invalid_arguments")
                resource = ("submissions/" + args["selection_id"].lower() if "selection_id" in args
                            else "sessions/" + args["session_id"])
                result = self._request("GET", "/api/lab/rare-style-explorer/" + resource)
                if "session_id" in args:
                    session, board = result.get("session"), result.get("board", {})
                    if (not isinstance(session, dict) or session.get("id") != args["session_id"]
                            or not isinstance(board, dict) or board.get("session_id") not in (None, args["session_id"])):
                        raise VersionedToolError("workbench_run_id_mismatch")
            elif name == "alchemy_lab_list_history":
                query = {"limit": args.get("limit", 50)}
                if "offset" in args:
                    query["offset"] = args["offset"]
                result = self._request("GET", "/api/lab/history?" + urlencode(query))
            else:
                result = self._request("POST", f"/api/lab/rare-style-explorer/sessions/{args['session_id']}/favorites", {"variant_ids": args["variant_ids"]})
            if v1_key and name != "alchemy_v1_get_image_job":
                self._receipt_id(result.get("id"))
                result = {**result, "selection_id": v1_key}
        except VersionedToolError as exc:
            if "read_failure" in exc.context and (name in {"alchemy_get_workbench_run", "alchemy_get_balance"}
                    or re.fullmatch(r"alchemy_(?:v1|v2|lab)_(?:get|list)_\w+", name)):
                exc.context["read_tool"] = name
            if name == "alchemy_get_workbench_run":
                exc.context.update(product=args["product"], **{k: args[k] for k in ("project_id", "selection_id") if k in args})
            elif name == "alchemy_lab_get_session" and "selection_id" in args:
                exc.context.update(product="lab", selection_id=args["selection_id"])
            if v1_key:
                field = "session_selection_id" if name == "alchemy_v1_create_session" else "selection_id"
                exc.context.update(product="v1", **{field:v1_key})
                if self._ingress and exc.outcome_unknown and name in {
                        "alchemy_v1_create_session", "alchemy_v1_create_image_job", "alchemy_v1_revise_image"}:
                    lookup = {field: v1_key}
                    if name == "alchemy_v1_create_image_job":
                        lookup["session_id"] = args["session_id"]
                    elif name == "alchemy_v1_revise_image":
                        lookup["source_job_id"] = args["job_id"]
                    try:
                        original = self._lookup_v1(lookup)
                        if name == "alchemy_v1_create_session":
                            original = {"id": original["session_id"]}
                        return with_settlement("v1", original, {**_compact(original), "selection_id": v1_key})
                    except VersionedToolError:
                        pass
            for key in ("job_id", "run_id", "session_id", "case_id", "asset_id", "source_job_id"):
                if key in args:
                    field = "source_job_id" if name == "alchemy_v1_revise_image" and key == "job_id" else key
                    exc.context[field] = str(args[key])
            raise
        public = _compact(result)
        if isinstance(result, dict) and name.startswith(("alchemy_v1_", "alchemy_v2_", "alchemy_lab_")):
            return with_settlement(name.split("_")[1], result, public)
        return public
