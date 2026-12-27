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
from app.developer_api import _CODES, _HTTP
from app.developer_messages import MESSAGES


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

def response_content(method, product, route):
    """Stable receipt fields only. Leave the product's optional result details open."""
    def record(*fields, **nested):
        return {"type": "object", "properties": {**{k: {"type": "string"} for k in fields}, **nested}}

    if method == "GET":
        if route.endswith("/events"):
            return {"text/event-stream": {}}
        if (route.endswith(("/content", "/thumbnail", "/preview", "/download"))
                or route.startswith(("case-assets/", "case-thumbnails/", "structured-templates/media/"))):
            return {"image/*": {"schema": {"type": "string", "format": "binary"}}}
        if route == "creative/submissions/{submission_id}":
            return json_content({"oneOf": [{"type": "object", "required": [key], "properties": {
                key: {"type": "string"}}} for key in ("run_id", "job_id")]})
        if route == "session-submissions/{key}":
            return json_content(record("session_id"))
        if "/image-submissions/" in route or route.endswith("/image-submissions"):
            return json_content(record("session_id", "job_id"))
        if route == "project-submissions/{key}":
            return json_content(record("project_id"))
        if "/job-submissions/" in route:
            return json_content(record("project_id", "operation_id", "job_id"))
        if "/planning-operations/" in route:
            return json_content(record("operation_id", "state", "job_id", terminal={"type": "boolean"}))
    if product == "v1" and route == "sessions/{session_id}/messages":
        return json_content(record("message_id", "assistant_text", job_ids={"type": "array", "items": {"type": "string"}}))
    if product == "lab" and route.startswith(("rare-style-explorer/submissions/", "rare-style-explorer/sessions")):
        return json_content(record(session=record("id", "status"), board=record("session_id")))
    if product == "v2" and (route.startswith("creative/runs") or "/revisions" in route):
        return json_content(record(
            "run_id", "status",
            failure_code={"type": ["string", "null"], "description": "Known planning or delivery failure, when available. Check diagnostic.stage and x-alchemy-errors before taking action."},
            next_actions={"type": "array", "items": {"type": "string"}},
            generation_jobs={"type": "array", "items": record("job_id", "status")},
        ))
    if route.startswith("image/jobs"):
        return json_content(record("id" if product == "v1" else "job_id", "status"))
    if product == "v3" and (route == "jobs/{job_id}" or route == "projects/{project_id}/jobs"):
        return json_content(record("job_id", "status", metadata=record(
            current_operation=record("operation_id", "state", "job_id"))))
    return json_content({})


def operation(method, path, product, source, schemas):
    route = path[len(ROOTS[product])+1:]
    alias = path.replace("assets/upload-url/", "assets/")
    native = source["paths"].get(alias, {}).get(method.lower())
    # Hidden public aliases still had to match a mounted route in _DUMP.
    if native is None and product != "access" and not path.startswith("/api/lab/outputs/"):
        raise ValueError(f"Missing native contract for {method} {path}")
    native = native or {}
    params = []
    for param in native.get("parameters", []):
        if param["in"] == "path" or param["name"].lower() == "authorization":
            continue
        if param["name"] == "Idempotency-Key":
            param = {**param, "schema": {"type": "string", "format": "uuid"},
                     "description": "UUID v4. Persist before sending. Reuse only with the unchanged original request."}
        if product == "v2" and param["name"] == "view":
            param = {**param, "schema": {"type": "string", "enum": ["compact", "full"]},
                     "description": "Omit to use the key response mode."}
        params.append(param)
    if product == "v2" and method == "POST" and (route.startswith("creative/runs") or "/revisions" in route):
        params.append({"in": "query", "name": "view", "schema": {"type": "string", "enum": ["compact", "full"]},
                       "description": "Omit to use the key response mode."})
    for name in re.findall(r"{(\w+)}", path):
        params.append({"name": name, "in": "path", "required": True,
                       "schema": {"type": "string", "pattern": "^" + PARAMETERS.get(name, ID) + "$"}})
    location = "none"
    if any(p["name"] == "Idempotency-Key" for p in params):
        location = "header.Idempotency-Key"
    if product == "v1" and method == "POST" and route in {"image/jobs", "image/jobs/{job_id}/revise", "sessions/{session_id}/messages"}:
        location = "body.idempotency_key"
    cost = billing(method, product, route)
    notes = []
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
    codes = {code: message for code, message in _HTTP.values()}
    codes.update(_CODES)
    diagnostic = {"type": "object", "properties": {
        **{key: {"type": "string"} for key in ("request_id", "product", "stage", "code", "message", "action", "hint", "task_id")},
        "http_status": {"type": "integer"}, "retry_after_seconds": {"type": "integer"},
        "fields": {"type": "array", "items": {"type": "object", "properties": {
            key: {"type": "string"} for key in ("path", "type", "reason")
        }}},
    }}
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
        "x-alchemy-recovery": {k: {**v, "wait": WAIT} for k, v in RECOVERY.items()},
        "x-alchemy-errors": {key: {"zh-CN": value, "en": MESSAGES[key]} for key, value in codes.items()},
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
