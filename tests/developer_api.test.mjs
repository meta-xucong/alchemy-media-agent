import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { readFile, mkdtemp, writeFile, unlink, rmdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import { originalResponse, png } from "./original_fixture.mjs";

const base = "https://ui.test", key = "alk_live_privateExample";
import { loadGuideExample as example, alchemyJson, apiGenerationExample } from "../scripts/developer_api_examples.mjs";
const v2 = await example("v2-api-submit-example"), mixed = await example("v1-lab-api-submit-example");
const original = globalThis.fetch;
afterEach(() => { globalThis.fetch = original; });
const uuid = "abcdef1234567890abcdef1234567890";
const json = body => Response.json(body);
function recordDelays(t) {
  const delays = [];
  t.mock.method(globalThis, "setTimeout", (fn, ms) => { delays.push(ms); queueMicrotask(fn); });
  return delays;
}

for (const loss of ["accepted", "lost", "504"]) {
  test("V2 direct follows only the original ID through 120s and 401s: " + loss, async t => {
    const task = v2.prepareV2Task(null, "offline fixture");
    const id = "run_3a5ff3e9f1c9", path = "/api/v2/creative/runs";
    const seen = [], start = Date.now();
    let elapsed = 0, disconnected = false;
    t.mock.method(Date, "now", () => start + elapsed);
    t.mock.method(globalThis, "setTimeout", (fn, ms) => { elapsed += ms; queueMicrotask(fn); });
    globalThis.fetch = async (url, opts) => {
      seen.push(opts.method + " " + url.pathname);
      if (opts.method === "POST") {
        assert.equal(url.pathname, path);
        assert.equal(opts.body, task.body);
        assert.equal(opts.headers["Idempotency-Key"], task.key);
        if (loss === "lost") throw new TypeError("offline");
        if (loss === "504") {
          elapsed = 120687;
          return Response.json({detail:{code:"v2_proxy_timeout"}}, {status:504});
        }
        return Response.json({run_id:id, status:"queued"}, {status:202});
      }
      if (url.pathname === "/api/v2/creative/submissions/" + task.key) return json({run_id:id});
      assert.equal(url.pathname, path + "/" + id);
      assert.equal(url.search, "?view=compact");
      if (elapsed >= 120000 && !disconnected) {
        disconnected = true;
        throw new TypeError("connection reset");
      }
      if (elapsed < 401000) return json({run_id:id, status:elapsed < 142000 ? "composing_prompt" : "generating"});
      return json({run_id:id, status:"completed",generation_jobs:[{status:"completed", outputs:[{url:"/api/v2/outputs/original/download"}]}]});
    };
    const runId = await v2.submitV2Task(base, key, task, {direct:true});
    assert.equal(runId, id);
    const result = await v2.waitV2Task(base, key, runId);
    assert.equal(result.generation_jobs[0].outputs[0].url, "/api/v2/outputs/original/download");
    assert.equal(disconnected, true);
    assert.deepEqual(seen.filter(s => s.startsWith("POST ")), ["POST " + path]);
    assert.equal(seen.filter(s => s.includes("/submissions/")).length, loss === "accepted" ? 0 : 1);
  });
}

test("V2 lost status reads recover the same run and stop at the actual delivery failure", async t => {
  const id = "run_123456789abc", seen = [];
  t.mock.method(globalThis, "setTimeout", fn => queueMicrotask(fn));
  globalThis.fetch = async (url, options) => {
    seen.push(options.method + " " + url.pathname + url.search);
    if (seen.length === 1) return json({ run_id: id, status: "generating" });
    if (seen.length < 4) throw new TypeError("Failed to fetch");
    return json({
      run_id: id, status: "failed", failure_code: "bridge_canvas_mismatch",
      diagnostic: { task_id: id, code: "bridge_canvas_mismatch", stage: "delivery",
        action: "check_original", message: "The image did not match the requested aspect ratio." },
    });
  };
  await assert.rejects(v2.waitV2Task(base, key, id), error => {
    assert.equal(error.diagnostic.code, "bridge_canvas_mismatch");
    assert.equal(error.diagnostic.stage, "delivery");
    assert.equal(error.result.run_id, id);
    assert.match(error.message, /aspect ratio/);
    return true;
  });
  assert.deepEqual(seen, Array(4).fill("GET /api/v2/creative/runs/" + id + "?view=compact"));
});

test("V2 direct does not turn conflicting, wrong or unconfirmed receipts into a new task", async () => {
  const task = v2.prepareV2Task(null, "offline");
  let calls = 0;
  globalThis.fetch = async () => { calls++; return Response.json({detail:"conflict"}, {status:409}); };
  await assert.rejects(v2.submitV2Task(base, key, task, {direct:true}), e => e.diagnostic.http_status === 409);
  assert.equal(calls, 1);
  for (const value of [{run_id:"wrong",status:"generating"},{run_id:"original",status:"pending_confirmation"}]) {
    globalThis.fetch = async () => { calls++; return json(value); };
    await assert.rejects(v2.waitV2Task(base, key, "original"));
  }
  assert.equal(calls, 3);
});

for (const [code, reply, status] of [
  ["html_response", () => new Response("<html>" + key, { status: 502 }), 502],
  ["empty_response", () => new Response(""), 200],
  ["invalid_json", () => new Response('{"run_'), 200],
  ["timeout", () => { throw new DOMException(key, "TimeoutError"); }, null],
  ["network_error", () => { throw new Error(key); }, null],
  ["body_interrupted", () => ({ status: 202, headers: new Headers(), text: () => { throw new Error(key); } }), 202],
  ["invalid_schema", () => json({ status: "ok" }), 200],
  ["http_error", () => Response.json({ detail: "Idempotency-Key must be a UUIDv4. " + key }, { status: 422 }), 422],
  ["task_failed", () => json({ status: "failed", next_actions: [key] }), 200],
  ["provider_timeout", () => json({ diagnostic: { code: "provider_timeout", message: "Timeout", request_id: uuid },
    status: "failed", outputs: ["retained"] }), 200],
]) {
  test("copied V2 submit " + code + " is diagnostic and never auto-reposts", async t => {
    const delays = recordDelays(t);
    const task = v2.prepareV2Task("case", "sample"), attempts = [];
    globalThis.fetch = async (url, options) => { attempts.push(options.method+" "+url.pathname); return reply(); };
    await assert.rejects(v2.submitV2Task(base, key, task), error => {
      assert.equal(error.diagnostic.code, code);
      assert.equal(error.diagnostic.http_status, status);
      assert(!error.message.includes(key));
      if (code === "provider_timeout") assert.deepEqual(error.result.outputs, ["retained"]);
      return true;
    });
    const lost = ["html_response","empty_response","invalid_json","timeout","network_error","body_interrupted"].includes(code);
    assert.deepEqual(attempts, ["POST /api/v2/creative/runs/async",
      ...Array(lost ? 9 : 0).fill("GET /api/v2/creative/submissions/" + task.key)]);
    assert.equal(delays.length, lost ? 8 : 0);
  });
}

test("display field constraints and request reference, reject foreign origins", async () => {
  globalThis.fetch = () => Response.json({ diagnostic: { stage: "validation", code: "request_validation_error",
    message: "Invalid", fields: [{ path: "body.assets[0].note", reason: "max 80" }], hint: "Edit the note" }},
    { status: 422, headers: { "X-Request-ID": uuid } });
  await assert.rejects(alchemyJson(base, key, "/example"), e => {
    for (const s of [uuid, "max 80", "body.assets[0].note", "422", "Edit the note"]) assert(e.message.includes(s));
    return true;
  });
  await assert.rejects(alchemyJson(base, key, "//external.invalid/test"), /HTTPS/);
});

test("V2 lost response, lookup and compact read use one POST with the saved body", async () => {
  const task = v2.prepareV2Task("case_a", "sample");
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push(options.method + " " + url.pathname + url.search);
    if (options.method === "POST") {
      assert.equal(options.headers["Idempotency-Key"], task.key);
      assert.equal(options.body, task.body);
      throw new Error("lost acknowledgement");
    }
    return json({ run_id: "r_a", status: "completed", generation_jobs: [{ outputs: [{ url: "/api/v2/outputs/out_a/download" }] }] });
  };
  const run = await v2.submitV2Task(base, key, task);
  assert.equal((await v2.readV2Task(base, key, run)).run_id, run);
  assert.deepEqual(calls, ["POST /api/v2/creative/runs/async","GET /api/v2/creative/submissions/" + task.key,
    "GET /api/v2/creative/runs/r_a?view=compact"]);
});

