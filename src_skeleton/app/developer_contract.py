"""Public product routes. Adding a native handler never grants API-key access."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re

from app.static_versions import download_url

ROOTS = {"v1": "/v1", "v2": "/api/v2", "v3": "/api/v3/creative-agent", "lab": "/api/lab", "access": "/api/access"}
SPEC_NAME = "ALCHEMY_OPENAPI.json"
ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"
PARAMETERS = {
    "asset_path": r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*",
    "version": r"[0-9a-f]{16}",
    "source_id": r"[1-9][0-9]*",
    "variant": r"(?:grid|preview|sample-grid|original)",
}
# Explicit grants only. The public schema builder checks both applications.
_ROUTES = {
    "v1": """
GET order-ownership
DELETE image/history/{output_id}
GET assets/{asset_id}
GET assets/{asset_id}/content
GET image/history
GET image/jobs/{job_id}
GET outputs/{output_id}/download
GET outputs/{output_id}/preview
GET outputs/{output_id}/thumbnail
GET providers
GET session-submissions/{key}
GET sessions/{session_id}/events
GET sessions/{session_id}/image-submissions/{key}
GET sessions/{session_id}/image-submissions
GET veyra/usage
POST assets/upload-url
POST assets/upload-url/{asset_id}/complete
POST assets/{asset_id}/complete
POST assets/{asset_id}/masks
POST image/jobs
POST image/jobs/{job_id}/cancel
POST image/jobs/{job_id}/resume
POST image/jobs/{job_id}/revise
POST sessions
POST sessions/{session_id}/messages
PUT assets/upload-url/{asset_id}/content
PUT assets/{asset_id}/content
PUT assets/{asset_id}/intent
PUT image/history/{output_id}/favorite
""",
    "v2": """
GET order-ownership
DELETE image/history/{output_id}
GET case-assets/{asset_path}
GET case-profiles/{case_id}
GET case-thumbnails/{asset_path}
GET creative/runs/{run_id}
GET creative/submissions/{submission_id}
GET health
GET image/history
GET image/history/{output_id}/preview
GET image/history/{output_id}/thumbnail
GET image/jobs/{job_id}
GET outputs/{output_id}/download
GET prompt-cases/{case_id}
GET provider-capabilities
GET structured-templates
GET structured-templates/media/{version}/{source_id}/{variant}
GET structured-templates/references
GET templates
GET templates/index
GET templates/page
GET uploads/{asset_id}
GET uploads/{asset_id}/content
GET veyra/history
GET veyra/usage
POST creative/runs
POST creative/runs/async
POST image/history/{output_id}/reference-asset
POST image/jobs
POST image/jobs/{job_id}/cancel
POST image/jobs/{job_id}/resume
POST outputs/{output_id}/feedback
POST outputs/{output_id}/revisions
POST outputs/{output_id}/revisions/async
POST prompt-cases/search
POST uploads
POST uploads/{asset_id}/complete
PUT image/history/{output_id}/favorite
PUT uploads/{asset_id}/content
""",
    "v3": """
GET order-ownership
GET jobs/{job_id}
GET jobs/{job_id}/export
GET outputs/{output_id}/download
GET outputs/{output_id}/preview
GET outputs/{output_id}/thumbnail
GET project-outputs
GET project-submissions/{key}
GET projects
GET projects/{project_id}
GET projects/{project_id}/job-submissions/{key}
GET projects/{project_id}/planning-operations/{operation_id}
GET uploads/{asset_id}
GET uploads/{asset_id}/content
GET workbench-projects
POST jobs/{job_id}/resume
POST projects
POST projects/{project_id}/jobs
POST projects/{project_id}/jobs/{job_id}/generate
POST projects/{project_id}/jobs/{job_id}/select
POST uploads
POST uploads/{asset_id}/complete
PUT uploads/{asset_id}/content
""",
    "lab": """
GET order-ownership
GET history
GET modules
GET outputs/{output_id}/preview
GET outputs/{output_id}/download
GET rare-style-explorer/history
GET rare-style-explorer/sessions/{session_id}
GET rare-style-explorer/styles
GET rare-style-explorer/submissions/{submission_id}
GET uploads/{asset_id}
GET uploads/{asset_id}/content
POST rare-style-explorer/sessions
POST rare-style-explorer/sessions/{session_id}/cancel
POST rare-style-explorer/sessions/{session_id}/favorites
POST rare-style-explorer/sessions/{session_id}/resume
POST rare-style-explorer/styles/search
POST uploads
POST uploads/{asset_id}/complete
PUT uploads/{asset_id}/content
""",
    "access": """
GET balance
GET capabilities
POST workbench/open
""",
}

OPERATIONS = {
    (method, ROOTS[product] + "/" + path): product
    for product, lines in _ROUTES.items()
    for method, path in (line.split() for line in lines.strip().splitlines())
}


def sample_path(path):
    samples = {"version": "0123456789abcdef", "source_id": "42", "variant": "grid", "asset_path": "x/pic.png"}
    return re.sub(r"\{(\w+)\}", lambda m: samples.get(m[1], "item_1"), path)


def _compile(path):
    return re.compile("".join(PARAMETERS.get(part, ID) if i % 2 else re.escape(part)
                              for i, part in enumerate(re.split(r"\{(\w+)\}", path))))


_MATCHERS = [(method, _compile(path), product) for (method, path), product in OPERATIONS.items()]


def surface_for_path(method, path):
    for verb, pattern, product in _MATCHERS:
        if verb == method and pattern.fullmatch(path):
            return "capabilities" if product == "access" else product
    return None


@lru_cache(maxsize=1)
def _tool_index():
    # Built from the shipped MCP schemas. Only the index survives parsing.
    spec = Path(__file__).parent / "static" / "downloads" / SPEC_NAME
    return json.loads(spec.read_text(encoding="utf-8"))["x-alchemy-mcp"]


def capabilities_for(surfaces):
    tools = _tool_index()
    return {
        "api": {k: ROOTS[k] for k in surfaces},
        "mcp": {k: tools[k] for k in surfaces},
        "shared_mcp": tools["shared"],
        "openapi": download_url(SPEC_NAME),
        "developer_guide": download_url("ALCHEMY_DEVELOPER_API.md"),
        "developer_guide_en": download_url("ALCHEMY_DEVELOPER_API.en.md"),
        "developer_kit": download_url("alchemy-developer-kit.zip"),
        "operations": [f"{m} {p}" for (m, p), product in OPERATIONS.items()
                       if product == "access" or product in surfaces],
    }
