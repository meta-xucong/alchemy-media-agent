"""The published integration kit must match the on-page examples and be safe to try."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import zipfile

import pytest

from original_fixture import PNG
from scripts.build_alchemy_developer_kit import OUTPUT, build


def test_public_kit_matches_website_and_default_commands_are_offline(tmp_path):
    assert OUTPUT.read_bytes() == build(), "Run python scripts/build_alchemy_developer_kit.py"
    with zipfile.ZipFile(OUTPUT) as archive:
        assert sorted(archive.namelist()) == [
            "ALCHEMY_OPENAPI.json",
            "README.en.md", "README.md", "check.mjs", "customer-orders.mjs", "demo.mjs",
            "ownership.mjs", "run.mjs", "sqlite-orders.mjs", "v1-lab.mjs",
            "v2-cards.zh-CN.mjs", "v2.mjs", "v3.mjs",
        ]
        archive.extractall(tmp_path)
    guard = tmp_path / "guard.mjs"
    guard.write_text("""
import assert from 'node:assert/strict';
import net from 'node:net';
// Commands with no action must stay offline even with the new default dialer.
net.Socket.prototype.connect = () => { throw new Error('Unexpected external connection'); };
delete process.env.ALCHEMY_INGRESS_IPS;
delete process.env.NODE_USE_ENV_PROXY;
delete process.env.ALCHEMY_TRANSPORT;
if (process.argv[2] === '--live' || process.argv[2] === '--balance') process.env.ALCHEMY_TRANSPORT = 'fetch';
let count = 0;
globalThis.fetch = async (url, opts) => {
  const balance = process.argv[2] === '--balance';
  assert.ok(balance || process.argv[2] === '--live');
  assert.equal(String(url), 'https://alchemy.aiself.vip/api/access/' + (balance ? 'balance' : 'capabilities'));
  assert.equal(opts.method, 'GET');
  assert.equal(opts.redirect, 'error');
  assert.equal(opts.headers.Authorization, 'Bearer fixture-secret');
  count++;
  if (balance) return new Response('{"balance":0}');
  return new Response('{"surfaces":["v1","v2","v3","lab"]}');
};
process.on('exit', () => assert.equal(count, ['--live','--balance'].includes(process.argv[2]) ? 1 : 0));
""", encoding="utf-8")
    for args, expected in [
        (["check.mjs"], "Offline OK"), (["check.mjs", "--live"], "v1, v2, v3, lab"),
        (["check.mjs", "--balance"], "account balance: 0"),
        (["v3.mjs"], "No request sent"), (["v2.mjs"], "No request sent"), (["v1-lab.mjs"], "No request sent"),
        *((["run.mjs", product], "Offline OK " + product) for product in ("v1", "v2", "v3", "lab")),
    ]:
        run = subprocess.run(
            ["node", "--import", "./guard.mjs", *args], cwd=tmp_path,
            env={**os.environ, "ALCHEMY_API_KEY": "fixture-secret"},
            capture_output=True, check=True, encoding="utf-8", timeout=15,
        )
        assert expected in run.stdout and "fixture-secret" not in run.stdout + run.stderr
    assert list(tmp_path.glob("*.json")) == [tmp_path / "ALCHEMY_OPENAPI.json"]
    assert (tmp_path / "ALCHEMY_OPENAPI.json").read_bytes() == (OUTPUT.parent / "ALCHEMY_OPENAPI.json").read_bytes()


def test_server_side_customer_scopes_and_binding_races(tmp_path):
    with zipfile.ZipFile(OUTPUT) as archive:
        archive.extractall(tmp_path)
    script = Path(__file__).with_name("kit_ownership.mjs").resolve()
    result = subprocess.run(["node", str(script)], cwd=tmp_path, timeout=25, capture_output=True, encoding="utf-8")
    assert result.returncode == 0 and "offline ownership OK" in result.stdout, result.stderr


@pytest.mark.parametrize("lang", ["zh-CN", "en"])
def test_history_reader_and_legacy_errors_from_download(tmp_path, lang):
    with zipfile.ZipFile(OUTPUT) as archive:
        archive.extractall(tmp_path)
    script = Path(__file__).with_name("kit_history.mjs").resolve()
    result = subprocess.run(["node", str(script)], cwd=tmp_path, timeout=20, capture_output=True,
                            encoding="utf-8", env={**os.environ, "ALCHEMY_LANGUAGE": lang})
    assert result.returncode == 0, result.stderr


def test_customer_recovery_and_verified_downloads(tmp_path):
    if subprocess.run(["node", "-e", "require('node:sqlite')"], capture_output=True).returncode:
        pytest.skip("SQLite example requires node:sqlite")
    with zipfile.ZipFile(OUTPUT) as archive:
        archive.extractall(tmp_path)
    for lang in ("", ".en"):
        guide = (tmp_path / f"README{lang}.md").read_text(encoding="utf-8")
        blocks = [s for s in re.findall(r"```js\n(.*?)\n```", guide, re.S) if "function orderService(" in s]
        assert len(blocks) == 1
        (tmp_path / f"service{lang}.mjs").write_text(blocks[0], encoding="utf-8")
    script = Path(__file__).with_name("kit_customer_orders.mjs").resolve()
    result = subprocess.run(["node", str(script)], cwd=tmp_path, timeout=25, capture_output=True, encoding="utf-8")
    assert result.returncode == 0 and "customer recovery and download OK" in result.stdout, result.stderr


def test_balance_command_never_turns_invalid_data_into_zero(tmp_path):
    with zipfile.ZipFile(OUTPUT) as archive:
        archive.extractall(tmp_path)
    (tmp_path / "guard.mjs").write_text("""