const output = "/api/v2/outputs/out_a/download";
const download = path => v2.downloadV2Original(base, key, path, "run_a");

test("copied V2 download works with historical, full and compact URLs without following redirects", async () => {
  const requests = [];
  globalThis.fetch = (url, options) => {
    requests.push([options.method, options.redirect, url.href]);
    assert.equal(options.headers.Authorization, "Bearer " + key);
    assert.equal(options.headers["X-Alchemy-Verify-Original"], "1");
    return originalResponse();
  };
  for (const path of [output, base + output + "?direct=true", output + "?direct=false&direct=0#old"]) {
    const { data, ext } = await download(path);
    assert.deepEqual(data, png);
    assert.equal(ext, "png");
  }
  assert.deepEqual(requests, Array(3).fill(["GET", "manual", base + output + "?direct=true"]));
  for (const path of ["", null, "https://other.invalid" + output, "//bad.invalid" + output, "https://user@ui.test" + output,
    "http://ui.test" + output, "https://[bad", "/v1/outputs/out_a/download", output + "/more"]) {
    await assert.rejects(download(path), e => e.diagnostic?.code === "invalid_download_url");
  }
  assert.equal(requests.length, 3);
});

test("copied original download preserves the native JPEG and WebP bytes", async () => {
  for (const [path, mime, ext] of [
    ["mobile_static/showcase/city-poster.jpg", "image/jpeg", "jpg"],
    ["static/alchemy-logo/00.webp", "image/webp", "webp"],
  ]) {
    const bytes = await readFile(new URL("../src_skeleton/app/" + path, import.meta.url));
    globalThis.fetch = () => originalResponse(bytes, {"Content-Type":mime});
    assert.deepEqual(await download(output), { data:bytes, ext });
    globalThis.fetch = () => originalResponse(bytes.subarray(0, -3), {"Content-Type":mime});
    await assert.rejects(download(output), e => e.diagnostic?.code === "invalid_image");
  }
});

