import base64
from email.message import Message
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import patch

from original_fixture import PNG

BUNDLE = Path(__file__).resolve().parents[1] / "src_skeleton/app/static/downloads/alchemy-api-mcp-v1.zip"
sys.path.insert(0, str(BUNDLE))
try:
    from alchemy_api_mcp import server as standalone_api_mcp
    from alchemy_api_mcp.versioned_tools import VersionedToolError, VersionedTools, WORKBENCH_IMAGE_TOOL
    from alchemy_api_mcp.workbench_panel import CATALOG_TOOL_NAME, WORKBENCH_URI, read_panel_catalog
finally:
    sys.path.remove(str(BUNDLE))


WEBP = b"RIFF\x14\x00\x00\x00WEBPfixture-preview"


class MediaResponse(BytesIO):
    def __init__(self, payload, content_type):
        super().__init__(payload)
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        if content_type == "image/png":
            self.headers["X-Alchemy-Original-Bytes"] = str(len(payload))
            self.headers["X-Alchemy-Original-SHA256"] = sha256(payload).hexdigest()


class Opener:
    def __init__(self):
        self.requests = []

    def open(self, request, *, timeout):
        self.requests.append(request)
        assert timeout == 30
        if "/preview" in request.full_url:
            return MediaResponse(WEBP, "image/webp")
        return MediaResponse(PNG, "image/png")


