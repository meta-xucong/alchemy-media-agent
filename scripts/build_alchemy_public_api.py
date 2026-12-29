"""Build the delegated OpenAPI contract offline from both FastAPI apps and the shipped MCP.

Use the web application environment. Neither application's lifespan is started.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src_skeleton"
DOWNLOADS = WEB / "app/static/downloads"
if str(WEB) not in sys.path:
    sys.path.insert(0, str(WEB))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.developer_contract import OPERATIONS, SPEC_NAME, ID, PARAMETERS, ROOTS, sample_path
from app.developer_api import _CODES, _FIELD_RULES, _HTTP, _LIMITS, _UUID_HINT, _V2_BINDING_FIELDS
from app.developer_messages import FIELDS, MESSAGES


def mcp_index():
    # Use the distributed package, not the potentially newer working tree.
    source = """
import sys, json
sys.path.insert(0, sys.argv[1])
from alchemy_api_mcp.versioned_tools import _SURFACES, VERSIONED_TOOL_SCHEMAS
from alchemy_api_mcp.product_tools import PRODUCT_TOOL_SCHEMAS
names = lambda group: sorted(tool["name"] for tool in group)
index = {key:names(group) for key, group in _SURFACES.items()}
index['v3'] = names(PRODUCT_TOOL_SCHEMAS)
index['shared'] = sorted(set(names(VERSIONED_TOOL_SCHEMAS)).difference(*index.values()))
print(json.dumps(index))
"""
    return json.loads(subprocess.check_output([
        sys.executable, "-B", "-I", "-c", source, str(DOWNLOADS / "alchemy-api-mcp-v1.zip")
    ], encoding="utf-8"))


_DUMP = """
import sys, json
from pathlib import Path
from starlette.routing import Match
from app.main import app
def mounted(method, path):
    scope = dict(type="http", path=path, method=method, root_path="", headers=[], query_string=b"")
    return any(route.matches(scope)[0] == Match.FULL for route in app.routes)

root = Path(sys.argv[1])
for method, path in json.loads((root / "check.json").read_text(encoding="utf-8")):
    if not mounted(method, path):
        raise ValueError(f"Grant without a handler: {method} {path}")
schema = app.openapi()
if sys.argv[2] == "web":
    from alchemy_creative_agent_3_0.app.project_mode.contracts import CreateProjectRequest, CreateProjectJobRequest
    from alchemy_creative_agent_3_0.app.product_api.contracts import (GenerateJobRequest, SelectResultRequest,
        V3AssetUploadCreateRequest, V3AssetContentUploadRequest)
    models = schema["components"]["schemas"]
    for model in (CreateProjectRequest, CreateProjectJobRequest, GenerateJobRequest,
                  SelectResultRequest, V3AssetUploadCreateRequest, V3AssetContentUploadRequest):
        value = model.model_json_schema(ref_template="#/components/schemas/{model}")
        models.update(value.pop("$defs", {}))
        models[model.__name__] = value
    project = models["CreateProjectJobRequest"]["properties"]
    project.pop("suite_slot_request", None)
    project["auto_generate"] = {"$ref": "#/components/schemas/GenerateJobRequest"}