const errorHeaders = {"X-Request-ID":uuid, "Retry-After":"12"};
for (const [code, reply, status] of [
  ["download_redirect", () => new Response(null, { status:302, headers:{...errorHeaders, Location:"https://media.invalid/?s="+key} }), 302],
  ["v2_download_redirect", () => Response.json({diagnostic:{code:"v2_download_redirect",message:key,hint:key}}, {status:502,headers:errorHeaders}), 502],
  ["output_not_found", () => Response.json({detail:{error_code:"output_not_found", message:key}}, {status:404, headers:errorHeaders}),404],
  ["http_error", () => Response.json({diagnostic:{code:key}}, {status:429, headers:errorHeaders}),429],
  ["http_error", () => new Response(key, {status:403, headers:errorHeaders}),403],
  ["html_response", () => new Response("<html>"+key, {status:502, headers:errorHeaders}),502],
  ["timeout", () => { throw new DOMException(key, "TimeoutError"); }, null],
  ["network_error", () => { throw Object.assign(new Error(key), { diagnostic:{ message:key } }); }, null],
  ["body_interrupted", () => ({ status:200, headers:new Headers(errorHeaders), arrayBuffer: () => {throw new Error(key);} }),200],
  ["body_interrupted", () => new Response(png, {headers:{...errorHeaders,"Content-Length":"12345"}}),200],
  ["empty_response", () => new Response(null, {headers:errorHeaders}),200],
  ["invalid_image", () => new Response(key, {headers:errorHeaders}),200],
  ["invalid_image", () => originalResponse(png.subarray(0,8), errorHeaders),200],
  ["body_interrupted", () => originalResponse(png, {...errorHeaders, "Content-Range":"bytes 0-67/100"}),200],
  ["original_verification_missing", () => new Response(png, {headers:errorHeaders}),200],
  ["original_integrity_failed", () => originalResponse(png, {...errorHeaders, "X-Alchemy-Original-Bytes":"69"}),200],
  ["original_integrity_failed", () => originalResponse(png, {...errorHeaders, "X-Alchemy-Original-SHA256":"0".repeat(64)}),200],
  ["original_image_invalid", () => Response.json({diagnostic:{code:"original_image_invalid", message:key}}, {status:502,headers:errorHeaders}),502],
]) {
  test("original download " + status + " " + code + " retries only transient GETs", async t => {
    const delays = recordDelays(t);
    const attempts = [];
    globalThis.fetch = (url, options) => { attempts.push(options.method); return reply(); };
    await assert.rejects(download(output), error => {
      const d = error.diagnostic;
      assert.equal(d.stage, "download");
      assert.equal(d.product, "v2");
      assert.equal(d.code, code);
      assert.equal(d.http_status, status);
      assert.equal(d.task_id, "run_a");
      assert.equal(d.output_id, "out_a");
      if (status) {
        assert.equal(d.request_id, uuid);
        assert.equal(d.retry_after_seconds, 12);
        assert(error.message.includes(uuid));
      }
      for (const item of [code,"run_a","out_a","--resume"]) assert(error.message.includes(item));
      assert(!/alk_live_|media\.invalid/.test(error.message + JSON.stringify(d)));
      return true;
    });
    const retry = status === 429 || ["html_response","timeout","network_error","body_interrupted","empty_response"].includes(code);
    assert.deepEqual(attempts, Array(retry ? 9 : 1).fill("GET"));
    if (retry && status) assert.deepEqual(delays, Array(8).fill(12000));
  });
}