class WorkbenchMediaTests(unittest.TestCase):
    def setUp(self):
        self.opener = Opener()
        self.tools = VersionedTools("https://alchemy.example", "test-key", opener=self.opener)

    def test_search_scopes_use_only_the_catalog_and_keep_legacy_default(self):
        path = "/api/v2/prompt-cases/search"
        page = {"cases": [{"case_id": "case_structured_529"}]}
        with patch.object(self.tools, "_request", return_value=page) as send:
            self.tools.call("alchemy_v2_search_cases", {"query_text": "travel"})
            send.assert_called_once_with("POST", path, {"query_text": "travel", "limit": 24})
            for scope in ("structured", "all", "evolink"):
                body = dict(query_text="cloud", library=scope, facet="realistic-photography", cursor="next")
                send.reset_mock()
                self.assertEqual(self.tools.call("alchemy_v2_search_cases", body), page)
                send.assert_called_once_with("POST", path, {**body, "limit": 24})
                send.reset_mock()
                self.assertEqual(read_panel_catalog(self.tools, {"path": path, "body": body}), page)
                send.assert_called_once_with("POST", path, {**body, "limit": 24})
            send.reset_mock()
            for invalid in ({"library": "other"}, {"library": []}, {"facet": 23}):
                with self.assertRaises(VersionedToolError):
                    read_panel_catalog(self.tools, {"path": path, "body": {"query_text": "cloud", **invalid}})
            send.assert_not_called()

    def test_case_discovery_and_panel_share_filters_and_never_upload_an_asset(self):
        path = "/api/v2/prompt-cases/search"
        with patch.object(self.tools, "_request", return_value={"related_cases": []}) as send:
            for fields in ({"query_text": "matcha latte"}, {"similar_case_id": "case_structured_144"},
                           {"image_base64": "YWJjZA=="}):
                request = {"query_text": "", "library": "all", "related_limit": 5,
                           "visual_filters": ["softlight", "cream"], **fields}
                self.tools.call("alchemy_v2_search_cases", request)
                send.assert_called_once_with("POST", path, dict(request, limit=24))
                send.reset_mock()
                read_panel_catalog(self.tools, {"path": path, "body": request})
                send.assert_called_once_with("POST", path, dict(request, limit=24))
                send.reset_mock()
            for bad in ({"similar_case_id": "case_missing", "image_base64": "YWJjZA=="},
                        {"image_base64": "https://example.test/x"}, {"visual_filters": ["unknown"]},
                        {"image_base64": "A" * 700000}, {"related_limit": 25}):
                with self.assertRaises(VersionedToolError):
                    read_panel_catalog(self.tools, {"path": path, "body": dict(query_text="", **bad)})
                with self.assertRaises(VersionedToolError):
                    self.tools.call("alchemy_v2_search_cases", bad)
            send.assert_not_called()

    def test_installer_returns_the_shared_workbench_as_a_panel(self):
        tools = standalone_api_mcp.dispatch({"id": 1, "method": "tools/list"})["result"]["tools"]
        by_name = {tool["name"]: tool for tool in tools}
        self.assertEqual(by_name["alchemy_open_workbench"]["_meta"]["ui"]["resourceUri"], WORKBENCH_URI)
        self.assertEqual(by_name["alchemy_open_workbench"]["_meta"]["openai/ui"], {
            "entrypoints": [{"type": "thread"}], "preferredModelDisplayMode": "fullscreen",
        })
        self.assertEqual(by_name[CATALOG_TOOL_NAME]["_meta"]["ui"]["visibility"], ["app"])
        resource = standalone_api_mcp.dispatch({
            "id": 2, "method": "resources/read", "params": {"uri": WORKBENCH_URI},
        })["result"]["contents"][0]
        self.assertEqual(resource["mimeType"], "text/html;profile=mcp-app")
        self.assertEqual(resource["_meta"]["openai/ui"]["preferredDisplayMode"], "fullscreen")
        self.assertIn('<body class="mcp-workbench">', resource["text"])
        self.assertIn('id="import"', resource["text"])
        self.assertIn("globalThis.fitAlchemyLabQuantities = function", resource["text"])
        self.assertNotIn('src="/static/lab-quantity.js', resource["text"])
        self.assertIn("globalThis.mountV2StructuredLibrary", resource["text"])
        self.assertIn("data-v2-structured-library", resource["text"])
        self.assertIn('[data-illustration-state="loading"]', resource["text"])
        self.assertNotIn("__V2_STRUCTURED_", resource["text"])
        self.assertIn('data-workbench-theme-choice="light"', resource["text"])
        self.assertIn('data-workbench-theme-choice="dark"', resource["text"])
        self.assertIn("--orbit-center-x: 56%;", resource["text"])
        self.assertIn("radial-gradient(ellipse var(--orbit-x) var(--orbit-y)", resource["text"])
        self.assertIn("radial-gradient(circle 3.5px", resource["text"])
        self.assertIn('target: "active", send: false', resource["text"])

    def test_workbench_panel_route_allowlist_cannot_submit_or_read_account_data(self):
        with patch.object(self.tools, "_request", return_value={"surfaces": ["v1", "v2", "lab"], "user_id": "private"}) as fetch:
            self.assertEqual(read_panel_catalog(self.tools, {"path": "/api/access/capabilities"}), {"surfaces": ["v1", "v2", "lab"]})
            fetch.reset_mock()
            for path in (
                "/api/v2/creative/runs/async", "/api/lab/rare-style-explorer/sessions",
                "/api/access/keys", "/api/v2/case-thumbnails/grid/images/a/..",
                "/api/v2/case-thumbnails/preview/images/a/..", "/api/v2/structured-templates/references/extra",
                "/api/v2/structured-templates/media/0123456789abcdef/532/other",
                "/api/v2/structured-templates/media/0123456789abcdef/532/grid?extra=1",
                "/api/v3/creative-agent/projects", "/api/v3/creative-agent/workbench-projects?limit=99",
                "/static/lab-style-samples/M004-0123456789ab.png", "/static/lab-style-samples/../app.js",
            ):
                with self.subTest(path=path), self.assertRaises(VersionedToolError):
                    read_panel_catalog(self.tools, {"path": path})
            fetch.assert_not_called()

    def test_workbench_panel_reads_structured_templates_without_opening_write_routes(self):
        for suffix, total in (("", 66), ("/references", 453)):
            path = "/api/v2/structured-templates" + suffix
            with patch.object(self.tools, "_request", return_value={"total": total}) as fetch:
                self.assertEqual(read_panel_catalog(self.tools, {"path": path}), {"total": total})
                fetch.assert_called_once_with("GET", path)
                fetch.reset_mock()
                with self.assertRaises(VersionedToolError):
                    read_panel_catalog(self.tools, {"path": path, "body": {"template_case_id": "case_structured_532"}})
                fetch.assert_not_called()

    def test_v2_case_preview_is_bounded_and_authenticated(self):
        for path in (
            "/api/v2/case-thumbnails/preview/images/poster/001.jpg",
            "/api/v2/structured-templates/media/0123456789abcdef/532/grid",
            "/api/v2/structured-templates/media/0123456789abcdef/532/preview",
            "/api/v2/structured-templates/media/0123456789abcdef/532/sample-grid",
        ):
            with self.subTest(path=path), patch.object(self.opener, "open", return_value=MediaResponse(WEBP, "image/webp")) as request:
                result = read_panel_catalog(self.tools, {"path": path})
                self.assertEqual(base64.b64decode(result["image_base64"]), WEBP)
                fetched = request.call_args.args[0]
                self.assertEqual(fetched.full_url, "https://alchemy.example" + path)
                self.assertEqual(fetched.get_header("Authorization"), "Bearer test-key")

    def test_structured_full_sample_has_its_own_limit(self):
        path = "/api/v2/structured-templates/media/0123456789abcdef/340/"
        bigger_than_thumbnail = b"x" * (2 * 1024 * 1024 + 1)
        with patch.object(self.opener, "open", side_effect=lambda *a, **kw: MediaResponse(bigger_than_thumbnail, "image/jpeg")):
            result = read_panel_catalog(self.tools, {"path": path + "original"})
            self.assertEqual(base64.b64decode(result["image_base64"]), bigger_than_thumbnail)
            with self.assertRaises(VersionedToolError):
                read_panel_catalog(self.tools, {"path": path + "sample-grid"})

    def test_installer_lab_history_forwards_offset_and_keeps_the_default_first_page(self):
        name = "alchemy_lab_list_history"
        tools = standalone_api_mcp.dispatch({"id": 1, "method": "tools/list"})["result"]["tools"]
        schema = next(tool["inputSchema"] for tool in tools if tool["name"] == name)
        self.assertEqual(schema["properties"]["offset"], {"type": "integer", "minimum": 0})
        page = {"items": [{"id": "out_older"}], "total": 75}
        with patch.object(self.tools, "_request", return_value=page) as fetch:
            self.assertEqual(self.tools.call(name, {}), page)
            fetch.assert_called_once_with("GET", "/api/lab/history?limit=50")
            fetch.reset_mock()
            self.assertEqual(self.tools.call(name, {"limit": 24, "offset": 24}), page)
            fetch.assert_called_once_with("GET", "/api/lab/history?limit=24&offset=24")

    def test_workbench_panel_reads_published_lab_sample_without_authorization(self):
        path = "/static/lab-style-samples/M004-0123456789ab.webp"
        with patch.object(self.opener, "open", return_value=MediaResponse(WEBP, "image/webp")) as request:
            result = read_panel_catalog(self.tools, {"path": path})
        self.assertEqual(base64.b64decode(result["image_base64"]), WEBP)
        self.assertEqual(result["mime_type"], "image/webp")
        fetched = request.call_args.args[0]
        self.assertEqual(fetched.full_url, "https://alchemy.example" + path)
        self.assertIsNone(fetched.get_header("Authorization"))

    def test_serial_panel_can_search_and_read_a_lead_while_an_old_tile_is_stalled(self):
        old = "/api/v2/case-thumbnails/grid/images/test/old.jpg"
        lead = "/api/v2/structured-templates/media/0123456789abcdef/305/sample-grid"
        held, finished = Event(), Event()

        def open_image(request, *, timeout):
            if request.full_url.endswith(old):
                held.wait(2)
                finished.set()
            return MediaResponse(WEBP, "image/webp")

        with patch.object(self.opener, "open", side_effect=open_image) as opened, \
                patch.object(self.tools, "_request", return_value={"cases": []}) as query:
            tile = {"path": old, "grid": "tile"}
            try:
                self.assertEqual(read_panel_catalog(self.tools, tile), {"pending": True})
                self.assertEqual(read_panel_catalog(self.tools, tile), {"pending": True})
                search = {"path": "/api/v2/prompt-cases/search", "body": {
                    "query_text": "", "library": "all", "similar_case_id": "case_structured_101"}}
                self.assertEqual(read_panel_catalog(self.tools, search), {"cases": []})
                query.assert_called_once()
                result = read_panel_catalog(self.tools, {"path": lead, "grid": "lead"})
                self.assertEqual(base64.b64decode(result["image_base64"]), WEBP)
                self.assertFalse(finished.is_set())
            finally:
                held.set()
            self.assertTrue(finished.wait(1))
            self.assertEqual(read_panel_catalog(self.tools, {**tile, "grid": "lead"})["mime_type"], "image/webp")
            self.assertEqual(opened.call_count, 2)

    def test_panel_grid_handoff_is_bounded_and_scoped_to_the_same_account_and_site(self):
        path = "/api/v2/case-thumbnails/grid/images/test/one.jpg"
        tile = {"path": path, "grid": "tile"}
        lead = {"path": path, "grid": "lead"}
        other = VersionedTools("https://alchemy.example", "other-key", opener=self.opener)
        site = VersionedTools("https://other.example", "test-key", opener=self.opener)
        release = Event()

        def open_image(request, *, timeout):
            if request.get_header("Authorization") == "Bearer test-key" and request.host == "alchemy.example":
                release.wait(2)
            return MediaResponse(WEBP, "image/webp")

        with patch.object(self.opener, "open", side_effect=open_image) as opened:
            try:
                self.assertEqual(read_panel_catalog(self.tools, tile), {"pending": True})
                self.assertEqual(read_panel_catalog(other, tile), {"pending": True, "busy": True})
                self.assertEqual(read_panel_catalog(other, lead)["mime_type"], "image/webp")
                self.assertEqual(read_panel_catalog(site, lead)["mime_type"], "image/webp")
            finally:
                release.set()
            self.assertEqual(read_panel_catalog(self.tools, lead)["mime_type"], "image/webp")
            self.assertEqual(opened.call_count, 3)

    def test_panel_cooperative_reads_only_allow_v2_grid_images(self):
        for path in ["/api/v2/case-thumbnails/preview/images/poster/demo.jpg",
                     "/api/v2/structured-templates/media/0123456789abcdef/1/original",
                     "/api/v2/structured-templates/media/0123456789abcdef/1/preview",
                     "/api/v2/case-thumbnails/grid/images/poster/..",
                     "/api/v2/prompt-cases/search", "/api/access/capabilities",
                     "/static/lab-style-samples/M004-0123456789ab.webp"]:
            with self.subTest(path=path), self.assertRaises(VersionedToolError):
                read_panel_catalog(self.tools, {"path": path, "grid": "tile"})
        self.assertEqual(self.opener.requests, [])

    def test_bad_grid_does_not_leave_a_poisoned_future(self):
        lead = {"path": "/api/v2/structured-templates/media/0123456789abcdef/51/grid", "grid": "lead"}
        with patch.object(self.opener, "open", side_effect=[
            MediaResponse(b"", "image/webp"), MediaResponse(WEBP, "image/webp"),
        ]) as opened:
            with self.assertRaises(VersionedToolError):
                read_panel_catalog(self.tools, lead)
            self.assertEqual(read_panel_catalog(self.tools, lead)["mime_type"], "image/webp")
            self.assertEqual(opened.call_count, 2)

    def test_workbench_panel_forwards_native_lab_semantic_search(self):
        path = "/api/lab/rare-style-explorer/styles/search"
        with patch.object(self.tools, "_request", return_value={"styles": []}) as fetch:
            read_panel_catalog(self.tools, {"path": path, "body": {"query_text": "chrome", "family_filter": "material"}})
            fetch.assert_called_once_with("POST", path, {"query_text": "chrome", "family_filter": "material",
                                                       "limit": 620, "diversity_level": "medium"})

    def test_open_uses_the_configured_key_and_only_the_expected_workbench_link(self):
        path = "/codex-workbench#ticket=awt_" + "A" * 43
        for returned in (path, "https://another.example/codex-workbench"):
            with self.subTest(returned=returned), patch.object(
                self.opener, "open", return_value=MediaResponse(
                    ('{"open_path":"' + returned + '"}').encode(), "application/json"),
            ) as fetch:
                if returned == path:
                    result = self.tools.call("alchemy_open_workbench", {})
                    self.assertEqual(result, {"open_url": "https://alchemy.example" + path})
                else:
                    with self.assertRaisesRegex(VersionedToolError, "workbench_open_path_invalid"):
                        self.tools.call("alchemy_open_workbench", {})
                request = fetch.call_args.args[0]
                self.assertEqual(request.full_url, "https://alchemy.example/api/access/workbench/open")
                self.assertEqual(request.get_header("Authorization"), "Bearer test-key")

    def test_generation_requires_confirmed_chat_and_maps_the_frozen_parameters(self):
        import json

        key = "12345678-1234-4123-a123-1234567890ab"
        for product, parameters, path, response, expected in (
            ("v2", {"template_case_id": "case_selected", "count": 2}, "/api/v2/creative/runs/async",
             {"run_id": "run_original", "status": "queued"},
             {"user_prompt": "Matcha poster", "template_case_id": "case_selected", "mode_hint": "template_customize",
              "output": {"count": 2, "aspect_ratio": "4:5"}}),
            ("lab", {"selected_style_ids": ["M002"], "images_per_style": 2}, "/api/lab/rare-style-explorer/sessions",
             {"session": {"id": "run_original", "status": "queued"}},
             {"idea": "Matcha poster", "selected_style_ids": ["M002"], "target_count": 2,
              "images_per_style": 2, "aspect_ratio": "4:5"}),
        ):
            args = {"selection": {"selection_id": key,
                "parameters": {"product": product, "aspect_ratio": "4:5", **parameters}},
                "prompt": "Matcha poster", "user_confirmed": False}
            with self.subTest(product=product), patch.object(self.opener, "open") as fetch:
                with self.assertRaisesRegex(VersionedToolError, "workbench_generation_requires_instruction"):
                    self.tools.call("alchemy_generate_workbench", args)
                fetch.assert_not_called()
                fetch.side_effect = [MediaResponse(json.dumps(response).encode(), "application/json") for _ in range(2)]
                args["user_confirmed"] = True
                first = self.tools.call("alchemy_generate_workbench", args)
                again = self.tools.call("alchemy_generate_workbench", args)
                self.assertEqual(first, again)
                self.assertEqual(first["run_id"], "run_original")
                for call in fetch.call_args_list:
                    req = call.args[0]
                    self.assertEqual(req.full_url, "https://alchemy.example" + path)
                    self.assertEqual(req.get_header("Idempotency-key"), key)
                    self.assertEqual(json.loads(req.data), expected)

    def test_result_continues_same_task_without_writing_and_pairs_native_media(self):
        import json

        run = {"run_id": "run_original", "status": "completed", "selected_cases": [{"case_id": "original_case"}],
               "generation_jobs": [{"outputs": [{"output_id": "out_x", "review": {"decision": "needs_review"}}]}]}
        with patch.object(self.opener, "open", return_value=MediaResponse(json.dumps(run).encode(), "application/json")) as fetch:
            summary = self.tools.call("alchemy_get_workbench_run", {"product": "v2", "run_id": "run_original"})
            self.assertEqual(fetch.call_args.args[0].get_method(), "GET")
            self.assertTrue(fetch.call_args.args[0].full_url.endswith("/api/v2/creative/runs/run_original?view=compact"))
            self.assertEqual(summary["outputs"], [{"output_id": "out_x", "review": {"decision": "needs_review"}}])
        with patch.object(self.opener, "open", return_value=MediaResponse(json.dumps(run).encode(), "application/json")) as fetch:
            self.tools.call("alchemy_v2_get_creative_run", {"run_id": "run_original"})
            self.assertTrue(fetch.call_args.args[0].full_url.endswith("/api/v2/creative/runs/run_original?view=full"))
        both = self.tools.call(WORKBENCH_IMAGE_TOOL, {"product": "v2", "output_id": "out_x", "rendition": "both"})
        self.assertEqual([value["type"] for value in both["content"]], ["text", "image", "resource"])
        self.assertEqual(base64.b64decode(both["content"][2]["resource"]["blob"]), PNG)

    def test_v2_poll_returns_confirmed_image_parameter_failure_for_original_run(self):
        import json

        code = "codex_image_tool_arguments_rejected"
        message = "Codex 图片工具拒绝了不支持的参数，生图请求未发送。"
        run = {"run_id": "run_original", "status": "failed", "generation_jobs": [
            {"outputs": [], "error": {"error_code": "bridge_terminal", "message": message,
                                      "detail": {"attention_code": code, "private": "omit this"}}}
        ]}
        with patch.object(self.opener, "open", return_value=MediaResponse(json.dumps(run).encode(), "application/json")) as fetch:
            run_result = self.tools.call("alchemy_get_workbench_run", {"product": "v2", "run_id": "run_original"})
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.args[0].get_method(), "GET")
        self.assertTrue(run_result["terminal"])
        self.assertEqual(run_result["outputs"], [])
        self.assertEqual(run_result["error"], {"code": code, "message": message})

    def test_v1_format_quality_and_original_job_use_native_parameters(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        args = {"selection": {"selection_id": key.upper(), "settings_version": 2, "parameters": {
            "product": "v1", "aspect_ratio": "2:3", "count": 3, "quality": "medium", "output_format": "webp",
            "work_intensity": "studio",
        }}, "prompt": "A blue poster", "user_confirmed": True, "asset_ids": ["asset_ref"]}
        with patch.object(self.tools, "_request", side_effect=[
            {"id": "ses_once"}, {"id": "job_original", "status": "queued"},
            {"id": "job_original", "status": "ready", "outputs": [{"id": "out_x"}]},
        ]) as fetch:
            first = self.tools.call("alchemy_generate_workbench", args)
            final = self.tools.call("alchemy_get_workbench_run", {"product": "v1", "run_id": first["run_id"]})
            self.assertEqual(fetch.call_args_list[0].kwargs["submission_id"], key)
            self.assertEqual(fetch.call_args_list[1].args[2], {
                "session_id": "ses_once", "prompt": "A blue poster", "count": 3, "size": "1024x1536",
                "size_mode": "aspect",
                "quality": "medium", "output_format": "webp", "asset_ids": ["asset_ref"], "idempotency_key": key,
                "work_intensity": "studio",
            })
            self.assertEqual(fetch.call_args_list[2].args, ("GET", "/v1/image/jobs/job_original?read_only=true"))
            self.assertTrue(final["terminal"])
            self.assertEqual(final["outputs"][0]["output_id"], "out_x")

    def test_v2_mcp_default_size_has_no_pixel_authority(self):
        for args in ({"prompt": "lamp"}, {"prompt": "lamp", "size": "1024x1024"}):
            with patch.object(self.tools, "_request", return_value={"job_id": "fixture"}) as fetch:
                self.tools.call("alchemy_v2_create_image_job", args)
            plan = fetch.call_args.args[2]["prompt_plan"]
            self.assertEqual(plan["provider_parameters"]["size"], "1024x1024")
            self.assertEqual(plan.get("user_variables", {}).get("size_mode") == "aspect", "size" not in args)

    def test_v3_planning_receipt_resolves_to_original_job_and_review_outputs(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        args = {"selection": {"selection_id": key, "settings_version": 2, "parameters": {
            "product": "v3", "count": 2, "variation_mode": "creative_exploration", "aspect_ratio": "3:2",
            "preserve_person_identity": False, "preserve_scene_consistency": True,
            "brand_or_project_name": "Mint Lab", "visual_tone": "Crisp",
        }}, "prompt": "A blue poster", "user_confirmed": True}
        with patch.object(self.tools, "_request", side_effect=[
            {"project": {"project_id": "project_once"}},
            {"metadata": {"current_operation": {"operation_id": "operation_once", "state": "planning"}}},
            {"operation_id": "operation_once", "state": "completed", "job_id": "job_x", "terminal": True},
            {"job_id": "job_x", "status": "generated"},
            {"manifest": {"job_id": "job_x", "generated_assets": [
                {"output_id": "out_x", "download_url": "/api/v3/creative-agent/outputs/out_x/download"}],
                "review_items": [{"output_id": "out_review", "review_reason": "lighting",
                                  "download_url": "/api/v3/creative-agent/outputs/out_review/download"}]}},
        ]) as fetch:
            first = self.tools.call("alchemy_generate_workbench", args)
            self.assertEqual(first["run_id"], "operation_once")
            final = self.tools.call("alchemy_get_workbench_run", {
                "product": "v3", "run_id": first["run_id"], "project_id": first["project_id"],
            })
            self.assertEqual([Call.args[0] for Call in fetch.call_args_list], ["POST", "POST", "GET", "GET", "GET"])
            self.assertEqual(fetch.call_args_list[0].kwargs["submission_id"], key)
            self.assertEqual(fetch.call_args_list[1].kwargs["submission_id"], key)
            metadata = fetch.call_args_list[1].args[2]["metadata"]
            self.assertEqual(metadata["requested_image_size"], "1536x1024")
            self.assertEqual(metadata["variation_mode_override"], "creative_exploration")
            self.assertEqual((metadata["brand_or_project_name"], metadata["visual_tone"]), ("Mint Lab", "Crisp"))
            self.assertEqual(metadata["advanced_reference_controls"], {
                "preserve_person_identity": False, "preserve_scene_consistency": True,
            })
            self.assertEqual(fetch.call_args_list[1].args[2]["advanced_reference_controls"], metadata["advanced_reference_controls"])
            self.assertTrue(final["terminal"])
            self.assertEqual(final["outputs"], [
                {"output_id": "out_x", "needs_review": False, "review": None},
                {"output_id": "out_review", "needs_review": True, "review": {"reason": "lighting"}},
            ])

    def test_v3_continuation_plans_in_selected_project_with_project_context(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        args = {
            "selection": {"selection_id": key, "settings_version": 2, "parameters": {
                "product": "v3", "project_id": "project_existing", "count": 2, "aspect_ratio": "3:2",
            }},
            "prompt": "Continue the poster series", "user_confirmed": True,
        }
        operation = {"metadata": {"current_operation": {"operation_id": "operation_once", "state": "planning"}}}
        with patch.object(self.tools, "_request", return_value=operation) as call:
            result = self.tools.call("alchemy_generate_workbench", args)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.args[:2], ("POST", "/api/v3/creative-agent/projects/project_existing/jobs"))
        self.assertEqual(call.call_args.kwargs["submission_id"], key)
        self.assertIs(call.call_args.args[2]["use_project_context"], True)
        self.assertEqual(call.call_args.args[2]["uploaded_asset_ids"], [])
        self.assertEqual(result["project_id"], "project_existing")

    def test_auto_case_and_lab_quality_are_forwarded(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        args = {"selection": {"selection_id": key, "parameters": {"product": "v2", "count": 1}},
                "prompt": "Blue poster", "user_confirmed": True}
        with patch.object(self.tools, "_request", return_value={"run_id": "run_x", "status": "queued"}) as fetch:
            self.tools.call("alchemy_generate_workbench", args)
            self.assertEqual(fetch.call_args.args[2], {"user_prompt": "Blue poster", "output": {"count": 1}})
        args["selection"]["parameters"] = {"product": "lab", "selected_style_ids": ["M002"],
                                           "images_per_style": 2, "quality_enhancement": "curated"}
        with patch.object(self.tools, "_request", return_value={"session": {"id": "lab_x", "status": "queued"}}) as fetch:
            self.tools.call("alchemy_generate_workbench", args)
            self.assertEqual(fetch.call_args.args[2]["quality_enhancement"], "curated")
            self.assertEqual(fetch.call_args.args[2]["target_count"], 2)

    def test_web_v2_portrait_transform_and_template_variables(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        params = {"product": "v2", "template_case_id": "case_selected", "count": 3, "aspect_ratio": "2:3",
                  "prompt_transform_mode": "enhanced", "subject": "茶壶", "style": "克制", "use_case": "封面"}
        args = {"selection": {"selection_id": key, "settings_version": 2, "parameters": params},
                "prompt": "Blue poster", "user_confirmed": True}
        with patch.object(self.tools, "_request", return_value={"run_id": "run_x", "status": "queued"}) as fetch:
            self.tools.call("alchemy_generate_workbench", args)
            fetch.assert_called_once_with("POST", "/api/v2/creative/runs/async", {
                "user_prompt": "Blue poster\n替换主体：茶壶\n想要的感觉：克制\n使用场景：封面",
                "template_case_id": "case_selected", "mode_hint": "template_customize",
                "output": {"count": 3, "aspect_ratio": "1024x1536", "quality": "high", "output_format": "png",
                           "provider_hint": "auto", "prompt_transform_mode": "enhanced"},
            }, submission_id=key)

    def test_web_lab_auto_sampling_and_independent_target_match_the_web_request(self):
        key = "12345678-1234-4123-a123-1234567890ab"
        params = {"product": "lab", "target_count": 4, "images_per_style": 2, "aspect_ratio": "2:3",
                  "generation_interval_seconds": 0, "mode": "product", "style_family": "material",
                  "freshness": "normal", "intent_director": "off", "quality_enhancement": "balanced", "seed": 0}
        args = {"selection": {"selection_id": key, "settings_version": 2, "parameters": params},
                "prompt": "Tea bottle", "user_confirmed": True}
        with patch.object(self.tools, "_request", return_value={"session": {"id": "lab_x", "status": "queued"}}) as fetch:
            self.tools.call("alchemy_generate_workbench", args)
            expected = {field: value for field, value in params.items() if field not in {"product", "aspect_ratio"}}
            self.assertEqual(fetch.call_args.args[2], {"idea": "Tea bottle", "selected_style_ids": [],
                                                       "aspect_ratio": "portrait", "avoid_generic": True,
                                                       "reference_mode": "off", **expected})
            params.update(target_count=3, selected_style_ids=["M001", "M002"])
            self.tools.call("alchemy_generate_workbench", args)
            self.assertEqual(fetch.call_args.args[2]["target_count"], 3)
            params["target_count"] = 5
            with self.assertRaisesRegex(VersionedToolError, "workbench_lab_selection_invalid"):
                self.tools.call("alchemy_generate_workbench", args)
            self.assertEqual(fetch.call_count, 2)

    def test_preview_mcp_result_remains_native_image(self):
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": WORKBENCH_IMAGE_TOOL, "arguments": {"product": "v2", "output_id": "out_x"},
        }}
        with patch.object(VersionedTools, "from_environment", return_value=self.tools):
            result = standalone_api_mcp.dispatch(message)["result"]
        self.assertEqual(result["content"][1]["type"], "image")
        self.assertEqual(base64.b64decode(result["content"][1]["data"]), WEBP)
        self.assertEqual(self.opener.requests[0].full_url, "https://alchemy.example/api/v2/image/history/out_x/preview")

    def test_original_bytes_and_product_scopes(self):
        for product, path in (
            ("v1", "/v1/outputs/out_x/download"),
            ("v2", "/api/v2/outputs/out_x/download?direct=true"),
            ("v3", "/api/v3/creative-agent/outputs/out_x/download"),
            ("lab", "/api/lab/outputs/out_x/download"),
        ):
            with self.subTest(product=product):
                result = self.tools.call(WORKBENCH_IMAGE_TOOL, {
                    "product": product, "output_id": "out_x", "rendition": "original",
                })
                resource = result["content"][1]["resource"]
                self.assertEqual(base64.b64decode(resource["blob"]), PNG)
                self.assertEqual(resource["uri"], f"alchemy://original/{product}/out_x.png")
                request = self.opener.requests[-1]
                self.assertEqual(request.full_url, "https://alchemy.example" + path)
                self.assertEqual(request.get_header("X-alchemy-verify-original"), "1")
                self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
                self.assertEqual(request.get_method(), "GET")

    def test_rejects_missing_permissions_redirects_and_invalid_ids(self):
        with self.assertRaises(VersionedToolError):
            self.tools.call(WORKBENCH_IMAGE_TOOL, {"product": "v1", "output_id": "../out_x"})
        self.assertEqual(self.opener.requests, [])
        for status in (302, 401, 403, 404):
            with self.subTest(status=status), patch.object(
                self.opener, "open", side_effect=HTTPError("test", status, "", {}, None),
            ) as fetch:
                with self.assertRaises(VersionedToolError) as error:
                    self.tools.call(WORKBENCH_IMAGE_TOOL, {"product": "lab", "output_id": "out_x"})
                self.assertEqual(error.exception.http_status, status)
                self.assertFalse(error.exception.outcome_unknown)
                self.assertEqual(fetch.call_count, 1)

    def test_retries_one_original_read_after_network_or_gateway_failure(self):
        for first in (URLError("socket"), HTTPError("test", 502, "", {}, None)):
            with self.subTest(first=first), patch.object(self.opener, "open", side_effect=[
                first, MediaResponse(PNG, "image/png"),
            ]) as fetch:
                args = {"product": "v2", "output_id": "out_x", "rendition": "original"}
                result = self.tools.call(WORKBENCH_IMAGE_TOOL, args)
                self.assertEqual(base64.b64decode(result["content"][1]["resource"]["blob"]), PNG)
                self.assertEqual(fetch.call_count, 2)
                self.assertIs(fetch.call_args_list[0].args[0], fetch.call_args_list[1].args[0])
                self.assertEqual(fetch.call_args_list[1].args[0].get_method(), "GET")

    def test_gateway_integrity_failure_returns_download_only_guidance(self):
        failure = {"detail": {"code": "original_image_invalid", "message": "private-message"}}
        response = HTTPError("test", 502, "", {}, BytesIO(json.dumps(failure).encode()))
        with patch.object(self.opener, "open", side_effect=response) as fetch:
            with self.assertRaisesRegex(VersionedToolError, "workbench_original_integrity_failed") as error:
                self.tools.call(WORKBENCH_IMAGE_TOOL, {"product": "lab", "output_id": "out_x", "rendition": "original"})
            self.assertEqual(fetch.call_count, 1)
            self.assertIn("Do not generate again", error.exception.as_dict()["instruction"])
            self.assertNotIn("private-message", str(error.exception.as_dict()))

    def test_other_original_formats_use_exact_bytes(self):
        app = BUNDLE.parents[2]
        for path, mime in (("mobile_static/showcase/city-poster.jpg", "image/jpeg"),
                           ("static/alchemy-logo/00.webp", "image/webp")):
            data = (app / path).read_bytes()
            response = MediaResponse(data, mime)
            response.headers["X-Alchemy-Original-Bytes"] = str(len(data))
            response.headers["X-Alchemy-Original-SHA256"] = sha256(data).hexdigest()
            with patch.object(self.opener, "open", return_value=response):
                result = self.tools.call(WORKBENCH_IMAGE_TOOL, {
                    "product": "v3", "output_id": "out_x", "rendition": "original",
                })["content"]
                self.assertEqual(json.loads(result[0]["text"])["sha256"], sha256(data).hexdigest())
                self.assertEqual(base64.b64decode(result[1]["resource"]["blob"]), data)

    def test_partial_response_is_not_saved_as_original(self):
        parts = [MediaResponse(PNG, "image/png"), MediaResponse(PNG, "image/png")]
        for part in parts:
            part.headers["Content-Length"] = str(len(PNG) + 5)
        with TemporaryDirectory() as directory, patch.object(self.opener, "open", side_effect=parts) as fetch:
            tools = VersionedTools("https://alchemy.example", "test-key", opener=self.opener,
                                   output_directory=directory)
            with self.assertRaisesRegex(VersionedToolError, "workbench_image_unavailable"):
                tools.call(WORKBENCH_IMAGE_TOOL, {"product": "v2", "output_id": "out_x", "rendition": "original"})
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_does_not_return_html_or_too_large_original(self):
        for body, mime in ((b"<html>", "text/html"), (b"not an image", "image/png"),
                           (PNG + bytes(8 * 1024 * 1024), "image/png")):
            with patch.object(self.opener, "open", return_value=MediaResponse(body, mime)):
                with self.assertRaises(VersionedToolError):
                    self.tools.call(WORKBENCH_IMAGE_TOOL, {"product": "lab", "output_id": "out_x", "rendition": "original"})

    def test_original_requires_complete_and_verified_bytes_before_resource_or_file(self):
        args = {"product": "v2", "output_id": "out_x", "rendition": "original"}
        for case in ("signature", "partial", "range", "missing", "size", "hash"):
            part = MediaResponse(PNG[:8] if case == "signature" else PNG, "image/png")
            if case == "partial":
                part.status = 206
            if case == "range":
                part.headers["Content-Range"] = "bytes 0-67/99"
            if case == "missing":
                del part.headers["X-Alchemy-Original-SHA256"]
            if case == "size":
                part.headers.replace_header("X-Alchemy-Original-Bytes", "99")
            if case == "hash":
                part.headers.replace_header("X-Alchemy-Original-SHA256", "0" * 64)
            with self.subTest(case=case), patch.object(self.opener, "open", return_value=part) as fetch:
                with self.assertRaises(VersionedToolError) as error:
                    self.tools.call(WORKBENCH_IMAGE_TOOL, args)
                self.assertIn("Do not generate again", error.exception.as_dict()["instruction"])
                self.assertEqual(fetch.call_count, 1)
                self.assertEqual(fetch.call_args.args[0].get_method(), "GET")

    def test_local_write_failure_allows_only_the_same_original_to_be_retried(self):
        with TemporaryDirectory() as directory:
            tools = VersionedTools("https://alchemy.example", "test-key", opener=self.opener,
                                   output_directory=directory)
            args = {"product": "v1", "output_id": "out_x", "rendition": "original"}
            for failure in (patch("os.fsync", side_effect=OSError("disk full")),
                            patch("os.link", side_effect=OSError("unsupported filesystem"))):
                with failure, self.assertRaisesRegex(VersionedToolError, "workbench_original_save_failed"):
                    tools.call(WORKBENCH_IMAGE_TOOL, args)
                self.assertEqual(list(Path(directory).iterdir()), [])
            tools.call(WORKBENCH_IMAGE_TOOL, args)
            self.assertEqual((Path(directory) / "v1-out_x.png").read_bytes(), PNG)
            self.assertEqual([r.get_method() for r in self.opener.requests], ["GET"] * 3)

    def test_saves_byte_identical_local_file_without_overwriting(self):
        with TemporaryDirectory() as directory:
            tools = VersionedTools("https://alchemy.example", "test-key", opener=self.opener,
                                   output_directory=directory)
            args = {"product": "lab", "output_id": "out_x", "rendition": "original"}
            locator = tools.call(WORKBENCH_IMAGE_TOOL, args)["content"][1]
            self.assertEqual(locator["type"], "resource_link")
            original = Path(directory) / "lab-out_x.png"
            self.assertEqual(locator["uri"], original.resolve().as_uri())
            self.assertEqual(original.read_bytes(), PNG)
            self.assertEqual(tools.call(WORKBENCH_IMAGE_TOOL, args)["content"][1], locator)
            original.write_bytes(b"existing user file")
            with self.assertRaisesRegex(VersionedToolError, "workbench_output_already_exists"):
                tools.call(WORKBENCH_IMAGE_TOOL, args)
            self.assertEqual(original.read_bytes(), b"existing user file")


if __name__ == "__main__":
    unittest.main()
