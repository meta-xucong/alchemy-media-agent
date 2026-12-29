"""Exercise the published key contract independently of browser or provider credentials."""
from hashlib import sha256
from pathlib import Path
import json
import re
import zipfile

import pytest

from test_api_access_keys import native, headers


DOWNLOADS = Path(__file__).resolve().parents[1]/"src_skeleton/app/static/downloads"
SPEC = DOWNLOADS/"ALCHEMY_OPENAPI.json"


def test_v2_localization_is_read_only_and_reaches_the_catalog(native, monkeypatch):
    import httpx
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    localized = {
        path: op for path, methods in spec["paths"].items() for op in methods.values()
        if path.startswith("/api/v2/") and any(p["name"] == "lang" for p in op.get("parameters", []))
    }
    assert set(localized) == {
        "/api/v2/prompt-cases/search", "/api/v2/prompt-cases/{case_id}", "/api/v2/templates",
        "/api/v2/templates/page", "/api/v2/templates/index", "/api/v2/structured-templates",
    }
    for path, op in localized.items():
        assert op["x-alchemy-billing"] == "none"
        schema = op["responses"]["2XX"]["content"]["application/json"]["schema"]
        assert ('"label"' if path.endswith("/index") else '"display"') in json.dumps(schema)

    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET", "isolated")
    calls = []

    async def reply(self, method, url, **kwargs):
        calls.append((method, httpx.URL(url).raw_path, json.loads(kwargs["content"])))
        return httpx.Response(200, json={"cases": [{"case_id": "sample", "display": {"title": "示例"}}]})

    monkeypatch.setattr(httpx.AsyncClient, "request", reply)
    auth = headers(native.store.create(101, "test")["secret"])
    path = "/api/v2/prompt-cases/search?lang=zh-CN"
    body = {"query_text": "coffee", "limit": 24}
    res = native.client.post(path, headers=auth, json=body)
    assert res.status_code == 200 and res.json()["cases"][0]["display"]["title"] == "示例"
    assert calls == [("POST", path.encode(), body)]


def test_public_parameters_and_delivery_fields_are_machine_readable():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    keys = 0
    for route, methods in spec["paths"].items():
        for method, op in methods.items():
            for p in op.get("parameters", []):
                if p["name"] == "Idempotency-Key":
                    keys += 1
                    pattern = p["schema"]["pattern"]
                    assert re.fullmatch(pattern, "12345678-1234-4123-a123-1234567890ab")
                    assert not re.fullmatch(pattern, "12345678-1234-1123-a123-1234567890ab")
            content = op["responses"]["2XX"]["content"]
            if "application/json" in content:
                assert content["application/json"]["schema"].get("properties"), (route, method)
    assert keys == 9
    schemas = spec["components"]["schemas"]
    assert {"required": ["count"]} in schemas["web_ExplorationRequest"]["not"]["anyOf"]
    message = schemas["web_MessageRequest"]
    assert message["if"]["properties"]["target"]["const"] == "image"
    preferences = message["then"]["properties"]["preferences"]
    assert preferences["properties"]["count"]["maximum"] == 10
    assert {"required":["target_count"]} in preferences["not"]["anyOf"]
    for name in ("web_CreateProjectJobRequest", "web_GenerateJobRequest"):
        metadata = schemas[name]["properties"]["metadata"]
        assert {"required":["target_count"]} in metadata["not"]["anyOf"]
    assert "422" in schemas["web_ImageOutputOptions"]["properties"]["size"]["description"]
    for model in ["v2_CreateCreativeRunRequest", "v2_CreateRevisionRunRequest"]:
        assert {"required": ["aspect_ratio"]} in schemas[model]["not"]["anyOf"]
        options = schemas[model]["properties"]["output"]
        assert {"required": ["ratio"]} in options["not"]["anyOf"]
        output = options["properties"]
        assert output["count"]["minimum"] == 1 and output["count"]["maximum"] == 8
        assert "3:4" in output["aspect_ratio"]["examples"] and "size" in output
    assert schemas["v2_CreateCreativeRunRequest"]["anyOf"]
    for model in ["web_CreateProjectJobRequest", "web_GenerateJobRequest"]:
        meta = schemas[model]["properties"]["metadata"]["properties"]
        assert meta["requested_image_count"]["minimum"] == 1 and "requested_image_size" in meta
    get = spec["paths"]["/api/v2/creative/runs/{run_id}"]["get"]
    run = get["responses"]["2XX"]["content"]["application/json"]["schema"]["properties"]
    child = run["generation_jobs"]["items"]["properties"]
    assert "run_id" in child and "diagnostic" in run
    assert {"job_id","output_id","url"} <= child["outputs"]["items"]["properties"].keys()


