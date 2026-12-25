"""Connect the existing workbench to the desktop MCP Apps host."""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, wait
from hashlib import sha256
from importlib.resources import files
import json
import re
from pathlib import Path
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request

from .mcp_http import CASE_SEARCH, read_grid
from .versioned_tools import VersionedToolError, VersionedTools, discovery_fields


WORKBENCH_URI = "ui://alchemy/workbench.html"
WORKBENCH_MIME = "text/html;profile=mcp-app"
CATALOG_TOOL_NAME = "alchemy_workbench_catalog"
CATALOG_TOOL = {
    "name": CATALOG_TOOL_NAME,
    "description": "Read available products, V2 cases, LAB styles or recent V3 basic projects.",
    "inputSchema": {
        "type": "object",
        "properties": {"path": {"type": "string", "maxLength": 2048}, "body": {"type": "object"},
                       "grid": {"type": "string", "enum": ["lead", "tile"]}},
        "required": ["path"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
    "_meta": {"ui": {"visibility": ["app"]}},
}
_THUMB_PATH = re.compile(r"/api/v2/case-thumbnails/(?:grid|preview)/images/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+")
_LAB_SAMPLE_PATH = re.compile(r"/static/lab-style-samples/[A-Z][0-9]{3}-[0-9a-f]{12}\.webp")
_PAGE_PATH = re.compile(r"/api/v2/templates/page\?limit=12(?:&cursor=[A-Za-z0-9_%+.-]{1,1024})?")
_CASE_PATH = re.compile(r"/api/v2/prompt-cases/[A-Za-z0-9][A-Za-z0-9_-]{0,127}")
_STYLE_PATH = "/api/lab/rare-style-explorer/styles"
_LAB_SEARCH_PATH = _STYLE_PATH + "/search"
_V3_PROJECTS_PATH = "/api/v3/creative-agent/workbench-projects"
_STRUCTURED_TEMPLATES_PATH = "/api/v2/structured-templates"
_STRUCTURED_REFERENCES_PATH = _STRUCTURED_TEMPLATES_PATH + "/references"
_STRUCTURED_MEDIA_PATH = re.compile(
    _STRUCTURED_TEMPLATES_PATH + r"/media/[0-9a-f]{16}/[1-9][0-9]*/(?:grid|preview|sample-grid|original)"
)
_SEARCH_PATH = CASE_SEARCH
_MAX_THUMB_BYTES = 2 * 1024 * 1024
_MAX_ORIGINAL_BYTES = 4 * 1024 * 1024


def read_panel_catalog(client: VersionedTools, args: dict):
    path = args.get("path")
    body = args.get("body")
    if not isinstance(path, str) or len(path) > 2048:
        raise VersionedToolError("workbench_catalog_route_not_allowed", http_status=403)
    if "grid" in args:
        ordinary = (_THUMB_PATH.fullmatch(path) and path.startswith("/api/v2/case-thumbnails/grid/")
                    and path.rsplit("/", 1)[1] not in {".", ".."})
        structured = _STRUCTURED_MEDIA_PATH.fullmatch(path) and path.endswith(("/grid", "/sample-grid"))
        if body is not None or args["grid"] not in ("lead", "tile") or not (ordinary or structured):
            raise VersionedToolError("workbench_catalog_route_not_allowed", http_status=403)
        return _panel_grids.read(client, path, lead=args["grid"] == "lead")
    if body is not None:
        query = body.get("query_text") if isinstance(body, dict) else None
        if path == _SEARCH_PATH and isinstance(query, str) and len(query) <= 500:
            payload = {"query_text": query, "limit": 24, **discovery_fields(body)}
            if "library" in body:
                if body["library"] not in ("evolink", "structured", "all"):
                    raise VersionedToolError("invalid_case_search_library", http_status=422)
                payload["library"] = body["library"]
            if "facet" in body:
                if not isinstance(body["facet"], str) or len(body["facet"]) > 128:
                    raise VersionedToolError("invalid_case_search_facet", http_status=422)
                payload["facet"] = body["facet"]
            cursor = body.get("cursor")
            if cursor is not None:
                if not isinstance(cursor, str) or len(cursor) > 64:
                    raise VersionedToolError("invalid_case_search_cursor", http_status=422)
                payload["cursor"] = cursor
            return client._request("POST", path, payload)
        if path == _LAB_SEARCH_PATH and isinstance(query, str) and len(query) <= 500:
            family = body.get("family_filter")
            if family is None or (isinstance(family, str) and re.fullmatch(r"[a-z]{1,20}", family)):
                return client._request("POST", path, {"query_text": query, "family_filter": family,
                                                      "limit": 620, "diversity_level": "medium"})
    elif path == "/api/access/capabilities":
        payload = client._request("GET", path)
        return {"surfaces": [mode for mode in ("v1", "v2", "v3", "lab") if mode in payload.get("surfaces", [])]}
    elif path in {_STYLE_PATH, _V3_PROJECTS_PATH, _STRUCTURED_TEMPLATES_PATH, _STRUCTURED_REFERENCES_PATH} or _PAGE_PATH.fullmatch(path) or _CASE_PATH.fullmatch(path):
        return client._request("GET", path)
    elif _THUMB_PATH.fullmatch(path) and path.rsplit("/", 1)[1] not in {".", ".."}:
        return _read_thumbnail(client, path)
    elif _STRUCTURED_MEDIA_PATH.fullmatch(path):
        limit = _MAX_ORIGINAL_BYTES if path.endswith("/original") else _MAX_THUMB_BYTES
        return _read_thumbnail(client, path, max_bytes=limit)
    elif _LAB_SAMPLE_PATH.fullmatch(path):
        return _read_thumbnail(client, path, authenticated=False)
    raise VersionedToolError("workbench_catalog_route_not_allowed", http_status=403)


def _read_thumbnail(client: VersionedTools, path: str, *, authenticated: bool = True,
                    max_bytes: int = _MAX_THUMB_BYTES) -> dict[str, str]:
    headers = {"Accept": "image/webp, image/png, image/jpeg"}
    if authenticated:
        headers["Authorization"] = "Bearer " + client._token
    request = Request(client.base_url + path, headers=headers)
    try:
        if (path.startswith("/api/v2/case-thumbnails/grid/") or
                (_STRUCTURED_MEDIA_PATH.fullmatch(path) and path.endswith(("/grid", "/sample-grid")))):
            kind, image = read_grid(client._catalog_opener, request, limit=max_bytes,
                                    error_type=VersionedToolError, token=client._token)
        else:
            with client._opener.open(request, timeout=18) as response:
                kind = response.headers.get_content_type()
                image = response.read(max_bytes + 1)
    except HTTPError as error:
        error.close()
        raise VersionedToolError("workbench_thumbnail_unavailable", http_status=error.code) from None
    except (URLError, OSError):
        raise VersionedToolError("workbench_thumbnail_unavailable") from None
    if kind not in {"image/webp", "image/png", "image/jpeg"} or not 0 < len(image) <= max_bytes:
        raise VersionedToolError("workbench_thumbnail_invalid")
    return {"mime_type": kind, "image_base64": base64.b64encode(image).decode("ascii")}


class _GridReads:
    """Only the serial stdio dispatcher owns the map. Workers do one image GET each."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="v2-grid")
        self.reads = {}

    def read(self, client, path, *, lead):
        # A discarded view stops collecting. Keep a bounded set of unclaimed
        # replies for at most the panel call window, never a queue of old GETs.
        now = monotonic()
        key = (client.base_url, sha256(client._token.encode()).digest(), path)
        for other, (started, future) in list(self.reads.items()):
            if future.done() and now - started >= 25:
                del self.reads[other]
        if key not in self.reads:
            running = sum(not f.done() for _, f in self.reads.values())
            if running >= (2 if lead else 1):
                return {"pending": True, "busy": True}
            if len(self.reads) >= 6:
                oldest_ready = next(k for k, (_, f) in self.reads.items() if f.done())
                del self.reads[oldest_ready]
            future = self.pool.submit(_read_thumbnail, client, path)
            self.reads[key] = (now, future)
        _, future = self.reads[key]
        # A tile may become the next search lead. Collect it as soon as it is
        # ready, yielding periodically so another query can supersede it.
        if lead and not future.done():
            wait([future], timeout=0.1)
        if not future.done():
            return {"pending": True}
        del self.reads[key]
        return future.result()


_panel_grids = _GridReads()


def workbench_resource() -> dict[str, str]:
    return {"uri": WORKBENCH_URI, "name": "Alchemy workbench", "mimeType": WORKBENCH_MIME}


def workbench_panel_html() -> str:
    module = files(__package__)
    assets = module.joinpath("workbench_assets")
    if not assets.is_dir():
        assets = Path(__file__).resolve().parents[2] / "src_skeleton" / "app" / "static"
    page = (assets / "codex-workbench.html").read_text(encoding="utf-8")
    style = (assets / "codex-workbench.css").read_text(encoding="utf-8")
    logo_script = (assets / "alchemy-logo.js").read_text(encoding="utf-8")
    logo_sources = [
        "data:image/webp;base64," + base64.b64encode(logo.read_bytes()).decode("ascii")
        for logo in sorted((assets / "alchemy-logo").iterdir(), key=lambda logo: logo.name)
        if logo.name.endswith(".webp")
    ]
    quantity = (assets / "lab-quantity.js").read_text(encoding="utf-8")
    structured_library = (assets / "v2-structured-library.js").read_text(encoding="utf-8")
    structured_style = (assets / "v2-structured-library.css").read_text(encoding="utf-8")
    locale_style = (assets / "alchemy-locale.css").read_text(encoding="utf-8")
    locale_catalog = (assets / "alchemy-locale-en.js").read_text(encoding="utf-8")
    locale_script = (assets / "alchemy-locale.js").read_text(encoding="utf-8")
    state = (assets / "codex-workbench-state.mjs").read_text(encoding="utf-8").replace("export ", "")
    app = (assets / "codex-workbench.mjs").read_text(encoding="utf-8").split("\n", 1)[1]
    bridge = module.joinpath("workbench_panel_host.js").read_text(encoding="utf-8")
    samples = {
        name: "data:image/jpeg;base64," + base64.b64encode((assets / name).read_bytes()).decode("ascii")
        for name in ("codex-lab-chrome-v1.jpg", "codex-lab-copper-v1.jpg", "codex-lab-lacquer-v1.jpg")
    }
    loader = f"globalThis.alchemyWorkbenchPanel = connectWorkbenchPanel({json.dumps(samples)});"
    # The website's cache keys change independently of the ZIP. Match the
    # asset path only, and never rescan the inlined scripts for HTML tags.
    inline = {
        "codex-workbench.css": f"<style>{style}</style>",
        "v2-structured-library.css": f"<style>{structured_style}</style>",
        "alchemy-logo.js": f'<script type="module">globalThis.alchemyLogoSources = {json.dumps(logo_sources)};\n{logo_script}</script>',
        "lab-quantity.js": "",
        "v2-structured-library.js": "",
        "codex-workbench.mjs": f'<script type="module">{quantity}\n{structured_library}\n{bridge}\n{loader}\n{state}\n{app}</script>',
        "alchemy-locale.css": f"<style>{locale_style}</style>",
        "alchemy-locale-en.js": "",
        "alchemy-locale.js": f'<script type="module">{locale_catalog}\n{locale_script}</script>',
    }
    page = re.sub(
        r"""<(?:link|script)\b[^>]*?\s(?:href|src)=["']/static/([^"'?#]+)(?:[?#][^"']*)?["'][^>]*>(?:\s*</script>)?""",
        lambda match: inline[match[1]],
        page,
    )
    return (
        page.replace('<a href="/" class="brand">Alchemy</a>', '<span class="brand">Alchemy</span>')
        .replace("<body>", '<body class="mcp-workbench">', 1)
    )