import assert from 'node:assert/strict';
process.env.ALCHEMY_TRANSPORT = 'fetch';
globalThis.fetch = async (url, options) => {
  assert.equal(String(url), 'https://alchemy.aiself.vip/api/access/balance');
  assert.equal(options.method, 'GET');
  return new Response('{"balance":null,"email":"private@example.test"}');
};
""", encoding="utf-8")
    run = subprocess.run(
        ["node", "--import", "./guard.mjs", "check.mjs", "--balance"], cwd=tmp_path,
        env={**os.environ, "ALCHEMY_API_KEY": "fixture-secret"}, capture_output=True, encoding="utf-8", timeout=15,
    )
    assert run.returncode != 0 and "balance" in run.stderr and not run.stdout
    assert "fixture-secret" not in run.stderr and "private@example.test" not in run.stderr


@pytest.fixture
def run_kit(tmp_path):
    with zipfile.ZipFile(OUTPUT) as archive:
        archive.extractall(tmp_path)
    transport = Path(__file__).with_name("kit_transport.mjs").resolve().as_uri()

    def run(*args, success=False, scenario="", key="fixture-secret"):
        log = tmp_path / "calls.log"
        log.write_text("", encoding="utf-8")
        result = subprocess.run(
            ["node", "--import", transport, *args], cwd=tmp_path,
            env={**os.environ, "ALCHEMY_API_KEY": key, "KIT_SCENARIO": scenario},
            capture_output=True, encoding="utf-8", timeout=15,
        )
        output = result.stdout + result.stderr
        assert "fixture-secret" not in output
        assert (result.returncode == 0) == success, output
        return output, log.read_text(encoding="utf-8").splitlines()
    return run


@pytest.mark.parametrize("product", ["v1", "v2", "v3", "lab"])
@pytest.mark.parametrize("scenario", ["flaky", "clash", "output", "options"])
def test_four_product_recovery_and_identity(tmp_path, run_kit, product, scenario):
    args = ["run.mjs", product, "--generate", "order", "--prompt", "demo"]
    if product == "lab":
        args += ["--style", "ink_1"]
    if scenario == "options":
        args += ["--aspect-ratio", "3:4", "--count", "2"]
    success = scenario in ("flaky", "options")
    msg, calls = run_kit(*args, scenario="p1-" + scenario, success=success)
    writes = [c for c in calls if not c.startswith("GET ")]
    assert len(writes) == len(set(writes)) == (2 if product in ("v1", "v3") else 1)
    if not success:
        assert "invalid_schema" in msg and not any("/outputs/" in c for c in calls)
        assert not list((tmp_path / "order").glob("*.png"))
    if scenario == "flaky":
        assert sum("/submissions/" in c or "-submissions/" in c for c in calls) == 2
        assert calls.count("GET /api/access/capabilities") == 2
        assert sum("/outputs/out1/download" in c for c in calls) == 2
        assert (tmp_path / "order/receipt.json").is_file() or product == "v3"
        _, calls = run_kit("run.mjs",product,"--resume","order", scenario="p1-flaky",success=True)
        assert all(c.startswith("GET ") for c in calls)


@pytest.mark.parametrize("scenario", ["early", "child"])
def test_v2_conflicting_second_child_prevents_first_download(run_kit, scenario):
    msg, calls = run_kit("run.mjs", "v2", "--generate", "order", "--prompt", "test", scenario="p1-"+scenario)
    assert "invalid_schema" in msg and not any("/outputs/" in c for c in calls)


@pytest.mark.parametrize("product,limit", [("v1",10),("v2",8),("v3",4),("lab",4)])
def test_invalid_generation_choices_stop_before_network(run_kit, product, limit):
    for option in [("--count", "0"), ("--count", "1.5"), ("--count", str(limit+1)), ("--aspect-ratio","bad")]:
        style = ["--style", "ink_1"] if product=="lab" else []
        _, calls = run_kit("run.mjs",product,"--generate","order","--prompt","test",*style,*option)
        assert not calls


@pytest.mark.parametrize("lang", ["", ".en"])
def test_novice_commands_from_readme_only(tmp_path, run_kit, lang):
    text = (tmp_path / f"README{lang}.md").read_text(encoding="utf-8")
    offline, lookups, resume = re.findall(r"\x60{3}sh\n(node .*?)\n\x60{3}", text, re.S)
    assert "--generate" not in offline + lookups + resume
    assert len(offline.splitlines()) == 5
    for line in offline.splitlines():
        output, calls = run_kit(*shlex.split(line)[1:], success=True, key="")
        assert "Offline OK" in output and not calls
    for line, label in zip(lookups.splitlines(), ["enabled products", "coffee_1", "ink_1"], strict=True):
        output, calls = run_kit(*shlex.split(line)[1:], success=True)
        assert label in output
        assert set(calls) <= {"GET /api/access/capabilities", "POST /api/v2/prompt-cases/search",
                              "GET /api/lab/rare-style-explorer/styles"}
    assert list(tmp_path.glob("*.json")) == [tmp_path / "ALCHEMY_OPENAPI.json"]
    assert (tmp_path / "ALCHEMY_OPENAPI.json").read_bytes() == (OUTPUT.parent / "ALCHEMY_OPENAPI.json").read_bytes()


@pytest.mark.parametrize("lang", ["", ".en"])
def test_card_snippet_from_guide_is_offline_and_keeps_selection(tmp_path, run_kit, lang):
    text = (tmp_path / f"README{lang}.md").read_text(encoding="utf-8")
    snippet, = re.findall(r"\x60{3}js\n(import \{ v2CaseCard .*?)\n\x60{3}", text, re.S)
    (tmp_path / "cards.mjs").write_text(snippet + """