def test_receipt_keys_match_original_submission_contract_without_narrowing_legacy_image_keys():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    paths = spec["paths"]
    protected = {
        "/v1/session-submissions/{key}", "/api/v2/creative/submissions/{submission_id}",
        "/api/v3/creative-agent/project-submissions/{key}",
        "/api/v3/creative-agent/projects/{project_id}/job-submissions/{key}",
        "/api/lab/rare-style-explorer/submissions/{submission_id}",
    }
    headers = [param["schema"] for item in paths.values() for op in item.values()
               for param in op.get("parameters", []) if param["name"] == "Idempotency-Key"]
    assert headers and all(item == headers[0] for item in headers)
    found = set()
    for path, item in paths.items():
        for p in item.get("get", {}).get("parameters", []):
            if p["in"] != "path":
                continue
            if path in protected and p["name"] in {"key", "submission_id"}:
                found.add(path)
                assert p["schema"] == headers[0] and "UUID v4" in p["description"]
                pattern = p["schema"]["pattern"]
                for key in ("12345678-1234-4123-a123-1234567890ab", "ABCDEF01-1111-4222-8444-123456789ABC"):
                    assert re.fullmatch(pattern, key)
                for key in ("legacy_1", "12345678-1234-1123-a123-1234567890ab",
                            "12345678-1234-4123-7123-1234567890ab", "a" * 32):
                    assert not re.fullmatch(pattern, key)
            elif path in protected or "/image-submissions/" in path:
                assert re.fullmatch(p["schema"]["pattern"], "legacy_1")
    assert found == protected
    for path in ("/v1/image/history", "/api/lab/history", "/api/lab/rare-style-explorer/history"):
        op = paths[path]["get"]
        size = next(p["schema"] for p in op["parameters"] if p["name"] == "limit")
        assert (size["minimum"], size["default"], size["maximum"]) == (1, 50, 1000)
        assert "offset" in op["description"] and "items" in op["description"]
    fields = spec["components"]["schemas"]["DeveloperDiagnostic"]["properties"]["fields"]
    assert fields["items"]["properties"]["limit"]["type"] == "number"


def test_field_error_catalog_matches_the_public_diagnostics_in_both_languages():
    from app.developer_api import _FIELD_RULES, _LIMITS, _UUID_HINT, _V2_BINDING_FIELDS, _CODES
    from app.developer_messages import FIELDS, MESSAGES

    catalog = json.loads(SPEC.read_text(encoding="utf-8"))["x-alchemy-field-errors"]
    expected = {**_FIELD_RULES, **{k: v[1] for k, v in _LIMITS.items()}, "uuid4": _UUID_HINT,
                **{k: _CODES[k] for k in (*_V2_BINDING_FIELDS, "v3_upload_role_invalid")}}
    assert catalog.keys() == expected.keys()
    for kind, label in expected.items():
        assert catalog[kind] == {"zh-CN": label, "en": FIELDS.get(kind) or MESSAGES[kind]}


def test_published_operations_match_policy_and_packaged_tools():
    from app.api_access import key_allows
    from app.developer_contract import OPERATIONS, sample_path

    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    operations = {(verb.upper(), path): op for path, item in spec["paths"].items() for verb, op in item.items()}
    assert set(operations) == set(OPERATIONS)
    assert len({op["operationId"] for op in operations.values()}) == len(operations)
    for (method, path), op in operations.items():
        product = OPERATIONS[method, path]
        assert key_allows(method, sample_path(path), [product])
        if product != "access":
            assert not key_allows(method, sample_path(path), [])
        assert op["security"] == ([] if path == "/api/v2/health" else [{"BearerAuth": []}])
        assert op["x-alchemy-billing"] in {"none", "generation", "settlement", "existing"}
        assert op["x-alchemy-idempotency"] in {"none", "header.Idempotency-Key", "body.idempotency_key"}
        assert "default" in op["responses"]
    assert operations["POST", "/v1/image/jobs"]["x-alchemy-idempotency"] == "body.idempotency_key"
    messages = operations["POST", "/v1/sessions/{session_id}/messages"]
    assert messages["x-alchemy-idempotency"] == "body.idempotency_key"
    assert messages["x-alchemy-billing"] == "generation" and "target=image" in messages["description"]
    response = messages["responses"]["2XX"]["content"]["application/json"]["schema"]
    assert response["properties"]["job_ids"]["items"]["type"] == "string"
    assert operations["POST", "/api/v2/creative/runs/async"]["x-alchemy-idempotency"] == "header.Idempotency-Key"
    for p in ("v1","v2","v3","lab"):
        flow = spec["x-alchemy-recovery"][p]
        assert flow["lookup"] and flow["wait"] and flow["resume"]
    assert "veyra_user_id" not in json.dumps(spec["components"]["schemas"])
    with zipfile.ZipFile(DOWNLOADS/"alchemy-developer-kit.zip") as z:
        assert json.loads(z.read(SPEC.name)) == spec
    with zipfile.ZipFile(DOWNLOADS/"alchemy-api-mcp-v1.zip") as z:
        assert z.testzip() is None
    from scripts.build_alchemy_public_api import mcp_index
    assert spec["x-alchemy-mcp"] == mcp_index()


