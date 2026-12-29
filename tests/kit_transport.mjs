// Offline only. Preload before importing the unmodified files extracted from the public ZIP.
// This transport stays in the test suite, separate from the demo supplied to customers.
import assert from "node:assert/strict";
import { appendFileSync } from "node:fs";
import fs from "node:fs/promises";
import { syncBuiltinESMExports } from "node:module";
import { Socket } from "node:net";
import { originalResponse, png } from "./original_fixture.mjs";

const scenario = process.env.KIT_SCENARIO || "";
process.env.ALCHEMY_TRANSPORT = "fetch";
Socket.prototype.connect = () => assert.fail("test must never open a network connection");
const reply = (data, status = 200) => new Response(JSON.stringify(data), { status });
const root = "/api/v2/uploads/asset1";
if (["full-disk", "short-write"].includes(scenario)) {
  const open = fs.open;
  fs.open = async (...args) => {
    const handle = await open(...args);
    if (String(args[0]).endsWith(".part")) {
      const write = handle.writeFile.bind(handle);
      handle.writeFile = async data => {
        await write(data.subarray(0, 8));
        if (scenario === "full-disk") throw Object.assign(new Error("disk full"), {code:"ENOSPC"});
      };
    }
    return handle;
  };
  syncBuiltinESMExports();
}
const products = ["v1", "v2", "v3", "lab"];
const interrupted = new Set();
{
  // No real sleeping or network. Fail a stuck poll instead of hiding a loop.
  let waits = 0;
  globalThis.setTimeout = fn => {
    assert(++waits < 45);
    queueMicrotask(fn);
  };
}
globalThis.fetch = async (uri, opts) => {
  const url = new URL(uri);
  const route = opts.method + " " + url.pathname;
  if (process.argv.includes("--resume") && route === "GET /v1/image/jobs/job1")
    assert.equal(url.search, "?read_only=true");
  if (route === "GET /v1/sessions/session1/image-submissions") {
    assert.equal(Buffer.from(opts.headers["X-Alchemy-Image-Key"], "base64url").toString(), " Order: 订单 /" + "A".repeat(300) + "  ");
  } else assert.equal(opts.headers["X-Alchemy-Image-Key"], undefined);
  const download = url.pathname.endsWith("/download");
  appendFileSync("calls.log", route + (download ? url.search : "") + "\n");
  assert.equal(url.origin, "https://alchemy.aiself.vip");
  // Every read, including the download, must use the credential of this process.
  assert.equal(opts.headers.Authorization, "Bearer " + process.env.ALCHEMY_API_KEY);
  assert.equal(opts.redirect, download ? "manual" : "error");
  if (scenario.startsWith("alias-")) {
    assert.equal(opts.method,"GET");
    if (url.pathname === "/api/access/capabilities") return reply({user_id:1,surfaces:products});
    if (download) return originalResponse();
    assert(route.endsWith("/sessions/lab_old"));
    return reply({session:{id:"lab_old",status:"completed",variants:[{
      id:"one",session_id:scenario==="alias-good"?"ses_lab_old":"ses_lab_other",
      status:"succeeded",asset:{output_id:"out1"}}]},board:{session_id:"ses_lab_old",groups:[]}});
  }
  if (scenario.startsWith("legacy-")) {
    assert.equal(opts.method, "GET");
    if (route.startsWith("GET /v1/session-submissions/")) return reply({session_id:"other"});
    if (route.startsWith("GET /api/v3/creative-agent/project-submissions/")) return reply({project_id:"p1"});
    if (route === "GET /api/access/capabilities")
      return reply({ user_id: scenario === "legacy-other" ? 2 : 1, surfaces:products });
    if (url.pathname.endsWith("/order-ownership")) {
      const product = products.find(p => url.pathname.startsWith(p === "v1" ? "/v1/" : "/api/" + p + "/"));
      const proof = Object.fromEntries(url.searchParams);
      assert.equal(proof.proof, "key");
      assert.equal(opts.headers["X-Alchemy-Order-Key"], product === "v1"
        ? Buffer.from(" 订单/42 #? ").toString("base64url") : "12345678-1234-4123-a123-1234567890ab");
      if (scenario === "legacy-other") return reply({detail:{code:"order_not_verified"}},404);
      if (scenario.startsWith("legacy-op")) {
        assert.equal(proof.task_id, undefined);
        assert.equal(proof.operation_id, "op1");
        proof.task_id = "job1";
        if (scenario === "legacy-op-conflict") proof.operation_id = "other";
      }
      if (scenario === "legacy-mismatch") proof.task_id = "unrelated";
      return reply({ verified:true, product, ...proof });
    }
  }
  if (scenario.startsWith("p1-") || scenario.startsWith("legacy-")) {
    const kind = scenario.slice(3);
    const clash = kind === "clash", flaky = kind === "flaky";
    const body = opts.body && JSON.parse(opts.body);
    if (flaky && opts.method === "GET" && !interrupted.has(route)) {
      interrupted.add(route);
      throw new TypeError("Failed to fetch");
    }
    if (download) return originalResponse();
    if (route === "POST /v1/sessions") return reply({id:"s1"});
    if (route === "POST /api/v3/creative-agent/projects") return reply({project:{project_id:"p1"}});
    const v3 = "/api/v3/creative-agent";
    const lab = "/api/lab/rare-style-explorer";
    if (opts.method === "POST") {
      if (kind === "options") {
        const params = body.output || body.metadata || body;
        assert.equal(params.count ?? params.target_count ?? params.requested_image_count, 2);
        assert(["3:4","1152x1536"].includes(params.aspect_ratio || params.size || params.requested_image_size));
        if (body.metadata) assert.deepEqual(body.auto_generate.metadata,body.metadata);
      }
      if (flaky) throw new DOMException("lost acknowledgement", "TimeoutError");
      if (route === "POST /v1/image/jobs") return reply({id:"job1"});
      if (route.startsWith("POST /api/v2/creative/runs")) return reply({run_id:"run1"});
      if (route === "POST " + lab + "/sessions") return reply({session:{id:"lab1",status:"running"}});
      if (route.endsWith("/jobs")) return reply({job_id:"job1",metadata:{current_operation:{operation_id:"op1"}}});
      assert.fail("Unexpected write");
    }
    if (route.startsWith("GET /v1/session-submissions/")) return reply({session_id:"s1"});
    if (route.includes("/image-submissions/")) return reply({session_id:"s1",job_id:"job1"});
    if (route.includes("/job-submissions/")) return reply({operation_id:"op1",project_id:"p1"});
    if (route.includes("/creative/submissions/")) return reply({run_id:"run1"});
    if (route.includes("/rare-style-explorer/submissions/")) return reply({session:{id:"lab1"}});
    if (route === "GET /v1/image/jobs/job1")
      return reply({id:"job1",session_id:"s1",status:"ready",outputs:[
        {id:"out1",job_id:"job1",url:"/v1/outputs/out1/download"},
        {id:kind==="output"?"other":"out2",job_id:clash?"other":"job1",url:"/v1/outputs/out2/download"}]});
    if (route.endsWith("/creative/runs/run1")) return reply({run_id:"run1",status:"completed",generation_jobs:[
      {job_id:"j1",run_id:"run1",status:"completed",outputs:[{url:"/api/v2/outputs/out1/download"}]},
      {job_id:"j2",run_id:clash?"other":"run1",status:kind==="early"?"running":"completed",
       outputs:[{job_id:kind==="child"?"other":"j2",output_id:kind==="output"?"other":"out2",url:"/api/v2/outputs/out2/download"}]}]});
    if (route.endsWith("/sessions/lab1")) return reply({session:{id:"lab1",status:"completed",variants:[
      {id:"one",session_id:clash?"other":"lab1",status:"succeeded",asset:{output_id:"out1",url:"/v1/outputs/out1/download"}}]},
      board:{session_id:"lab1",groups:[{cards:[{variant_id:"one",image_url:"/v1/outputs/"+(kind==="output"?"other":"out1")+"/download"}]}]}});
    if (route.endsWith("/planning-operations/op1")) return reply({operation_id:"op1",job_id:"job1"});
    if (route === "GET "+v3+"/jobs/job1") {
      assert.equal(url.search, "?read_only=true&view=compact");
      return reply({job_id:"job1",status:"generated",metadata:{current_operation:{operation_id:clash?"other":"op1"}}});
    }
    if (route.endsWith("/jobs/job1/export")) return reply({manifest:{generated_assets:[
      {output_id:kind==="output"?"other":"out1",download_url:v3+"/outputs/out1/download"}]}});
  }
  if (route === "GET /api/access/capabilities")
    return reply({ user_id: scenario === "other-owner" ? 7 : 1, surfaces: scenario === "denied" ? [] : products });
  if (route === "POST /api/v2/prompt-cases/search")
    return reply({ cases: [{case_id:"coffee_1", title:"Coffee"}], has_more:false });
  if (route === "GET /api/lab/rare-style-explorer/styles")
    return reply({ styles: [{id:"ink_1", display_name:"Ink"}] });
  if (route === "POST /api/v2/uploads") return reply({asset_id:"asset1",
    upload_url: scenario === "rejected" ? "" : scenario === "foreign" ? "https://foreign.invalid" + root + "/content"
      : scenario === "wrong-ticket" ? "/api/v2/uploads/asset2/content" : root + "/content"
  });
  if (route === "PUT " + root + "/content") return reply({asset_id:"asset1", status:"stored"});
  if (route === "POST " + root + "/complete") return reply({asset_id:"asset1", status:"ready"});
  if (route === "GET " + root) return reply({
    asset_id: scenario === "wrong-id" ? "asset2" : "asset1", status: scenario === "unready" ? "stored" : "ready"
  });
  if (scenario === "held" || scenario === "held-wrong-parent") {
    if (route.startsWith("GET /v1/session-submissions/")) {
      const {original} = JSON.parse(await fs.readFile("order/request.json", "utf8"));
      assert.equal(route, "GET /v1/session-submissions/" + original.session.headers["Idempotency-Key"]);
      return reply({session_id:scenario === "held" ? "session1" : "other"});
    }
    const padding = "x".repeat(1_100_000);
    const error = {detail:{state:"billing_finalization_paused"}};
    if (["POST /v1/image/jobs","GET /v1/image/jobs/job1"].includes(route))
      return reply({id:"job1",status:"generating",error,padding});
    if (["POST /api/v2/creative/runs/async","GET /api/v2/creative/runs/run1"].includes(route))
      return reply({run_id:"run1",status:"failed",generation_jobs:[{job_id:"j1",status:"failed",error}],padding});
    if (route.includes("/rare-style-explorer/sessions"))
      return reply({session:{id:"lab1",status:"running",variants:[
        {status:"succeeded",asset:{output_id:"out1",url:"/api/lab/outputs/out1/download"}},
        {status:"running",error,provider_metadata:{job_id:"j1"}}]},padding});
    if (route === "GET /api/lab/outputs/out1/download") return originalResponse();
    if (route === "POST /api/v3/creative-agent/projects/p1/jobs") return reply({job_id:"job1"});
    if (route === "GET /api/v3/creative-agent/jobs/job1")
      return reply({job_id:"job1",status:"generated",metadata:{image_billing:{status:"pending",resume_required:true}},padding});
  }
  if (route === "POST /api/v2/creative/runs") {
    const saved = JSON.parse(await fs.readFile("order-direct/request.json", "utf8")).original;
    assert.equal(saved.key, opts.headers["Idempotency-Key"]);
    assert.equal(saved.body, opts.body);
    if (scenario === "direct-loss") throw new TypeError("Connection interrupted");
    return reply({run_id:"run1", status:"queued"}, 202);
  }
  if (scenario === "direct-loss" && route.startsWith("GET /api/v2/creative/submissions/")) {
    const saved = JSON.parse(await fs.readFile("order-direct/request.json", "utf8")).original;
    assert.equal(route, "GET /api/v2/creative/submissions/" + saved.key);
    return reply({run_id:"run1"});
  }
  if (route === "POST /api/v2/creative/runs/async") {
    const input = JSON.parse(opts.body);
    assert.deepEqual(input.assets, [{
      asset_id:"asset1", role:"subject_reference", reference_mode:"extract_content", notes:"Keep all names and prices"
    }]);
    assert.equal(input.template_case_id, "coffee_1");
    return reply({run_id:"run1"});
  }
  if (route === "GET /api/v2/creative/runs/run1") {
    assert.equal(url.searchParams.get("view"), "compact");
    const path = "/api/v2/outputs/out1/download";
    const output = scenario === "wrong-product" ? "/v1/outputs/out1/download" : path;
    const outputs = [{ output_id:"out1", url:output }];
    if (scenario === "delayed") outputs.push({ url:path+"?direct=false&direct=true" });
    return reply({run_id:"run1", status:"completed", generation_jobs:[{outputs}]});
  }
  if (route === "GET /api/v2/outputs/out1/download") {
    if (url.search !== "?direct=true" || scenario === "redirect") {
      return new Response(null, { status:302, headers:{
        Location:"https://media.invalid/fixture-secret", "X-Request-ID":"0123456789abcdef",
      } });
    }
    if (scenario === "bad-png") return originalResponse(png.subarray(0, 8));
    if (scenario === "bad-hash") return originalResponse(png, {"X-Alchemy-Original-SHA256": "a".repeat(64)});
    if (scenario === "no-proof") return new Response(png);
    return originalResponse();
  }
  if (scenario.startsWith("lab-")) {
    const receipt = route.startsWith("GET /api/lab/rare-style-explorer/submissions/");
    const post = route === "POST /api/lab/rare-style-explorer/sessions";
    if (post && scenario !== "lab-direct") throw new DOMException("lost", "TimeoutError");
    if (post || receipt || route === "GET /api/lab/rare-style-explorer/sessions/lab1") {
      const pending = scenario === "lab-late" && receipt;
      const status = pending ? "running" : "partial_success";
      return reply({
        session:{id:"lab1", status, variants:[
          {id:"one",status:"failed",error:{code:"provider_timeout",message:"private-prompt"}},
          pending ? {id:"two",status:"running"} : {id:"two",status:"succeeded",asset:{output_id:"good"}}]},
        board:{session_id:"lab1", status, groups:[]},
        diagnostic:{code:pending?"task_failed":"task_partial",message:"Check delivery"}
      });
    }
    if (route === "GET /api/lab/outputs/good/download") return originalResponse();
  }
  if (route.startsWith("GET /api/v2/creative/submissions/") ||
      route.startsWith("GET /api/lab/rare-style-explorer/submissions/")) return reply({}, 404);
  const v3 = "/api/v3/creative-agent";
  if (scenario === "pending" && route === "POST " + v3 + "/projects/p1/jobs")
    return reply({job_id:"", status:"planning", metadata:{current_operation:{state:"planning", operation_id:"op1"}}});
  if (scenario === "pending" && route === "GET " + v3 + "/projects/p1/planning-operations/op1")
    throw new DOMException("lost planning read", "TimeoutError");
  if (scenario?.startsWith("chain-")) {
    const mode = scenario.slice(6);
    if (route === "POST " + v3 + "/projects/p1/jobs")
      return reply({metadata:{current_operation:{operation_id:"op1"}}});
    if (route === "GET " + v3 + "/projects/p1/planning-operations/op1")
      return reply({operation_id:mode === "wrong-op" ? "other" : ["missing-op","legacy"].includes(mode) ? undefined : "op1",
        job_id:"job1", terminal:true, state:"completed"});
    if (route.startsWith("GET " + v3 + "/projects/p1/job-submissions/"))
      return reply({operation_id:"op1",project_id:"p1",job_id:mode === "legacy" ? "job1" : "other"});
    if (route === "GET " + v3 + "/jobs/job1")
      return reply({job_id:mode === "wrong-job" ? "other" : "job1",status:"generated",
        metadata:{project_id:mode === "wrong-project" ? "other" : "p1"}});
    if (route === "GET " + v3 + "/jobs/job1/export") {
      const images = ["a","b"].map(id => ({output_id:id,download_url:v3+"/outputs/"+id+"/download"}));
      if (mode === "wrong-item") images[1].job_id = "other";
      if (mode === "wrong-output") images[1].output_id = "other";
      if (mode === "duplicate") images[1] = images[0];
      if (mode === "empty") images.length = 0;
      if (mode === "legacy") return reply({manifest:{generated_assets:images.map(({download_url}) => ({download_url}))}});
      return reply({manifest:{project_id:"p1",job_id:mode === "foreign-export" ? "other" : "job1",generated_assets:images}});
    }
    if (download) return originalResponse();
  }
  if (route.includes("submissions/") || route === "GET /v1/sessions/session1/image-submissions") {
    if (!["wrong-parent","recovered"].includes(scenario)) return reply({}, 404);
    const wrong = scenario === "wrong-parent";
    if (route.startsWith("GET /v1/session-submissions/")) return reply({session_id:"session1"});
    if (route.startsWith("GET /v1/sessions/session1/image-submissions"))
      return reply({session_id:wrong ? "other" : "session1",job_id:"job1"});
    if (route.startsWith("GET " + v3 + "/project-submissions/")) return reply({project_id:"p1"});
    if (route.startsWith("GET " + v3 + "/projects/p1/job-submissions/"))
      return reply({project_id:wrong ? "other" : "p1",operation_id:"op1"});
  }
  if (route === "GET /v1/image/jobs/job1")
    return reply({id:"job1",status:"ready",outputs:[{url:"/v1/outputs/out1/download"}]});
  if (route === "GET " + v3 + "/projects/p1/planning-operations/op1") return reply({operation_id:"op1",job_id:"job1"});
  if (route === "GET " + v3 + "/jobs/job1") {
    assert.equal(url.search, "?read_only=true&view=compact");
    return reply({job_id:"job1",status:"generated"});
  }
  if (route === "GET " + v3 + "/jobs/job1/export")
    return reply({manifest:{generated_assets:[{download_url:v3+"/outputs/out1/download"}]}});
  if (route === "GET /v1/outputs/out1/download" || route === "GET " + v3 + "/outputs/out1/download") return originalResponse();
  if (route === "POST /v1/sessions") return reply({id:"session1"});
  if (route === "POST /api/v3/creative-agent/projects") return reply({project:{project_id:"p1"}});
  if (route === "POST /v1/image/jobs" || route === "POST /api/v3/creative-agent/projects/p1/jobs" ||
      route === "POST /api/lab/rare-style-explorer/sessions")
    throw new DOMException("Simulated lost receipt", "TimeoutError");
  throw new Error("Unexpected route " + route);
};