import assert from "node:assert/strict";
const row = Object.freeze({case_id: "case_github_evolinkai_ad_creative_0167_45d4d7",
  summary: '{"type":"raw prompt"}', style_tags: ["studio-lighting", "minimal", "unknown"]});
const title = {}, summary = {}, tags = {};
assert.equal(renderCard(row, title, summary, tags), row.case_id);
assert.equal(title.textContent, "水母主题家居海报");
assert.ok(summary.textContent.includes("淡紫色"));
assert.equal(tags.textContent, "棚拍布光 · 极简");
const fresh = {title:"新版", summary:"接口简介", tags:["标签"]};
assert.deepEqual(v2CaseCard({...row, display:fresh}), fresh);
const future = v2CaseCard({...row, case_id:"future", category:"ecommerce"});
assert.equal(future.category, "电商主图");
assert.ok(!future.summary.includes("raw prompt"));
""", encoding="utf-8")
    _, calls = run_kit("cards.mjs", success=True, key="")
    assert calls == []


@pytest.mark.parametrize("lang", ["", ".en"])
def test_read_only_v2_original_snippet_from_guide(tmp_path, run_kit, lang):
    text = (tmp_path / f"README{lang}.md").read_text(encoding="utf-8")
    snippet, = re.findall(r"\x60{3}js\n(import \{ readV2Task, downloadV2Original .*?)\n\x60{3}", text, re.S)
    (tmp_path / "read.mjs").write_text(snippet.replace("RUN_ID", "run1"), encoding="utf-8")
    output, calls = run_kit("read.mjs", success=True)
    assert calls == ["GET /api/v2/creative/runs/run1", "GET /api/v2/outputs/out1/download?direct=true"]
    assert f"out1 png {len(PNG)}" in output


def test_flags_and_permissions_fail_closed(run_kit):
    for command in [
        "v3.mjs --live", "v3.mjs --generate --resume", "check.mjs --generate",
        "run.mjs v1 --live", "run.mjs lab --generate example --prompt hello",
        "run.mjs lab --generate example --prompt hello --style STYLE_ID",
        "run.mjs v2 --generate example --prompt hello --case CASE_ID",
        "run.mjs v2 --generate example --prompt hello --image menu.png",
        "run.mjs v3 --resume example --generate", "run.mjs v2 --list --generate",
    ]:
        _, calls = run_kit(*command.split())
        assert calls == []
    for key in ("", "Bearer fixture-secret"):
        _, calls = run_kit("v3.mjs", "--generate", key=key)
        assert calls == []
    _, calls = run_kit("run.mjs", "v1", "--generate", "order", "--prompt", "hello", scenario="denied")
    assert calls == ["GET /api/access/capabilities"]


@pytest.mark.parametrize("scenario", ["direct-loss", "direct-accepted"])
def test_direct_v2_order_recovers_without_a_second_write(tmp_path, run_kit, scenario):
    _, calls = run_kit("run.mjs", "v2", "--generate", "order-direct", "--direct", "--prompt", "offline",
                       scenario=scenario, success=True)
    assert [item for item in calls if not item.startswith("GET ")] == ["POST /api/v2/creative/runs"]
    assert sum("/submissions/" in item for item in calls) == int(scenario == "direct-loss")
    assert calls[-2:] == ["GET /api/v2/creative/runs/run1", "GET /api/v2/outputs/out1/download?direct=true"]
    assert (tmp_path / "order-direct/image-1.png").is_file()
    _, resumed = run_kit("run.mjs", "v2", "--resume", "order-direct", success=True)
    assert all(item.startswith("GET ") for item in resumed) and calls[-2:] == resumed[-2:]


@pytest.mark.parametrize("scenario", ["rejected", "foreign", "wrong-ticket", "wrong-id", "unready", "wrong-product", "ok"])
def test_v2_from_guide_only_submits_with_a_confirmed_asset_and_reuses_receipt(tmp_path, run_kit, scenario):
    text = (tmp_path / "README.md").read_text(encoding="utf-8")
    line = next(s for s in text.splitlines() if s.startswith("node run.mjs v2 --generate "))
    args = shlex.split(line.replace("CASE_ID", "coffee_1"))[1:]
    (tmp_path / "menu.png").write_bytes(bytes.fromhex("89504e470d0a1a0a"))
    result, calls = run_kit(*args, scenario=scenario, success=scenario == "ok")
    if scenario in {"rejected", "foreign", "wrong-ticket"}:
        assert calls == ["GET /api/access/capabilities", "POST /api/v2/uploads"]
        assert "upload" in result.lower()
        return
    assert "GET /api/v2/uploads/asset1" in calls
    if scenario in {"wrong-id", "unready"}:
        assert not any("/creative/" in c for c in calls)
        return
    assert calls.count("POST /api/v2/creative/runs/async") == 1
    if scenario == "wrong-product":
        assert "invalid_download_url" in result and not any("/outputs/" in c for c in calls)
    else:
        assert (tmp_path / "order-v2/image-1.png").is_file()
    _, again = run_kit(*args)
    assert again == ["GET /api/access/capabilities"]
    for mode in ("--generate", "--resume"):
        _, reads = run_kit("run.mjs", "v2", mode, "order-v2", success=True)
        assert reads[-1] == "GET /api/v2/outputs/out1/download?direct=true" and all(c.startswith("GET ") for c in reads)
    _, calls = run_kit("run.mjs", "v2", "--resume", "order-v2", scenario="other-owner")
    assert calls == ["GET /api/access/capabilities"]
    assert all("fixture-secret" not in p.read_text(encoding="utf-8") for p in (tmp_path / "order-v2").glob("*.json"))


def test_v2_rotation_recovers_original_without_binding_the_order_to_a_secret(tmp_path, run_kit):
    order = tmp_path / "order-direct"
    order.mkdir()
    submission = "184c1583-3897-43d8-88cc-f4b06a5fe389"
    request = order / "request.json"
    saved = json.dumps({
        "origin": "https://alchemy.aiself.vip", "owner": 1, "product": "v2",
        "original": {"key": submission, "body": '{"user_prompt":"unchanged"}'},
    }).encode()
    request.write_bytes(saved)
    args = ["run.mjs", "v2", "--resume", order.name]
    capabilities = "GET /api/access/capabilities"
    for has_receipt in (False, True):
        before = {file.name: file.read_bytes() for file in order.iterdir()}
        for scenario in ("other-owner", "denied"):
            _, calls = run_kit(*args, scenario=scenario, key="fixture-secret-" + scenario)
            assert calls == [capabilities]
            assert {file.name: file.read_bytes() for file in order.iterdir()} == before
        _, calls = run_kit(*args, scenario="direct-loss", success=True,
                           key="fixture-secret-second" if has_receipt else "fixture-secret-first")
        receipt = [] if has_receipt else ["GET /api/v2/creative/submissions/" + submission]
        assert calls == [capabilities, *receipt, "GET /api/v2/creative/runs/run1",
                         "GET /api/v2/outputs/out1/download?direct=true"]
        assert request.read_bytes() == saved
        assert json.loads((order / "receipt.json").read_text(encoding="utf-8")) == {
            "id": "run1", "submission": submission,
        }
        assert (order / "image-1.png").read_bytes() == PNG


@pytest.mark.parametrize("product", ["v1", "v2", "v3", "lab"])
def test_resume_unbound_private_folder_only_after_exact_history_match(tmp_path, run_kit, product):
    d = tmp_path / "old"
    d.mkdir()
    key = "12345678-1234-4123-a123-1234567890ab"
    base = "https://alchemy.aiself.vip"

    def save(name, value):
        (d / name).write_text(json.dumps(value), encoding="utf-8")

    save("request.json", {"origin": base, "product": product,
        "original": {"key": key, "body": "{}", "headers": {"Idempotency-Key": key}}})
    if product == "v1":
        key = " 订单/42 #? "
        save("image.json", {"body": json.dumps({"session_id":"s1","idempotency_key":key})})
    if product == "v3":
        project = key[:-1] + "c"
        save("v3.json", {"baseUrl":base, "projectKey":project, "jobKey":key, "jobBody":"{}", "projectBody":"{}"})
        save("v3.json.project", {"key":project, "data":"p1"})
        save("v3.json.job", {"key":key,"data":{"projectId":"p1","jobId":"job1","operationId":"op1"}})
    else:
        save("receipt.json", {"id":{"v1":"job1","v2":"run1","lab":"lab1"}[product], "submission":key})
    before = {f.name:f.read_bytes() for f in d.iterdir()}
    args = ["run.mjs", product, "--resume", d.name]
    for mode in ("legacy-other", "legacy-mismatch"):
        _, calls = run_kit(*args, scenario=mode)
        assert len(calls)==2 and calls[-1].endswith("/order-ownership")
        assert {f.name:f.read_bytes() for f in d.iterdir()} == before
    for suffix in ("a1","a2"):
        _, calls = run_kit(*args, scenario="legacy-ok", key="fixture-secret-"+suffix, success=True)
        assert calls[1].endswith("/order-ownership") and all(c.startswith("GET ") for c in calls)
        assert any("/download" in c for c in calls)
        assert all((d/f).read_bytes()==raw for f,raw in before.items())
        assert next(d.glob("*.png")).read_bytes() == PNG
    stamp = (d/"verified-owner.json").read_text(encoding="utf-8")
    assert json.loads(stamp)["owner"]==1 and "fixture-secret" not in stamp and key not in stamp
    _, calls = run_kit(*args, scenario="legacy-other")
    assert calls==["GET /api/access/capabilities"]
    # A conflicting owner added later must not bypass the verified snapshot.
    save("request.json", {**json.loads(before["request.json"]), "owner": 2})
    _, calls = run_kit(*args, scenario="legacy-other")
    assert calls==["GET /api/access/capabilities"]
    assert (d/"verified-owner.json").read_text(encoding="utf-8")==stamp


@pytest.mark.parametrize("empty", ["", None])
def test_v3_original_private_operation_recovers_only_completed_job(tmp_path, run_kit, empty):
    d = tmp_path / "op"
    d.mkdir()
    key = "12345678-1234-4123-a123-1234567890ab"
    base = "https://alchemy.aiself.vip"
    task = {"baseUrl":base, "projectKey":key[:-1]+"c", "jobKey":key, "jobBody":"{}", "projectBody":"{}"}
    for name, data in {
        "request.json": {"origin":base, "product":"v3", "original":{"prompt":"archived"}},
        "v3.json":task, "v3.json.project":{"key":task["projectKey"], "data":"p1"},
        "v3.json.job":{"key":key,"data":{"projectId":"p1","jobId":empty,"operationId":"op1"}},
    }.items():
        (d/name).write_text(json.dumps(data), encoding="utf-8")
    before = (d/"v3.json.job").read_bytes()
    args = ["run.mjs","v3","--resume",d.name]
    _, calls = run_kit(*args,scenario="legacy-op-conflict")
    assert len(calls)==2 and not (d/"verified-owner.json").exists()
    _, calls = run_kit(*args,scenario="legacy-op",success=True)
    assert calls[1].endswith("/order-ownership") and all(c.startswith("GET ") for c in calls)
    assert not any("planning-operations" in c for c in calls)
    assert (d/"v3.json.job").read_bytes()==before
    assert json.loads((d/"verified-owner.json").read_bytes())["taskId"]=="job1"


def test_private_folder_never_treats_unknown_business_records_as_a_claim(tmp_path, run_kit):
    d = tmp_path / "unbound"
    d.mkdir()
    for extra in ({}, {"tenantId":"t","customerId":"customer"}):
        saved = {"original":{"key":"12345678-1234-4123-a123-1234567890ab"},
                 "origin":"https://alchemy.aiself.vip","product":"v2",**extra}
        (d/"request.json").write_text(json.dumps(saved),encoding="utf-8")
        if extra:
            (d/"receipt.json").write_text(json.dumps({"id":"run1","submission":saved["original"]["key"]}),encoding="utf-8")
        _, calls = run_kit("run.mjs","v2","--resume",d.name,scenario="legacy-ok")
        assert calls == ["GET /api/access/capabilities"]
        assert not (d/"verified-owner.json").exists()


def test_delayed_v2_download_and_failed_transfer_only_read_the_original_order(tmp_path, run_kit):
    import json

    order = tmp_path / "saved order"
    order.mkdir()
    (order / "request.json").write_text(json.dumps({
        "origin": "https://alchemy.aiself.vip", "owner": 1, "product": "v2", "original": {"key": "original"},
    }), encoding="utf-8")
    receipt = order / "receipt.json"
    receipt.write_text(json.dumps({"id": "run1", "submission": "original"}), encoding="utf-8")
    saved = receipt.read_bytes()
    args = ["run.mjs", "v2", "--resume", order.name]
    expected = ["GET /api/access/capabilities", "GET /api/v2/creative/runs/run1",
                "GET /api/v2/outputs/out1/download?direct=true"]
    image = order / "image-1.png"
    message, calls = run_kit(*args, scenario="redirect")
    assert calls == expected and not image.exists()
    for field in ["v2", "download_redirect", "302", "0123456789abcdef", "run1", "out1", "--resume"]:
        assert field in message
    request = (order / "request.json").read_bytes()
    for scenario, code in [
        ("bad-png", "invalid_image"), ("bad-hash", "original_integrity_failed"),
        ("no-proof", "original_verification_missing"), ("full-disk", "file_write_failed"),
        ("short-write", "file_write_failed"),
    ]:
        message, calls = run_kit(*args, scenario=scenario)
        assert calls == expected and code in message and "--resume" in message
        assert receipt.read_bytes() == saved and (order / "request.json").read_bytes() == request
        assert sorted(p.name for p in order.iterdir()) == ["receipt.json", "request.json"]
    for _ in range(2):
        _, calls = run_kit(*args, scenario="delayed", success=True)
        assert calls == expected and image.read_bytes() == PNG
    image.write_bytes(b"local edits")
    message, calls = run_kit(*args)
    assert calls == expected and "file_conflict" in message and image.read_bytes() == b"local edits"
    assert receipt.read_bytes() == saved and len(list(order.iterdir())) == 3


@pytest.mark.parametrize("product", ["v1", "v2", "v3", "lab"])
def test_read_only_resume_never_submits_on_missing_receipt(tmp_path, run_kit, product):
    if product == "v2":
        # Simulate a missing local receipt after acceptance.
        (tmp_path / "menu.png").write_bytes(bytes.fromhex("89504e470d0a1a0a"))
        text = (tmp_path / "README.en.md").read_text(encoding="utf-8")
        line = next(s for s in text.splitlines() if s.startswith("node run.mjs v2 --generate "))
        run_kit(*shlex.split(line.replace("CASE_ID", "coffee_1"))[1:], success=True)
        (tmp_path / "order-v2/receipt.json").unlink()
    else:
        args = ["--style", "ink_1"] if product == "lab" else []
        output, _ = run_kit("run.mjs", product, "--generate", "order-" + product, "--prompt", "example", *args)
        assert "timeout" in output
    for mode in ["--resume", "--generate"]:
        _, calls = run_kit("run.mjs", product, mode, "order-" + product)
        assert all(c.startswith("GET ") for c in calls)
        assert "submissions/" in calls[-1]


@pytest.mark.parametrize("product", ["v1", "v3"])
def test_recover_missing_receipts_and_follow_original_only(tmp_path, run_kit, product):
    order = tmp_path / "recover"
    _, initial = run_kit("run.mjs", product, "--generate", order.name, "--prompt", "example")
    assert sum(call.startswith("POST ") for call in initial) == 2
    if product == "v3":
        (order / "v3.json.project").unlink()
        task = json.loads((order / "v3.json").read_text(encoding="utf-8"))
        expected = ["/project-submissions/" + task["projectKey"], "/projects/p1/job-submissions/" + task["jobKey"]]
    else:
        request = json.loads((order / "image.json").read_text(encoding="utf-8"))
        expected = ["/sessions/session1/image-submissions/" + json.loads(request["body"])["idempotency_key"]]
    for scenario in ["other-owner", "wrong-parent", "recovered"]:
        _, calls = run_kit("run.mjs", product, "--resume", order.name, scenario=scenario, success=scenario=="recovered")
        assert all(call.startswith("GET ") for call in calls)
        if scenario == "wrong-parent":
            assert all(any(call.endswith(path) for call in calls) for path in expected)
            assert not any("/jobs/job1" in call for call in calls)
    assert any("/jobs/job1" in call for call in calls)
    assert calls[-1].endswith("/outputs/out1/download")
    assert (order / ("v3.json.job" if product == "v3" else "receipt.json")).exists()


@pytest.mark.parametrize("product", ["v1","v3"])
@pytest.mark.parametrize("bound", [False, True])
@pytest.mark.parametrize("conflict", ["prompt","assets","parent"])
def test_private_mixed_folder_never_binds_or_downloads(tmp_path, run_kit, product, bound, conflict):
    folder = tmp_path / "mixed"
    folder.mkdir()
    origin = "https://alchemy.aiself.vip"
    key = "12345678-1234-4123-a123-1234567890ab"
    parent_key = key[:-1]+"c"
    original = dict(prompt="A", assetIds=["one"])
    prompt = "B" if conflict == "prompt" else "A"
    ids = ["two"] if conflict == "assets" else ["one"]
    files = {"request.json":dict(origin=origin, product=product, original=original)}
    if bound:
        files["request.json"]["owner"] = 1
    if product == "v1":
        old = " 订单/42 #? "
        if conflict == "parent":
            original["session"] = dict(path="/v1/sessions", headers={"Idempotency-Key":parent_key})
        files["image.json"] = dict(body=json.dumps(dict(prompt=prompt, asset_ids=ids,
                                                         session_id="s1", idempotency_key=old)))
        files["receipt.json"] = dict(id="job1", submission=old)
    else:
        files["v3.json"] = dict(baseUrl=origin, projectKey=parent_key, jobKey=key, owner=1,
            projectBody=json.dumps(dict(user_goal=prompt,uploaded_asset_ids=ids)),
            jobBody=json.dumps(dict(user_input=prompt,uploaded_asset_ids=ids,
                                    project_id="other" if conflict=="parent" else "p1")))
        files["v3.json.project"] = dict(key=parent_key,data="p1")
        files["v3.json.job"] = dict(key=key,data=dict(projectId="p1",jobId="job1",operationId="op1"))
    for name, value in files.items():
        (folder/name).write_text(json.dumps(value), encoding="utf-8")
    before = {p.name:p.read_bytes() for p in folder.iterdir()}
    msg,calls = run_kit("run.mjs",product,"--resume",folder.name, scenario="legacy-ok")
    assert "order_not_verified" in msg
    assert all(c=="GET /api/access/capabilities" or c.startswith("GET /v1/session-submissions/") for c in calls)
    assert {p.name:p.read_bytes() for p in folder.iterdir()} == before


def test_bound_lab_alias_keeps_original_receipt_and_rejects_wrong_variant(tmp_path, run_kit):
    key = "12345678-1234-4123-a123-1234567890ab"
    folder = tmp_path / "alias"
    folder.mkdir()
    (folder/"request.json").write_text(json.dumps(dict(product="lab", owner=1,
        origin="https://alchemy.aiself.vip", original=dict(headers={"Idempotency-Key":key}))),encoding="utf-8")
    receipt = folder/"receipt.json"
    receipt.write_text(json.dumps(dict(id="ses_lab_old",submission=key)),encoding="utf-8")
    before = receipt.read_bytes()
    for ok in (False,True):
        _, calls = run_kit("run.mjs","lab","--resume",folder.name,
                           scenario="alias-good" if ok else "alias-bad", success=ok)
        assert calls[:2] == ["GET /api/access/capabilities","GET /api/lab/rare-style-explorer/sessions/lab_old"]
        assert len(calls)==2+int(ok) and receipt.read_bytes()==before


def test_v3_pending_receipt_survives_disconnect_and_old_job_files(tmp_path, run_kit):
    output, calls = run_kit("run.mjs", "v3", "--generate", "order", "--prompt", "example", scenario="pending")
    assert "timeout" in output
    assert [c for c in calls if c.startswith("POST ")] == [
        "POST /api/v3/creative-agent/projects", "POST /api/v3/creative-agent/projects/p1/jobs",
    ]
    path = tmp_path / "order/v3.json.job"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    assert receipt["data"] == {"projectId": "p1", "operationId": "op1"}
    for extra, valid in [
        ({}, True), ({"jobId": ""}, True), ({"jobId": None}, True),
        ({"jobId": "", "operationId": ""}, False), ({"jobId": " "}, False),
        ({"jobId": "", "projectId": "other"}, False),
    ]:
        saved = {**receipt, "data": {**receipt["data"], **extra}}
        path.write_text(json.dumps(saved), encoding="utf-8")
        before = path.read_bytes()
        _, reads = run_kit("run.mjs", "v3", "--resume", "order", success=valid)
        assert all(c.startswith("GET ") for c in reads)
        assert any(c.endswith("/planning-operations/op1") for c in reads) == valid
        assert any(c.endswith("/jobs/job1/export") for c in reads) == valid
        assert path.read_bytes() == before


def test_legacy_v1_resume_preserves_the_exact_body_key(tmp_path, run_kit):
    order = tmp_path / "recover"
    run_kit("run.mjs", "v1", "--generate", order.name, "--prompt", "example")
    path = order / "image.json"
    request = json.loads(path.read_text(encoding="utf-8"))
    key = " Order: 订单 /" + "A"*300 + "  "
    request["body"] = json.dumps({**json.loads(request["body"]), "idempotency_key":key})
    path.write_text(json.dumps(request), encoding="utf-8")
    _, calls = run_kit("run.mjs", "v1", "--resume", order.name, scenario="recovered", success=True)
    assert calls[1].startswith("GET /v1/session-submissions/")
    assert calls == ["GET /api/access/capabilities", calls[1], "GET /v1/sessions/session1/image-submissions",
                     "GET /v1/image/jobs/job1", "GET /v1/outputs/out1/download"]
    assert json.loads((order / "receipt.json").read_text(encoding="utf-8"))["submission"] == key


def test_retrieve_session_without_original_v1_image_never_starts_a_job(tmp_path, run_kit):
    run_kit("run.mjs", "v1", "--generate", "order", "--prompt", "example")
    (tmp_path / "order/image.json").unlink()
    output, calls = run_kit("run.mjs", "v1", "--resume", "order", scenario="recovered")
    assert "session1" in output and "image.json" in output
    assert len(calls) == 2 and calls[-1].startswith("GET /v1/session-submissions/")