@pytest.mark.parametrize("method,path", [
    ("GET","/api/v3/creative-agent/templates"), ("GET","/api/lab/outputs/x/thumbnail"),
    ("GET","/api/v2/task-queue/status"), ("POST","/api/v2/resource-providers/test/sync"),
    ("GET","/api/v2/runtime/model-settings"), ("POST","/api/access/keys"),
    ("GET","/api/v2/structured-templates/media/abcd/012/grid"),
])
def test_private_or_missing_routes_are_never_offered(method,path):
    from app.api_access import key_allows
    assert not key_allows(method, path, ["lab","v1","v2","v3"])


def test_only_content_versioned_developer_files_are_cached_long_term():
    from scripts.build_alchemy_developer_kit import cache_config
    nginx = (Path(__file__).resolve().parents[1] / "alchemy-media-agent.nginx.conf").read_text(encoding="utf-8")
    assert nginx == cache_config(nginx, (DOWNLOADS / "alchemy-developer-kit.zip").read_bytes())
    rules = nginx.split("map $request_uri $alchemy_developer_cache {", 1)[1].split("\n}", 1)[0]
    entries = {}
    for line in rules.strip().splitlines():
        match = re.fullmatch(r' *(default|"[^"]+") "([^"]+)";', line)
        assert match and match[1].strip('"') not in entries
        entries[match[1].strip('"')] = match[2]
    default = entries.pop("default")
    assert default == "no-store"
    assert all(e.startswith("~^") and e.endswith("$") for e in entries)

    def policy(uri):
        return next((value for expr, value in entries.items() if re.search(expr[1:], uri)), default)

    names = ("ALCHEMY_DEVELOPER_API.en.md","ALCHEMY_DEVELOPER_API.md",SPEC.name,"alchemy-developer-kit.zip")
    assert len(entries) == len(names)
    pattern, location = next((pattern, block) for pattern, block in
        re.findall(r"location ~ (\S+) \{([^}]+)\}", nginx) if "$alchemy_developer_cache" in block)
    assert "add_header Cache-Control $alchemy_developer_cache;" in location
    for directive in ("open_file_cache off;", "etag off;", "if_modified_since off;"):
        assert directive in location
    for name in names:
        route = "/static/downloads/" + name
        assert re.fullmatch(pattern, route)
        digest = sha256((DOWNLOADS / name).read_bytes()).hexdigest()[:16]
        assert policy(route + "?v=" + digest) == "public, max-age=2592000, immutable"
        wrong = sha256((DOWNLOADS / names[(names.index(name)+1) % len(names)]).read_bytes()).hexdigest()[:16]
        for args in ("", "?v=stale", "?v=1f3f0b283a1157ec", "?v="+wrong, "?v="+digest+"&v="+wrong):
            assert policy(route + args) == "no-store"
    assert not re.fullmatch(pattern, "/static/downloads/alchemy-api-mcp-v1.zip")


