"""Exercise the developer panel without a provider, a real server or a real credential."""
from urllib.parse import urlsplit
import json
import re

import pytest
from playwright.sync_api import expect

from test_api_access_keys import native
from test_api_access_ui import browser, open_ui, EVIDENCE
from test_submission_lookup import scope, JOB_KEY

KEY = "46d02295-10b2-4964-9239-423ea3957c36"
V3 = "/api/v3/creative-agent"
LAB = "/api/lab/rare-style-explorer"
REQUEST = "1c48f7166380485181626dddeeae61f2"


@pytest.mark.parametrize("width,lang", [(360, "zh-CN"), (390, "en"), (1280, "en"), (1280, "zh-CN")])
def test_task_recovery_is_passive_bound_and_sanitized(native, browser, width, lang):
    reads, responses = [], {}

    def simulate(route, _page):
        req = route.request
        url = urlsplit(req.url)
        if not url.path.startswith(("/v1/", "/api/")):
            return False
        path = url.path + ("?" + url.query if url.query else "")
        reads.append((req.method, path, req.all_headers()))
        response = responses.get(path)
        if response is None:
            route.abort()
        else:
            status, data = response if isinstance(response, tuple) else (200, response)
            route.fulfill(status=status, json=data, headers={"X-Request-ID": REQUEST})
        return True

    page, calls, errors = open_ui(native, browser, width=width, path="/open-platform#developer", failure=simulate)
    page.set_default_timeout(4000)
    try:
        page.locator("[data-alchemy-language]").select_option(lang)
        page.locator("#taskLookup summary").click()
        assert not reads and "ALCHEMY_OPENAPI.json?v=" in page.locator("#publicSpec").get_attribute("href")
        result = page.locator("#lookupResult")
        EVIDENCE.mkdir(exist_ok=True, parents=True)

        def lookup(product, kind, value, expected, mock, parent=None):
            responses.clear()
            responses.update(mock)
            reads.clear()
            page.select_option("#lookupProduct", product)
            page.select_option("#lookupKind", kind)
            if parent:
                page.fill("#lookupParent", parent)
            page.fill("#lookupValue", value)
            page.locator("#lookupButton").click()
            expect(result).to_contain_text(expected)
            expect(page.locator("#lookupButton")).to_be_enabled()
            assert [path for _, path, _ in reads] == list(mock)
            for method, path, headers in reads:
                assert method == "GET" and headers.get("x-alchemy-diagnostics") == "1"
                assert headers.get("authorization") == "Bearer session-a"
                assert headers["accept-language"] == lang
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
            assert not any(x in result.inner_text() for x in (KEY, "secret", "attacker", "otherJob"))
            if lang == "en":
                assert not re.search(r"[\u4e00-\u9fff]", page.locator("main").inner_text())

        lookup("v1", "sessionKey", KEY, "ses1", {"/v1/session-submissions/" + KEY: {"session_id": "ses1"}})
        lookup("v1", "submission", "legacy_2", "job1", {
            "/v1/sessions/ses1/image-submissions/legacy_2": {"session_id": "ses1", "job_id": "job1"},
            "/v1/image/jobs/job1?read_only=true": {"id": "job1", "status": "ready", "prompt": "secret"},
        }, "ses1")
        import base64
        old_key = " Order: 订单 /" + "A"*300 + "  "
        lookup("v1", "submission", old_key, "job1", {
            "/v1/sessions/ses1/image-submissions": {"session_id":"ses1", "job_id":"job1"},
            "/v1/image/jobs/job1?read_only=true": {"id":"job1", "session_id":"ses1", "status":"ready"},
        }, "ses1")
        assert reads[0][2]["x-alchemy-image-key"] == base64.urlsafe_b64encode(old_key.encode()).decode().rstrip("=")
        assert "x-alchemy-image-key" not in reads[1][2] and old_key not in result.inner_text()
        lookup("v1", "submission", "  alk_live_secret", "invalid_identifier", {}, "ses1")
        lookup("v1", "submission", "中"*1024 + "a", "legacy_key_too_long", {}, "ses1")
        assert "3072" in result.inner_text()
        assert "中" * 10 not in result.inner_text()
        prevented = page.locator("#lookupValue").evaluate("""input => {
            const transfer = new DataTransfer();
            transfer.setData("text/plain", "order\\nsecret");
            return !input.dispatchEvent(new ClipboardEvent("paste", {clipboardData:transfer,cancelable:true}));
        }""")
        assert prevented and not page.input_value("#lookupValue") and not reads
        expect(result).to_contain_text("multiline_key")
        assert "secret" not in result.inner_text()
        lookup("v2", "submission", KEY, "run1", {
            "/api/v2/creative/submissions/" + KEY: {"run_id": "run1"},
            "/api/v2/creative/runs/run1?view=compact": {"run_id": "run1", "status": "completed"},
        })
        lookup("v2", "submission", KEY, "job2", {
            "/api/v2/creative/submissions/" + KEY: {"job_id": "job2"},
            "/api/v2/image/jobs/job2": {"job_id": "job2", "status": "queued"},
        })
        lookup("v3", "projectKey", KEY, "projA", {
            V3 + "/project-submissions/" + KEY: {"project_id": "projA", "latest_job_id": "otherJob"},
        })
        lookup("v3", "operation", "op", "source_image_required", {
            V3 + "/projects/projA/planning-operations/op": {
                "operation_id": "op", "state": "planning_failed", "terminal": True,
                "diagnostic": {"code": "source_image_required", "stage": "planning",
                               "action": "fix_request", "message": "secret"},
            },
        }, "projA")
        expect(result).to_contain_text("Do not resubmit automatically" if lang == "en" else "不要自动重提")
        lookup("v3", "submission", KEY, "job3", {
            V3 + "/projects/projA/job-submissions/" + KEY: {"project_id": "projA", "operation_id": "op"},
            V3 + "/projects/projA/planning-operations/op": {"state": "completed", "operation_id": "op", "job_id": "job3"},
            V3 + "/jobs/job3?read_only=true": {"job_id": "job3", "metadata": {"project_id": "projA"}, "status": "planned"},
        }, "projA")
        page.locator("#taskLookup").screenshot(path=str(EVIDENCE / f"lookup-{lang}-{width}.png"))
        lookup("lab", "submission", KEY, "task_partial", {
            LAB + "/submissions/" + KEY: {"session": {"id": "lab1", "status": "partial_success"},
                "board": {"session_id": "lab1"}, "diagnostic": {"code": "task_partial", "message": "secret"}},
        })
        lookup("lab", "session", "lab1", "identity_mismatch", {
            LAB + "/sessions/lab1": {"session": {"id": "lab1", "status": "completed"}, "board": {"session_id": "otherJob"}},
        })
        for child, expected in [("ses_lab_old", "lab_old"), ("lab_other", "identity_mismatch"),
                                ("ses_ses_lab_old", "identity_mismatch")]:
            lookup("lab", "session", "ses_lab_old", expected, {
                LAB + "/sessions/lab_old": {"session": {"id": "lab_old", "status": "completed",
                    "variants": [{"session_id": child}]}, "board": {"session_id": "ses_lab_old"}},
            })
        lookup("v3", "operation", "op", "identity_mismatch", {
            V3 + "/projects/projA/planning-operations/op": {"operation_id": "op", "job_id": "job3", "state": "completed"},
            V3 + "/jobs/job3?read_only=true": {"job_id": "job3", "status": "generated", "metadata": {"project_id": "otherJob"}},
        }, "projA")
        lookup("v2", "submission", KEY, "identity_mismatch", {
            "/api/v2/creative/submissions/" + KEY: {"run_id": "run1", "job_id": "otherJob"},
        })
        lookup("v1", "job", "job1", "billing_finalization_paused", {
            "/v1/image/jobs/job1?read_only=true": {"id": "job1", "status": "generating",
                "diagnostic": {"code": "billing_finalization_paused", "action": "check_settlement"}},
        })
        # The gateway passes large successful responses through without annotations.
        lookup("v3", "job", "job3", "billing_finalization_paused", {
            V3 + "/jobs/job3?read_only=true": {"job_id": "job3", "status": "generated",
                "metadata": {"image_billing": {"status": "pending", "resume_required": True}}},
        })
        lookup("v3", "job", "job3", "finalizing", {
            V3 + "/jobs/job3?read_only=true": {"job_id": "job3", "status": "generated",
                "metadata": {"image_billing": {"status": "pending"}}},
        })
        lookup("v2", "run", "run1", "billing_finalization_paused", {
            "/api/v2/creative/runs/run1?view=compact": {"run_id": "run1", "status": "failed",
                "generation_jobs": [{"job_id": "job2", "status": "failed",
                    "error": {"detail": {"state": "billing_finalization_paused"}}}]},
        })
        lookup("v3", "operation", "op", "planning", {
            V3 + "/projects/projA/planning-operations/op": {"operation_id": "op", "state": "planning", "pending": True},
        }, "projA")
        lookup("v3", "job", "job3", "authentication_required", {
            V3 + "/jobs/job3?read_only=true": (401, {"detail": "secret"}),
        })
        lookup("v2", "run", "run1", "rate_limited", {
            "/api/v2/creative/runs/run1?view=compact": (429, {"diagnostic": {"code": "rate_limited",
                "message": "attacker", "retry_after_seconds": 13, "hint": "secret", "request_id": REQUEST}}),
        })
        page.locator("#copyLookup").click()
        report = json.loads(page.evaluate("window.__clipboardValue"))
        assert report["retry_after_seconds"] == 13 and report["request_id"] == REQUEST
        assert report["code"] == "rate_limited" and report["http_status"] == 429
        assert all(x not in json.dumps(report) for x in ("attacker", "secret", "run1", KEY))
        lookup("v2", "run", "run1", "network_error", {"/api/v2/creative/runs/run1?view=compact": None})
        lookup("v2", "submission", KEY, "submission_not_found", {
            "/api/v2/creative/submissions/" + KEY: (404, {"diagnostic": {"code": "submission_not_found"}}),
        })
        for value in ("alk_live_secret", "sk-secret", "../admin", "https://attacker", "Bearer key"):
            lookup("v3", "job", value, "invalid_identifier", {})
        lookup("v2", "submission", "invalid", "invalid_identifier", {})
        page.locator("#switchLookup").click()
        expect(page.locator("#lookupKind")).to_have_value("diagnostic")
        page.fill("#lookupError", json.dumps({"diagnostic": {"code": "request_validation_error", "http_status": 422,
            "fields": [
                {"path": "body.assets[0]", "reason": "secret", "type": "missing"},
                {"path": "body.count", "type": "greater_than_equal", "limit": 1, "reason": "secret 999"},
                {"path": "query.limit", "type": "less_than_equal", "reason": "Maximum 1000"},
                {"path": "body.prompt", "type": "string_too_long", "reason": "最多字符数 80"},
                {"path": "body.prompt", "type": "less_than", "reason": "secret 666", "limit": "secret"},
                {"path": "body.secret", "type": "malicious", "reason": "attacker 555"},
                {"path": "body.metadata.requested_image_count", "type": "v3_option_location", "reason": "secret"},
                {"path": "body.assets", "type": "v2_reference_unavailable", "reason": "secret"},
            ],
            "message": "attacker", "request_id": "alk_live_secret"}, "body": "secret"}))
        page.locator("#lookupButton").click()
        expect(result).to_contain_text("body.assets[0]")
        assert page.input_value("#lookupError") == ""
        page.locator("#copyLookup").click()
        report = page.evaluate("window.__clipboardValue")
        assert "request_validation_error" in report
        fields = json.loads(report)["fields"]
        assert [f.get("limit") for f in fields] == [None, 1, 1000, 80, None, None, None, None]
        assert fields[6]["path"] == "body.metadata.requested_image_count"
        assert "metadata.requested_image_count" in fields[6]["reason"]
        assert fields[7]["type"] == "v2_reference_unavailable"
        assert [f["path"] for f in fields[1:3]] == ["body.count", "query.limit"]
        for field in fields:
            assert field["reason"] in result.inner_text()
        assert ("at least 1" if lang == "en" else "至少为 1") in fields[1]["reason"]
        assert "999" not in report and "666" not in report
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        assert all(x not in report + result.inner_text() for x in ("attacker", "secret", KEY))
        page.fill("#lookupError", json.dumps({"detail": [
            {"type": "greater_than_equal", "loc": ["query", "offset"], "ctx": {"ge": 0}, "input": "secret"},
            {"type": "int_parsing", "loc": ["body", "assets", 0, "count"], "msg": "secret"},
        ]}))
        page.locator("#lookupButton").click()
        expect(result).to_contain_text("query.offset")
        page.locator("#copyLookup").click()
        pasted = page.evaluate("window.__clipboardValue")
        details = json.loads(pasted)["fields"]
        assert details[0]["limit"] == 0 and details[1]["path"] == "body.assets[0].count"
        assert ("Invalid integer" if lang == "en" else "无法解析为整数") in details[1]["reason"]
        assert "secret" not in pasted + result.inner_text()
        assert not reads and all(method == "GET" for method, _ in calls)
        assert not errors
    finally:
        page.close()