test("an incomplete saved order cannot start an untracked generation", async () => {
  let attempts = 0;
  globalThis.fetch = async () => { attempts++; return json({id: "unexpected"}); };
  const run = v2.prepareV2Task(null, "sample");
  const session = mixed.prepareV1Session("project");
  const image = mixed.prepareV1Image("session", "sample");
  const lab = mixed.prepareLabSession("idea", "style");
  await assert.rejects(v2.submitV2Task(base, key, {...run, key: undefined}), /Idempotency-Key/);
  for (const task of [session, lab]) {
    await assert.rejects(mixed.submitSavedTask(base, key, {...task, headers: {}}), /Idempotency-Key/);
  }
  await assert.rejects(mixed.submitSavedTask(base, key, {...image, body: "{}"}), /idempotency_key/);
  assert.equal(attempts, 0);
});

test("a mismatched V1 session or malformed Lab variants stop without another read or write", async () => {
  const seen = [];
  globalThis.fetch = async (url, options) => {
    seen.push(options.method);
    return url.pathname.startsWith("/v1/") ? json({id:"job", session_id:"another"})
      : json({session:{id:"lab", status:"running", variants:{}}});
  };
  const mismatch = e => e.diagnostic?.code === "invalid_schema";
  await assert.rejects(mixed.submitSavedTask(base,key,mixed.prepareV1Image("original","sample")), mismatch);
  await assert.rejects(mixed.recoverLabTask(base,key,mixed.prepareLabSession("idea","style")), mismatch);
  assert.deepEqual(seen, ["POST", "GET"]);
});

test("an explicit fix_request instruction wins over a gateway status", async t => {
  const delays = recordDelays(t);
  globalThis.fetch = async () => Response.json({diagnostic:{
    code:"source_image_required", message:"Missing original", action:"fix_request",
  }},{status:503});
  await assert.rejects(v2.readV2Task(base,key,"original"), e => e.diagnostic?.code === "source_image_required");
  assert.deepEqual(delays, []);
});

test("V1 and Lab use distinct durable keys and Lab recovery is read-only", async () => {
  const session = mixed.prepareV1Session("p1"), lab = mixed.prepareLabSession("idea", "style");
  const steps = [];
  globalThis.fetch = (url, options) => {
    steps.push(options.method);
    if (url.pathname.includes("/submissions/")) assert(url.pathname.endsWith(lab.headers["Idempotency-Key"]));
    return json(url.pathname.startsWith("/v1/") ? { id: "a" } : { session: { id: "b" } });
  };
  const created = await mixed.submitSavedTask(base, key, session);
  const image = mixed.prepareV1Image(created.id, "prompt");
  assert.notEqual(JSON.parse(image.body).idempotency_key, session.headers["Idempotency-Key"]);
  await mixed.submitSavedTask(base, key, image);
  await mixed.submitSavedTask(base, key, lab);
  await mixed.recoverLabTask(base, key, lab);
  assert.deepEqual(steps, ["POST","POST","POST","GET"]);
});