def test_original_headers_and_ownership_are_discoverable_in_every_delivery_flow():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    from app.developer_contract import ROOTS
    for product in ("v1", "v2", "v3", "lab"):
        root = ROOTS[product]
        flow = spec["x-alchemy-recovery"][product]
        assert flow["ownership"]["endpoint"] == "GET " + root + "/order-ownership"
        assert flow["ownership"]["account"] == "GET /api/access/capabilities"
        assert flow["ownership"]["on_conflict"] == "stop_without_resubmission"
        assert "customer" in flow["ownership"]["prerequisites"]
        assert "X-Alchemy-Order-Key" in flow["ownership"]["evidence"]
        assert spec["paths"][root + "/order-ownership"]["get"]["x-alchemy-billing"] == "none"
        op = spec["paths"][root + "/outputs/{output_id}/download"]["get"]
        verify, = [p for p in op["parameters"] if p["name"] == "X-Alchemy-Verify-Original"]
        assert verify["in"] == "header" and not verify["required"] and verify["schema"]["enum"] == ["1"]
        headers = op["responses"]["2XX"]["headers"]
        assert headers["X-Alchemy-Original-Bytes"]["schema"]["minimum"] == 1
        assert headers["X-Alchemy-Original-SHA256"]["schema"]["pattern"] == "^[0-9a-f]{64}$"
    for name in ("ALCHEMY_DEVELOPER_API.md", "ALCHEMY_DEVELOPER_API.en.md"):
        guide = (DOWNLOADS / name).read_text(encoding="utf-8")
        for key in (*headers, "X-Alchemy-Verify-Original", "X-Alchemy-Order-Key", "X-Alchemy-Image-Key"):
            assert key in guide


def test_capabilities_are_projected_by_product(native):
    secret = native.store.create(101,"one",["v2"])["secret"]
    caps = native.client.get("/api/access/capabilities",headers=headers(secret)).json()
    assert set(caps["api"]) == set(caps["mcp"]) == {"v2"}
    assert "alchemy_v2_create_creative_run" in caps["mcp"]["v2"]
    assert "alchemy_get_workbench_run" in caps["shared_mcp"]
    assert "alchemy_get_balance" in caps["shared_mcp"]
    assert "GET /api/access/balance" in caps["operations"]
    balance = json.loads(SPEC.read_text(encoding="utf-8"))["paths"]["/api/access/balance"]["get"]
    assert balance["x-alchemy-billing"] == "none" and balance["x-alchemy-idempotency"] == "none"
    schema = balance["responses"]["2XX"]["content"]["application/json"]["schema"]
    assert schema["required"] == ["balance"] and schema["additionalProperties"] is False
    assert schema["properties"]["balance"]["type"] == "number"
    assert re.fullmatch("/static/downloads/" + re.escape(SPEC.name) + r"\?v=[a-f0-9]{16}", caps["openapi"])
    assert "GET /api/v2/creative/submissions/{submission_id}" in caps["operations"]
    assert all(url.split(" ")[1].startswith(("/api/v2/","/api/access/")) for url in caps["operations"])


def test_lab_multi_confirmation_must_identify_the_paused_child(native, monkeypatch):
    from types import SimpleNamespace

    path = "/api/lab/rare-style-explorer/sessions/lab_a/resume"
    session = SimpleNamespace(veyra_user_id=101, variants=[
        SimpleNamespace(status="succeeded"),
        SimpleNamespace(status="running", provider_metadata={"job_id": "job_b"}),
    ], primary_transport=True, status="running")
    monkeypatch.setattr(native.main, "get_exploration_session", lambda *a, **k: session)
    monkeypatch.setattr(native.main.repository, "get_job", lambda *_: pytest.fail("unbound settlement"))
    auth = headers(native.store.create(101, "owner", ["lab"])["secret"])
    other = headers(native.store.create(202, "other", ["lab"])["secret"])
    assert native.client.post(path, headers=other).status_code == 404
    for query in ("", "?job_id=job_a&job_id=job_b"):
        response = native.client.post(path + query, headers={**auth, "Accept-Language": "en"})
        assert response.status_code == 409
        d = response.json()["diagnostic"]
        assert d["code"] == "lab_settlement_target_required" and "job_id" in d["message"]
        assert d["stage"] == "settlement" and d["action"] == "check_settlement"
    assert native.client.post(path + "?job_id=job_a", headers=auth).status_code == 409