@pytest.mark.parametrize("width,lang", [(390, "zh-CN"), (1280, "en")])
def test_pasted_error_uses_its_own_product_without_network(native, browser, width, lang):
    page, calls, errors = open_ui(native, browser, width=width, path="/open-platform#developer")
    try:
        page.select_option("[data-alchemy-language]", lang)
        page.locator("#taskLookup summary").click()
        page.select_option("#lookupProduct", "v2")
        page.select_option("#lookupKind", "diagnostic")
        for raw, expected in [
            ({"product": "v2", "diagnostic": {"product": "V1"}}, "v1"),
            ({"product": "v3"}, "v3"),
            ({"product": "lab", "diagnostic": {}}, "lab"),
            ({"diagnostic": {"product": "access"}}, "access"),
            ({"diagnostic": {"product": "__proto__"}}, "lab"),
            ({"product": ["v1"]}, "lab"),
            ({"diagnostic": {"product": "alk_live_secret"}}, "lab"),
            ({"diagnostic": {"product": "v2"}}, "v2"),
        ]:
            raw.get("diagnostic", raw).update(code="account_verification_unavailable", http_status=502)
            page.fill("#lookupError", json.dumps(raw))
            page.locator("#lookupButton").click()
            expect(page.locator("#copyLookup")).to_be_visible()
            page.locator("#copyLookup").click()
            summary = json.loads(page.evaluate("window.__clipboardValue"))
            assert summary["product"] == expected and summary["http_status"] == 502
            result = page.locator("#lookupResult").inner_text()
            assert expected.upper() + " · HTTP 502" in result
            assert not any(x in result + json.dumps(summary) for x in ("__proto__", "alk_live_secret"))
            assert page.input_value("#lookupError") == "" and page.input_value("#lookupKind") == "diagnostic"
            assert page.input_value("#lookupProduct") == ("lab" if expected == "access" else expected)
        page.fill("#lookupError", "rate_limited")
        page.locator("#lookupButton").click()
        expect(page.locator("#lookupResult")).to_contain_text("V2 ·")
        page.locator("#switchLookup").click()
        assert page.input_value("#lookupKind") == "run"
        assert not errors and not [u for m, u in calls if m != "GET" or u.startswith(("/api/", "/v1/"))]
    finally:
        page.close()