(root / "schema.json").write_text(json.dumps(schema), encoding="utf-8")
"""


def native_schema(v2):
    base = ROOT / "custom_media_agent_2_0" if v2 else WEB
    python = next((path for path in (base / ".venv/Scripts/python.exe", base / ".venv/bin/python")
                   if path.is_file()), sys.executable)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [(method, sample_path(path)) for (method, path), product in OPERATIONS.items()
                 if (product == "v2") == v2]
        (root / "check.json").write_text(json.dumps(paths), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (base, ROOT))),
                   PYTHONUTF8="1", MEDIA_AGENT_MODE="mock", MOCK_IMAGE_PROVIDER_ENABLED="true",
                   ALCHEMY_RENDER_BRIDGE_MODE="disabled", OPENAI_AGENTS_DISABLE_TRACING="1",
                   V3_LLM_BRAIN_REMOTE_ENABLED="false", V2_CLAUDE_ORCHESTRATOR_ENABLED="false",
                   V2_CLAUDE_CHECKPOINT_ORCHESTRATOR_ENABLED="false",
                   VEYRA_AUTH_ENABLED="false", V2_VEYRA_AUTH_ENABLED="false",
                   MEDIA_STORAGE_ROOT=str(root / "media"), VEYRA_USAGE_PATH=str(root / "usage.jsonl"),
                   V2_DATA_DIR=str(root / "data"), V2_STORAGE_DIR=str(root / "files"),
                   V2_TASK_QUEUE_DB_PATH=str(root / "data/queue.sqlite3"))
        subprocess.run([str(python), "-B", "-c", _DUMP, tmp, "v2" if v2 else "web"],
                       cwd=base, env=env, check=True, stdout=subprocess.DEVNULL)
        return json.loads((root / "schema.json").read_text(encoding="utf-8"))


WAIT = ("Respect Retry-After or diagnostic.retry_after_seconds. Back off on 429, timeout and 5xx. "
        "Retry only the original lookup. A missing receipt is not proof that a request failed.")
RECOVERY = {
    "v1": {
        "lookup": ["GET /v1/session-submissions/{key}", "GET /v1/sessions/{session_id}/image-submissions/{key}",
                   "GET /v1/sessions/{session_id}/image-submissions",
                   "GET /v1/image/jobs/{job_id}?read_only=true"],
        "resume": "Session and image keys differ. A normal job read may reconcile the original. Resume only the same eligible job.",
    },
    "v2": {
        "lookup": ["GET /api/v2/creative/submissions/{submission_id}", "GET /api/v2/image/jobs/{job_id}",
                   "GET /api/v2/creative/runs/{run_id}?view=compact"],
        "resume": "Use the returned job_id or run_id. For paused settlement use the original job with settlement_only=true. Never regenerate to retry a download.",
    },
    "v3": {
        "lookup": ["GET /api/v3/creative-agent/project-submissions/{key}",
                   "GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{key}",
                   "GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}",
                   "GET /api/v3/creative-agent/jobs/{job_id}?read_only=true"],
        "resume": "Keep the project and operation pair. A normal job or full project read can wake previously authorized generation. Do not call generate to poll.",
    },
    "lab": {
        "lookup": ["GET /api/lab/rare-style-explorer/submissions/{submission_id}",
                   "GET /api/lab/rare-style-explorer/sessions/{session_id}"],
        "resume": "Confirm the paused child in the original session. Pass its job_id exactly once. Only legacy single-image sessions may omit it. Preserve delivered variants.",
    },
}


def recovery_index(product):
    """Order checks precede access to an existing task, including cached downloads."""
    return {
        **RECOVERY[product], "wait": WAIT,
        "ownership": {
            "account": "GET /api/access/capabilities",
            "endpoint": f"GET {ROOTS[product]}/order-ownership",
            "prerequisites": (
                "Check the account and product scope. On a shared service require a trusted tenant, "
                "customer and order mapping. This API verifies the account only. For a missing task ID, "
                "recover the original receipt only for an already bound account and a unique submission. "
                "Require verified=true and a unique matching task before access, binding or cached delivery."
            ),
            "evidence": (
                "Send X-Alchemy-Order-Key exactly once with proof=key. Omit the header with proof=history "
                "only for a provably unkeyed order. Never retry with weaker evidence. "
            ) + {
                "v1": "Match job and parent session. Use unpadded base64url of the exact UTF-8 body key.",
                "v2": "Match the original kind and its run_id or standalone job_id.",
                "v3": "Match project, operation and job. Only an original operation and key may resolve a pending ID.",
                "lab": "Match the original session, normalizing only the ses_lab_ alias to lab_.",
            }[product],
            "on_conflict": "stop_without_resubmission",
            "inconclusive": "Keep the original order pending. No binding, download, cache delivery or new charge.",
        },
    }


V3_BODIES = {
    "projects": "CreateProjectRequest",
    "projects/{project_id}/jobs": "CreateProjectJobRequest",
    "projects/{project_id}/jobs/{job_id}/generate": "GenerateJobRequest",
    "projects/{project_id}/jobs/{job_id}/select": "SelectResultRequest",
    "uploads": "V3AssetUploadCreateRequest",
    "uploads/{asset_id}/content": "V3AssetContentUploadRequest",
}


def billing(method, product, route):
    if method == "GET" and ((product == "v3" and route in {"projects/{project_id}", "jobs/{job_id}"})
                            or (product == "v1" and route == "image/jobs/{job_id}")):
        return "existing"
    if method != "POST":
        return "none"
    if route.endswith("/resume"):
        return "existing" if product == "v2" else "settlement"
    if (route in {"image/jobs", "image/jobs/{job_id}/revise", "sessions/{session_id}/messages",
                  "creative/runs", "creative/runs/async", "outputs/{output_id}/revisions",
                  "outputs/{output_id}/revisions/async", "rare-style-explorer/sessions",
                  "projects/{project_id}/jobs"} or route.endswith("/generate")):
        return "generation"
    return "none"


def public_schema(value, namespace, native, schemas):
    """Follow request references only. Never copy a router's private definition set."""
    if isinstance(value, list):
        return [public_schema(item, namespace, native, schemas) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key == "$ref":
            source = item.rsplit("/", 1)[1]
            target = namespace + "_" + source
            if target not in schemas:
                schemas[target] = {}
                schemas[target] = public_schema(native[source], namespace, native, schemas)
            result[key] = "#/components/schemas/" + target
        elif key != "veyra_user_id":
            result[key] = public_schema(item, namespace, native, schemas)
    return result


def json_content(schema):
    return {"application/json": {"schema": schema}}


def request_body(method, route, product, native):
    if product == "v3" and method in {"POST", "PUT"} and route in V3_BODIES:
        return {"required": True, "content": json_content({"$ref": "#/components/schemas/" + V3_BODIES[route]})}
    if method == "PUT" and route.endswith("/content") and product in {"v1", "v2"}:
        content = json_content({"type": "object", "required": ["content_base64"], "properties": {
            "content_base64": {"type": "string", "contentEncoding": "base64"}, "mime_type": {"type": "string"}}})
        content["application/octet-stream"] = {"schema": {"type": "string", "format": "binary"}}
        return {"required": True, "content": content}
    return native.get("requestBody")


def generation_schemas(schemas):
    """Expose billable choices inside the extensible native option dictionaries."""
    counts = ("count", "target_count", "images_per_style", "requested_image_count")

    def exclude(*fields):
        return {"not": {"anyOf": [{"required": [field]} for field in fields]}}

    def placement(*fields, containers=("output", "preferences", "image_options")):
        # Keep unrelated extensions open. Only reject misplaced quantities.
        result = exclude(*fields)
        for key in containers:
            result["not"]["anyOf"].append({
                "required": [key], "properties": {key: {"type": "object", "anyOf": [
                    {"required": [name]} for name in counts
                ]}},
            })
        return result

    size = {"type": ["string", "null"], "examples": ["1152x1536", "1024x1024"]}
    ratio = {"type": ["string", "null"], "examples": ["3:4", "9:16", "1152x1536"],
             "description": "Aspect preset. Legacy MCP pixel presets are accepted. Omit for automatic layout."}
    count = {"type": "integer", "minimum": 1, "maximum": 8, "default": 1,
             "description": "Omit for one. Decimal integer strings are accepted for legacy callers."}
    for name, key in [("CreateCreativeRunRequest", "output"), ("CreateRevisionRunRequest", "output"),
                      ("ImagePromptPlan", "provider_parameters")]:
        model = schemas["v2_" + name]
        model["properties"][key].update(
            properties={"count": count, "size": size, "aspect_ratio": ratio},
            **exclude("ratio", *counts[1:]),
            description="Use size or aspect_ratio. If both are supplied they must agree.",
            examples=[{"count": 1, "aspect_ratio": "3:4"}],
        )
    for name in ("CreateCreativeRunRequest", "CreateRevisionRunRequest", "CreateImageJobRequest"):
        containers = ("preferences", "image_options") if name != "CreateImageJobRequest" else (
            "preferences", "image_options", "output")
        schemas["v2_" + name].update(placement(*counts, "size", "aspect_ratio", "ratio", containers=containers))
    run = schemas["v2_CreateCreativeRunRequest"]
    run["anyOf"] = [
        {"required": [key], "properties": {key: {"type": "string", "pattern": r"\S"}}}
        for key in ("user_prompt", "template_case_id")
    ] + [{"required": ["assets"], "properties": {"assets": {"type": "array", "minItems": 1}}}]
    for name in ("CreateProjectJobRequest", "GenerateJobRequest"):
        model = schemas["web_" + name]
        misplaced = [*counts[1:], "requested_image_size", "aspect_ratio"]
        if name == "CreateProjectJobRequest":
            misplaced.append("count")
        model.update(placement(*misplaced))
        metadata = model["properties"]["metadata"]
        metadata.update(placement("count", "target_count", "images_per_style"))
        metadata.update(properties={
            "requested_image_count": {"type": "integer", "minimum": 1,
                                      "description": "Planning and auto_generate counts must agree. The kit offers 1 to 4."},
            "requested_image_size": size, "require_real_images": {"type": "boolean"},
        }, description="Use requested_image_count for quantity. Keep planning and render sizes consistent, including image_options.size. Preserve the exact request on recovery.")
    schemas["web_ImageOutputOptions"]["properties"]["size"].update(
        description="Must agree with the planned metadata.requested_image_size. A ratio may match a pixel preset. Two explicit pixel pairs must be equal. A conflict returns 422.")
    lab = schemas["web_ExplorationRequest"]
    lab.update(placement("count", "requested_image_count"))
    lab["properties"]["aspect_ratio"].update(examples=["3:4", "9:16"])
    image = schemas["web_CreateImageJobRequest"]
    image.update(placement(*counts[1:]))
    image["properties"]["size"].update(
        description="Use size_mode=aspect with a pixel preset for native resolution, or pixels for an exact size.",
        examples=["1152x1536", "1024x1024"])
    message = schemas["web_MessageRequest"]
    message["if"] = {"required": ["target"], "properties": {"target": {"const": "image"}}}
    message["then"] = placement(*counts, containers=("output", "image_options"))
    message["then"]["properties"] = {"preferences": {"type": "object", **placement(*counts[1:]), "properties": {
        key: image["properties"][key] for key in ("count", "size", "size_mode", "quality", "output_format",
                                                  "background", "moderation", "output_compression",
                                                  "provider_preference", "work_intensity")
    }}}


def response_content(method, product, route):
    """Stable receipt fields only. Leave the product's optional result details open."""
    def record(*fields, **nested):
        return {"type": "object", "properties": {**{k: {"type": "string"} for k in fields}, **nested}}

    def rows(item):
        return {"type": "array", "items": item}

    strings = rows({"type": "string"})
    integer, boolean = {"type": "integer"}, {"type": "boolean"}
    optional, objects = {"type": ["string", "null"]}, rows({"type": "object"})
    diagnostic = {"$ref": "#/components/schemas/DeveloperDiagnostic"}
    v2_job = record("job_id", "status", run_id=optional, outputs=rows(record("output_id", "job_id", "url")))
    operation = record("operation_id", "state", job_id=optional, terminal=boolean, diagnostic=diagnostic)

    if method == "GET":
        if route == "order-ownership":
            result = record("product", "proof", "task_id", verified={"type": "boolean", "const": True})
            fields = result["properties"]
            fields["product"]["const"] = product
            fields["proof"]["enum"] = ["key", "history"]
            if product in {"v1", "v3"}:
                fields["parent_id"] = {"type": "string"}
            if product == "v2":
                fields["kind"] = {"enum": ["creative_run", "revision_run", "image_job"]}
            if product == "v3":
                fields["operation_id"] = {"type": "string"}
            result["required"] = list(fields)
            return json_content(result)
        if route.endswith("/events"):
            return {"text/event-stream": {}}
        if (route.endswith(("/content", "/thumbnail", "/preview", "/download"))
                or route.startswith(("case-assets/", "case-thumbnails/", "structured-templates/media/"))):
            return {"image/*": {"schema": {"type": "string", "format": "binary"}}}
        if route == "creative/submissions/{submission_id}":
            return json_content({**record("run_id", "job_id"),
                                 "oneOf": [{"required": [key]} for key in ("run_id", "job_id")]})
        if route == "session-submissions/{key}":
            return json_content(record("session_id"))
        if "/image-submissions/" in route or route.endswith("/image-submissions"):
            return json_content(record("session_id", "job_id"))
        if route == "project-submissions/{key}":
            return json_content(record("project_id"))
        if "/job-submissions/" in route:
            return json_content(record("project_id", "operation_id", job_id=optional))
        if "/planning-operations/" in route:
            return json_content(operation)
    if product == "access":
        if route == "balance":
            return json_content({
                "type": "object", "required": ["balance"], "additionalProperties": False,
                "properties": {"balance": {"type": "number", "description": "Current account wallet balance in the same units as the Alchemy account page."}},
            })
        if route == "capabilities":
            return json_content(record("openapi", "developer_guide", "developer_guide_en", "developer_kit",
                                       user_id=integer, operations=strings,
                                       surfaces=strings, api={"type": "object"}, mcp={"type": "object"}, shared_mcp=strings))
        if route == "workbench/open":
            return json_content(record("open_path"))
    if route.endswith("/masks"):
        return json_content(record("mask_id", "mask_url"))
    if route.endswith("/intent"):
        return json_content(record("asset_id"))
    if route in ("assets/upload-url", "uploads"):
        return json_content(record("asset_id", "status", upload_url=optional))
    if route.startswith(("assets/", "uploads/")) or route.endswith("/reference-asset"):
        return json_content(record("id" if product == "v1" else "asset_id", "status", "mime_type"))
    if product == "lab" and route in ("history", "rare-style-explorer/history"):
        session_id = {**optional, "description": (
            "Lab exploration session.id for session lookup. Older ses_lab_… media aliases are also accepted. "
            "Do not use the output id or the child job_id as the session id."
        )}
        return json_content(record(items=rows(record("id", "job_id", "url", session_id=session_id)), total=integer))
    if route in ("image/history", "veyra/history", "history", "veyra/usage"):
        return json_content(record(items=objects, total=integer))
    if route.endswith("/favorite"):
        return json_content(record("output_id", favorite=boolean, changed=boolean))
    if method == "DELETE" and route.startswith("image/history/"):
        return json_content(record("output_id", ok=boolean))
    if route in ("provider-capabilities", "providers"):
        return json_content(record(providers=objects))
    if product == "v1" and route == "sessions":
        return json_content(record("id", "project_id", title=optional))
    if product == "v1" and route == "sessions/{session_id}/messages":
        return json_content(record("message_id", "assistant_text", job_ids={"type": "array", "items": {"type": "string"}}))
    if product == "lab":
        if route == "modules":
            return json_content(record(modules=rows(record("id", "title", "description"))))
        if route.startswith("rare-style-explorer/styles"):
            return json_content(record(styles=rows(record("id", "display_name", "family", tags=strings, is_enabled=boolean))))
        if route.startswith(("rare-style-explorer/submissions/", "rare-style-explorer/sessions")):
            variant = record("id", "session_id", "status", asset={"anyOf": [
                record("output_id", "job_id", "url"), {"type": "null"}]})
            return json_content(record(session=record("id", "status", variants=rows(variant)),
                board=record("session_id", "status", groups=rows(record(cards=rows(record("variant_id", image_url=optional))))),
                diagnostic=diagnostic))
    if product == "v2" and (route.startswith("creative/runs") or "/revisions" in route):
        return json_content(record(
            "run_id", "status",
            failure_code={"type": ["string", "null"], "description": "Known planning or delivery failure, when available. Check diagnostic.stage and x-alchemy-errors before taking action."},
            next_actions={"type": "array", "items": {"type": "string"}},
            generation_jobs=rows(v2_job), diagnostic=diagnostic,
        ))
    if route.startswith("image/jobs"):
        if product == "v1":
            return json_content(record("id", "status", session_id=optional,
                outputs=rows(record("id", "job_id", "url")), diagnostic=diagnostic))
        v2_job["properties"]["diagnostic"] = diagnostic
        return json_content(v2_job)
    if product == "v2":
        if route == "health":
            return json_content(record("status", "service", "version"))
        if route.endswith("/feedback"):
            return json_content(record("feedback_id", "output_id", "feedback_type"))
        if route.startswith("case-profiles/"):
            return json_content(record("source", style_tags=strings, use_case_tags=strings))
        display = {**record("title", "summary", "category", tags=strings),
                   "description": "Chinese card copy with lang=zh-CN. For rendering only. Select by case_id."}
        case = record("case_id", "title", "category", "summary", style_tags=strings,
                      use_case_tags=strings, display=display, preview_url=optional)
        facets = rows(record("value", "label", count=integer))
        if route.startswith("prompt-cases/{"):
            return json_content(case)
        if route == "prompt-cases/search":
            return json_content(record(cases=rows(case), related_cases=rows(case), total=integer,
                                       first_match_variants=rows(case), facets=facets, has_more=boolean, next_cursor=optional))
        if route == "templates":
            return json_content(record(templates=rows(case)))
        if route == "templates/page":
            return json_content(record("index_version", items=rows(case), total=integer, has_more=boolean, next_cursor=optional))
        if route == "templates/index":
            return json_content(record("index_version", total=integer, facets=facets, categories=facets,
                                       style_tags=facets, use_case_tags=facets))
        if route == "structured-templates":
            card = record("case_id", "title", "purpose", display=display, preview_url=optional)
            return json_content(record("index_version", total=integer, reference_total=integer,
                                       groups=rows(record("id", "title", cases=rows(card)))))
        if route == "structured-templates/references":
            return json_content(record("index_version", total=integer, cases=rows(record("title", source_id=integer))))
    if product == "v3":
        project = record("project_id", title=optional)
        if route == "workbench-projects" or method == "GET" and route == "projects":
            return json_content(record(projects=rows(project), next_cursor=optional))
        if route in ("projects", "projects/{project_id}"):
            return json_content(record(project=project))
        if route == "project-outputs":
            return json_content(record(items=objects))
        if route.endswith("/export"):
            asset = record("output_id", "job_id", "download_url")
            return json_content(record(manifest=record("job_id", generated_assets=rows(asset))))
        if route.startswith("jobs/") or "/jobs" in route:
            return json_content(record("status", job_id=optional, metadata=record(current_operation=operation),
                                       diagnostic=diagnostic))
    raise ValueError(f"Missing public response description for {method} {product}/{route}")


def operation(method, path, product, source, schemas):
    route = path[len(ROOTS[product])+1:]
    alias = path.replace("assets/upload-url/", "assets/")
    native = source["paths"].get(alias, {}).get(method.lower())
    # Hidden public aliases still had to match a mounted route in _DUMP.
    if native is None and product != "access" and not path.startswith("/api/lab/outputs/"):
        raise ValueError(f"Missing native contract for {method} {path}")
    native = native or {}
    params = []
    receipt_keys = {}
    for param in native.get("parameters", []):
        if param["in"] == "path":
            # Only the original UUID header receipts have this native contract.
            # V1 image-submissions/{key} still represents a legacy body key.
            if param["schema"].get("format") == "uuid":
                receipt_keys[param["name"]] = param
            continue
        if param["name"].lower() == "authorization":
            continue
        if param["name"] == "Idempotency-Key":
            param = {**param, "schema": {"type": "string", "format": "uuid", "pattern": param["schema"]["pattern"]},
                     "description": "UUID v4. Persist before sending. Reuse only with the unchanged original request."}
        if product == "v2" and param["name"] == "view":
            param = {**param, "schema": {"type": "string", "enum": ["compact", "full"]},
                     "description": "Omit to use the key response mode."}
        if product == "v2" and param["name"] == "lang":
            param = {**param, "example": "zh-CN",
                     "description": "Use zh-CN for Chinese display fields and facet labels. Omit for the original response. Keep case_id and filter values unchanged."}
        params.append(param)
    if product == "v2" and method == "POST" and (route.startswith("creative/runs") or "/revisions" in route):
        params.append({"in": "query", "name": "view", "schema": {"type": "string", "enum": ["compact", "full"]},
                       "description": "Omit to use the key response mode."})
    for name in re.findall(r"{(\w+)}", path):
        param = {"name": name, "in": "path", "required": True,
                 "schema": {"type": "string", "pattern": "^" + PARAMETERS.get(name, ID) + "$"}}
        if name in receipt_keys:
            key = receipt_keys[name]
            param["schema"] = {k: key["schema"][k] for k in ("type", "format", "pattern")}
            param["description"] = key["description"]
        params.append(param)
    original = method == "GET" and route == "outputs/{output_id}/download"
    if original:
        params.append({
            "name": "X-Alchemy-Verify-Original", "in": "header", "required": False,
            "schema": {"type": "string", "enum": ["1"]},
            "description": "Request a verified original explicitly. Product API keys enable this automatically.",
        })
    location = "none"
    if any(p["name"] == "Idempotency-Key" for p in params):
        location = "header.Idempotency-Key"
    if product == "v1" and method == "POST" and route in {"image/jobs", "image/jobs/{job_id}/revise", "sessions/{session_id}/messages"}:
        location = "body.idempotency_key"
    cost = billing(method, product, route)
    notes = []
    if method == "GET" and ((product == "v1" and route == "image/history") or
                            (product == "lab" and route in {"history", "rare-style-explorer/history"})):
        notes.append("Keep filters unchanged. Start at offset=0 and advance by the number of returned items, "
                     "not the requested limit. Stop at total. Recheck an empty page before total. Deduplicate by output ID "
                     "and refresh if history changes. History is not proof of customer ownership.")
    if route == "order-ownership":
        notes.append("Read-only API key account check. Proof=key (default) requires X-Alchemy-Order-Key. "
                     "Use proof=history only with a trusted original server-side order and no key. "
                     "Verify the original receipt even on bound orders and cache hits. Verify tenant and customer "
                     "separately. No match, ambiguity or missing evidence returns 404. "
                     "Never retry with weaker evidence or resubmit.")
        notes.append({
            "v1": "Supply the job and parent session. Encode the exact UTF-8 body key as unpadded base64url.",
            "v2": "Use the original operation kind. History only supports originally unkeyed queue entries.",
            "v3": "Supply the job and parent project. Only an original operation_id together with the job key "
                  "can resolve an unassigned job ID after planning completes. History requires both IDs, "
                  "positive server evidence of unkeyed submission and a unique completed operation for that job.",
            "lab": "Supply the original session. The returned ID is canonical even for legacy ses_lab_ aliases.",
        }[product])
    if product == "v1" and route.endswith("/image-submissions"):
        notes.append("Legacy V1 only. Send the exact original body idempotency_key as UTF-8, unpadded base64url in X-Alchemy-Image-Key. Do not trim or normalize.")
    if method == "GET" and product == "v3" and route == "projects/{project_id}":
        notes.append("Use read_only=true to inspect the project without starting an existing handoff.")
    if method == "GET" and product == "v3" and route == "jobs/{job_id}":
        notes.append("Poll the original job with read_only=true&view=compact. This passive view preserves output order, review and settlement state. Omit view for the full response.")
    if cost == "generation":
        notes.append("May incur charges. Do not repeat to recover a lost response.")
    if product == "v1" and route == "sessions/{session_id}/messages":
        notes.append("Only target=image authorizes a paid job. All other targets return job_ids=[] with guidance. "
                     "Save the body key before sending. Look up the original session and key if the response is lost.")
    if product == "v3" and method == "POST" and route == "projects/{project_id}/jobs":
        notes.append("Only active templates with auto_generate use the durable submission key and authorize generation. Without auto_generate this is synchronous planning.")
    if cost == "settlement":
        notes.append("Only for a verified paused settlement on the original job. Confirm before retrying the debit.")
    if cost == "existing":
        notes.append(RECOVERY[product]["resume"])
    if product == "access" and method == "POST":
        notes.append("Requires a key with a workbench product enabled. Protect the single-use ticket.")
    if product == "access" and route == "balance":
        notes.append("Any active product API key reads its owner's shared wallet. No user ID is needed. "
                     "Do not treat an error as zero or use a previous balance_after receipt.")
    if original:
        notes.append("Use only an output from the verified task. Require HTTP 200 and both integrity headers "
                     "for PNG, JPEG or WebP. Compare the complete file after HTTP decompression, before decoding "
                     "or re-encoding. On mismatch discard the partial file and retry only the same GET.")
    if product == "v2" and route.endswith("/download"):
        notes.append("Use direct=true for same-origin original bytes.")
    direct_v2 = product == "v2" and method == "POST" and route in {
        "creative/runs", "image/jobs", "outputs/{output_id}/revisions",
    }
    if direct_v2:
        field, target = ("job_id", "image/jobs") if route == "image/jobs" else ("run_id", "creative/runs")
        notes.append(f"HTTP 202 can contain a receipt before generation finishes. Save {field} and poll "
                     f"GET /api/v2/{target}/{{{field}}}. On response loss look up the saved UUID with "
                     "GET /api/v2/creative/submissions/{submission_id}. Stop on pending_confirmation. Do not resubmit.")
    if cost == "existing" and method == "GET" and route.endswith("jobs/{job_id}"):
        notes.append("Use read_only=true for a passive snapshot.")
    if location != "none":
        notes.append("Use a new key per operation. Never change the body on retry.")
    content = response_content(method, product, route)
    op = {
        "tags": [product],
        "operationId": product + "_" + method.lower() + "_" + re.sub(r"\W+", "_", route).strip("_"),
        "summary": native.get("summary") or method + " " + route,
        "security": [] if path == "/api/v2/health" else [{"BearerAuth": []}],
        "x-alchemy-billing": cost, "x-alchemy-idempotency": location,
        "responses": {
            "2XX": {"description": "Check task status and diagnostic even on HTTP success.", "content": content},
            "default": {"$ref": "#/components/responses/Failure"},
        },
    }
    if original:
        op["responses"]["2XX"].update({
            "description": "Original file bytes. Both integrity headers accompany verified image responses.",
            "headers": {
                "X-Alchemy-Original-Bytes": {
                    "description": "Length of the original file in bytes after HTTP decompression.",
                    "schema": {"type": "integer", "format": "int64", "minimum": 1},
                },
                "X-Alchemy-Original-SHA256": {
                    "description": "Lowercase hexadecimal SHA-256 digest of those same original file bytes.",
                    "schema": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                },
            },
        })
    if product == "access" and route == "balance":
        op["summary"] = "Read the current account balance"
        op["responses"]["2XX"]["description"] = "Current balance for the authenticated key owner."
    if direct_v2:
        op["responses"]["202"] = {
            "description": "Original receipt or current snapshot. Only a terminal status proves completion.",
            "headers": {
                "Location": {"description": "Relative original status URL when pending.", "schema": {"type": "string"}},
                "Retry-After": {"description": "Suggested delay before the next GET in seconds.", "schema": {"type": "integer"}},
            },
            "content": content,
        }
    if notes:
        op["description"] = " ".join(notes)
    models = source["components"]["schemas"]
    namespace = "v2" if product == "v2" else "web"
    if params:
        op["parameters"] = public_schema(params, namespace, models, schemas)
    body = request_body(method, route, product, native)
    if body:
        op["requestBody"] = public_schema(body, namespace, models, schemas)
    return op


def build():
    web, v2 = native_schema(False), native_schema(True)
    paths, schemas = {}, {}
    for (method, path), product in OPERATIONS.items():
        op = operation(method, path, product, v2 if product == "v2" else web, schemas)
        paths.setdefault(path, {})[method.lower()] = op
    generation_schemas(schemas)
    codes = {code: message for code, message in _HTTP.values()}
    codes.update(_CODES)
    field_errors = {
        **_FIELD_RULES,
        **{key: label for key, (_, label) in _LIMITS.items()},
        **{key: codes[key] for key in (*_V2_BINDING_FIELDS, "v3_upload_role_invalid")},
        "uuid4": _UUID_HINT,
    }
    diagnostic = {"type": "object", "properties": {
        **{key: {"type": "string"} for key in ("request_id", "product", "stage", "code", "message", "action", "hint", "task_id")},
        "http_status": {"type": "integer"}, "retry_after_seconds": {"type": "integer"},
        "fields": {"type": "array", "items": {"type": "object", "properties": {
            **{key: {"type": "string"} for key in ("path", "type", "reason")},
            "limit": {"type": "number", "description": "Optional validation bound, never the submitted value. "
                      "Use type for the comparison and reason for the localized message."},
        }}},
    }}
    schemas["DeveloperDiagnostic"] = diagnostic
    return {
        "openapi": "3.1.0", "info": {
            "title": "Alchemy Developer API", "version": "1.0.0",
            "description": ("Server-side keys only. Check /api/access/capabilities for enabled products. "
                            "Use Accept-Language: en for English diagnostics. Save identifiers before polling. "
                            "Billing: generation can authorize new charges, existing can continue a previous authorization, "
                            "settlement can finalize an existing debit, none does not authorize generation. "
                            "Never use a write as a status check."),
        },
        "servers": [{"url": "https://alchemy.aiself.vip"}],
        "paths": paths, "components": {
            "securitySchemes": {"BearerAuth": {"type": "http", "scheme": "bearer"}},
            "schemas": schemas,
            "responses": {"Failure": {
                "description": "Keep request_id for support. Preserve the original task and never log secrets or payloads.",
                "headers": {"X-Request-ID": {"schema": {"type": "string"}},
                            "Retry-After": {"schema": {"type": "string"}}},
                "content": json_content({"type": "object", "properties": {"detail": {}, "diagnostic": diagnostic}}),
            }},
        },
        "x-alchemy-mcp": mcp_index(),
        "x-alchemy-recovery": {product: recovery_index(product) for product in RECOVERY},
        "x-alchemy-errors": {key: {"zh-CN": value, "en": MESSAGES[key]} for key, value in codes.items()},
        "x-alchemy-field-errors": {
            key: {"zh-CN": label, "en": FIELDS.get(key) or MESSAGES[key]} for key, label in field_errors.items()
        },
        "x-alchemy-http-errors": {str(status): code for status, (code, _) in _HTTP.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    spec = json.dumps(build(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    target = DOWNLOADS / SPEC_NAME
    if args.check:
        if target.read_text(encoding="utf-8") != spec:
            raise SystemExit("Stale public API contract. Rebuild the schema and the developer kit.")
    else:
        target.write_bytes(spec.encode("utf-8"))
    print(f"{len(OPERATIONS)} published operations in {target.name}")