def test_v1_passive_read_never_reconciles(native, monkeypatch):
    from types import SimpleNamespace
    from app.services import primary_image_transport as transport
    job = SimpleNamespace(id="job_a", job_type="image", session_id="s1", raw_response_summary={transport.KEY:{}})
    calls = []
    async def allow(*args, **kwargs):
        assert kwargs["job"] is job
    async def resume(*args):
        calls.append("resume")
        return job
    monkeypatch.setattr(native.main, "_require_v1_session_access", allow)
    monkeypatch.setattr(native.main.repository, "get_job", lambda _: job)
    monkeypatch.setattr(transport, "overdue_bridge_task_ids", lambda _: ["task"])
    monkeypatch.setattr(transport, "resume_primary_job", resume)
    monkeypatch.setattr(transport, "public_image_job", lambda _: {"id":"job_a","status":"queued"})
    path = "/v1/image/jobs/job_a"
    auth = headers(native.store.create(101, "test")["secret"])
    assert native.client.get(path+"?read_only=true",headers=auth).status_code == 200
    assert calls == []
    assert native.client.get(path,headers=auth).status_code == 200
    assert calls == ["resume"]


def test_english_diagnostics_keep_legacy_shape_and_safe_details(native, monkeypatch):
    import httpx
    monkeypatch.setenv("ALCHEMY_ACCESS_BRIDGE_SECRET","isolated")
    async def invalid(*args, **kwargs):
        return httpx.Response(422, json={"detail":[{"type":"too_long","loc":["body","assets",0],
            "input":"private-value","ctx":{"max_length":4},"msg":"private-message"}]})
    monkeypatch.setattr(httpx.AsyncClient, "request", invalid)
    auth = headers(native.store.create(101, "test")["secret"])
    url = "/api/v2/creative/runs/async"
    zh = native.client.post(url, headers=auth, json={})
    en = native.client.post(url, headers={**auth,"Accept-Language":"en-US,en;q=0.9"},json={})
    assert zh.status_code == en.status_code == 422
    assert en.json()["detail"] == zh.json()["detail"]
    d = en.json()["diagnostic"]
    assert d["code"] == "request_validation_error" and d["action"] == "fix_request"
    assert not re.search(r"[\u4e00-\u9fff]", json.dumps(d,ensure_ascii=False))
    assert d["fields"][0]["path"] == "body.assets[0]" and "4" in d["fields"][0]["reason"]
    assert "private-" not in en.text
    assert "accept-language" in en.headers.get("vary","").lower()


def test_documented_recovery_is_passive_and_references_resolve():
    from app.developer_api import _CODES
    from app.developer_contract import OPERATIONS
    from app.developer_messages import wants_english

    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    assert set(_CODES) <= spec["x-alchemy-errors"].keys()
    assert wants_english("zh-CN;q=0.2,en-US;q=0.9") and not wants_english("en;q=0,zh")
    for key in re.findall(r'"\$ref": "#/components/schemas/([^"]+)"', json.dumps(spec)):
        assert key in spec["components"]["schemas"]
    for product, flow in spec["x-alchemy-recovery"].items():
        for lookup in flow["lookup"]:
            method, url = lookup.split(" ")
            route, _, query = url.partition("?")
            assert method == "GET" and OPERATIONS[method, route] == product
            op = spec["paths"][route]["get"]
            if op["x-alchemy-billing"] == "existing":
                assert query == "read_only=true"
                assert any(p["name"] == "read_only" for p in op["parameters"])
            else:
                assert op["x-alchemy-billing"] == "none"
    for route, ops in spec["paths"].items():
        for method, op in ops.items():
            params = op.get("parameters", [])
            assert {p["name"] for p in params if p["in"] == "path"} == set(re.findall(r"{(\w+)}", route))
            assert not any(p["name"].lower() == "authorization" for p in params)
            if method == "POST" and route.endswith("/resume"):
                assert op["x-alchemy-billing"] == ("existing" if route.startswith("/api/v2") else "settlement")
            if method == "POST" and route.endswith("/generate"):
                assert op["x-alchemy-billing"] == "generation"


def test_session_opt_in_is_scoped_and_never_grants_access(native):
    path = "/v1/session-submissions/4dda0a67-7ae1-4520-a1d5-cbd92c0817be"
    auth = {"Authorization": "Bearer session-a", "Accept-Language": "en"}
    ordinary = native.client.get(path, headers=auth)
    assert ordinary.status_code == 404 and "diagnostic" not in ordinary.json()
    trace = {"X-Alchemy-Diagnostics": "1"}
    response = native.client.get(path, headers={**auth, **trace})
    assert response.status_code == 404
    diagnostic = response.json()["diagnostic"]
    assert diagnostic["request_id"] == response.headers["x-request-id"]
    assert diagnostic["code"] == "session_not_found"
    assert native.client.get(path, headers=trace).status_code == 401
    assert native.client.get("/api/access/keys", headers=trace).status_code == 401