@pytest.mark.parametrize("product", ["v1", "v3"])
def test_browser_follows_the_original_persisted_binding_only(scope, browser, product):
    # The fixture replaces the schedule boundary with a list. The public UI
    # must only read, with browser sessions instead of the originating key.
    v3 = product == "v3"
    first = V3 + "/projects" if v3 else "/v1/sessions"
    parent = scope.client.post(first, headers={**scope.owner, "Idempotency-Key": KEY},
                               json={"user_goal": "offline"} if v3 else {"project_id": "offline"})
    assert parent.status_code == 200
    root = parent.json()["project"]["project_id"] if v3 else parent.json()["id"]
    if v3:
        receipt = scope.client.post(first + "/" + root + "/jobs", headers={**scope.owner, "Idempotency-Key": JOB_KEY},
                                    json={"user_input": "offline", "auto_generate": {"count": 1}})
    else:
        receipt = scope.client.post("/v1/image/jobs", headers=scope.owner,
                                    json={"session_id": root, "idempotency_key": JOB_KEY, "prompt": "offline"})
    assert receipt.status_code == 200
    target = receipt.json()["metadata"]["current_operation"]["operation_id"] if v3 else receipt.json()["id"]
    assert scope.scheduled == [target]
    scope.reopen()
    for session in ("session-a", "session-b"):
        page, calls, errors = open_ui(scope, browser, width=390, token=session, path="/open-platform#developer")
        try:
            page.locator("#taskLookup summary").click()
            page.select_option("#lookupProduct", product)
            page.select_option("#lookupKind", "submission")
            page.fill("#lookupParent", root)
            page.fill("#lookupValue", JOB_KEY)
            page.locator("#lookupButton").click()
            result = page.locator("#lookupResult")
            expect(result).to_contain_text(target if session == "session-a" else "HTTP 404", timeout=6000)
            if session == "session-b":
                assert target not in result.inner_text()
            assert all(method == "GET" for method, _ in calls)
            assert not errors and scope.scheduled == [target]
        finally:
            page.close()