test("V3 copied example reopened after interruption follows saved operation only", async t => {
  recordDelays(t);
  const dir = await mkdtemp(join(tmpdir(), "alchemy-example-"));
  const script = join(dir, "example.mjs"), task = join(dir, "saved.json");
  const source = apiGenerationExample(base);
  const calls = [];
  let offline = true;
  try {
    assert(!source.includes(key));
    await writeFile(script, source, { flag: "wx" });
    globalThis.fetch = async (url, options) => {
      const path = url.pathname;
      calls.push([options.method, path]);
      if (path.endsWith("/capabilities")) return json({ user_id: 101, surfaces: ["v3"] });
      if (path.endsWith("/projects")) return json({ project: { project_id: "p1" } });
      if (path.endsWith("/p1/jobs")) return json({ status: "planning", job_id: "",
        metadata: { current_operation: { operation_id: "op1", state: "planning" }}});
      if (path.endsWith("/p1/planning-operations/op1")) {
        if (offline) throw new Error("disconnected");
        return json({ job_id: "j1", terminal: true });
      }
      if (path.includes("/job-submissions/")) return json({ project_id: "p1", operation_id: "op1", job_id: "j1" });
      if (path.endsWith("/jobs/j1")) return json({ job_id: "j1", status: "generated" });
      if (path.endsWith("/jobs/j1/export")) return json({ manifest: { generated_assets: [{ download_url: "/api/v3/creative-agent/outputs/o1/download" }] } });
      if (path.endsWith("/outputs/o1/download")) {
        assert.equal(options.redirect, "manual");
        assert.equal(options.headers.Authorization, "Bearer " + key);
        return originalResponse();
      }
      throw new Error("Unexpected path");
    };
    const { runV3, saveImages } = await import(pathToFileURL(script).href);
    assert.deepEqual(calls, []);
    const run = mode => runV3({ mode, taskFile: task, apiKey: key });
    await assert.rejects(run(), /explicitly/);
    await assert.rejects(saveImages(base, key, ["https://other.invalid/v1/outputs/x/download"], task), /invalid_download_url/);
    assert.deepEqual(calls, []);
    await assert.rejects(run("--generate"), /network_error/);
    offline = false;
    const files = await run("--resume");
    assert.deepEqual(files, [task + ".image-1.png"]);
    assert.equal(calls.filter(([verb]) => verb === "POST").length, 2);
    assert.equal(calls.filter(([,p]) => p.endsWith("/p1/jobs")).length, 1);
    assert(!calls.some(([,p]) => p.endsWith("/projects/p1")));
    assert(!(await readFile(task, "utf8")).includes(key));
  } finally {
    for (const f of [script, task, task + ".project", task + ".job", task + ".image-1.png"]) {
      await unlink(f).catch(e => { if (e.code !== "ENOENT") throw e; });
    }
    await rmdir(dir);
  }
});

test("a truncated final read identifies the original task without another POST", async t => {
  const delays = recordDelays(t);
  let reads = 0;
  globalThis.fetch = (url, opts) => {
    assert.equal(opts.method, "GET");
    reads++;
    return new Response('{"status":', { headers: { "X-Request-ID": uuid } });
  };
  await assert.rejects(v2.readV2Task(base, key, "run_a"), error => {
    assert.equal(error.diagnostic.code, "invalid_json");
    assert.equal(error.diagnostic.action, "retry_read");
    assert.equal(error.diagnostic.task_id, "run_a");
    assert.equal(error.diagnostic.request_id, uuid);
    assert.equal(error.diagnostic.bytes, 10);
    return true;
  });
  assert.equal(reads, 9);
  const backoff = [250,500,1000,2000,4000,8000,8000,8000];
  assert.equal(delays.length, backoff.length);
  delays.forEach((ms,i) => assert.ok(ms >= backoff[i] && ms <= backoff[i] * 1.2));
});