def test_lost_response_timeout_and_account_switch_never_retry(native, browser):
    page, calls, errors = open_ui(native, browser, path="/open-platform#developer")
    page.set_default_timeout(3500)
    try:
        page.locator("#taskLookup summary").click()
        page.evaluate("""() => {
          const fetch = window.fetch.bind(window);
          window.attempts = [];
          window.fetch = (url, options) => {
            if (!String(url).startsWith('/api/v2/creative/runs/')) return fetch(url, options);
            window.attempts.push(options.method);
            return new Promise((resolve, reject) => {
              window.delayed = resolve;
              if (window.simulate === "timeout") {
                options.signal.onabort = () => reject(new DOMException("Lost", "AbortError"));
                return;
              }
              if (window.simulate === "truncate") resolve({ok:true, status:200,
                  headers:new Headers({"X-Request-ID":"1c48f7166380485181626dddeeae61f2"}),
                  text: async () => {throw new Error("secret");}});
            });
          };
          const later = window.setTimeout.bind(window);
          window.setTimeout = (fn, delay, ...args) => later(fn, delay === 20000 ? 150 : delay, ...args);
        }""")
        page.fill("#lookupValue", "run1")
        page.evaluate("""() => {
          document.getElementById('lookupButton').click();
          document.getElementById('lookupButton').click();
          localStorage.setItem('alchemy_veyra_access_token', 'session-b');
          window.dispatchEvent(new StorageEvent("storage", {key:'alchemy_veyra_access_token'}));
          window.delayed(new Response(JSON.stringify({run_id:'run1',status:'completed'})));
        }""")
        expect(page.locator("#lookupOutput")).to_be_hidden()
        assert page.input_value("#lookupValue") == ""
        assert page.evaluate("window.attempts") == ["GET"]
        page.fill("#lookupValue", "run2")
        for mode, code in (("timeout", "timeout"), ("truncate", "body_interrupted")):
            page.evaluate("mode => window.simulate = mode", mode)
            page.locator("#lookupButton").click()
            expect(page.locator("#lookupResult")).to_contain_text(code)
        result = page.locator("#lookupResult").inner_text()
        assert REQUEST in result and "run1" not in result and "secret" not in result
        assert page.evaluate("window.attempts") == ["GET"] * 3
        assert all(method == "GET" for method, _ in calls) and not errors
    finally:
        page.close()
