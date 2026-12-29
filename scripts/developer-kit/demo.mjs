// Local transport for the exact same four flows. No network, key or real image.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, readdir, rmdir, unlink, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

export async function simulate(product, execute, configureTransport) {
  const dir = await mkdtemp(join(tmpdir(), "alchemy-offline-"));
  const task = join(dir, "task"), image = join(dir, "fixture.png");
  const bytes = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64");
  const root = { v1: "/v1/assets", v2: "/api/v2/uploads", v3: "/api/v3/creative-agent/uploads", lab: "/api/lab/uploads" }[product];
  const resource = root + "/asset1";
  const url = root.slice(0, root.lastIndexOf("/")) + "/outputs/out1/download";
  const reply = obj => new Response(JSON.stringify(obj), { headers: { "Content-Type": "application/json" } });
  let readsOnly = false, submitted = 0, confirmed = false, lostKey;
  const mock = async (uri, opts) => {
    const path = uri.pathname;
    assert.equal(opts.headers.Authorization, "Bearer mock-key");
    assert.equal(opts.redirect, path === url ? "manual" : "error");
    if (path === url) assert.equal(uri.search, product === "v2" ? "?direct=true" : "");
    if (readsOnly) assert.equal(opts.method, "GET");
    const body = opts.body && JSON.parse(opts.body);
    if (path === "/api/access/capabilities") return reply({ user_id: 1, surfaces: [product] });
    if (path === "/api/v2/prompt-cases/search") return reply({ cases: [{case_id:"case1",title:"Demo"}] });
    if (path.endsWith("/styles")) return reply({ styles: [{id:"style1",display_name:"Demo"}] });
    if (path === (product === "v1" ? root + "/upload-url" : root)) {
      if (product === "v1" || product === "lab") assert.equal(body.consent.user_confirmed_rights, true);
      return reply({ asset_id:"asset1", upload_url:resource + "/content", status:"upload_requested" });
    }
    const ref = product === "v1" ? { id:"asset1" } : { asset_id:"asset1" };
    if (path === resource + "/content") {
      assert.equal(opts.method,"PUT");
      assert.equal(body.content_base64, bytes.toString("base64"));
      return reply({ ...ref, status:"stored" });
    }
    if (path === resource + "/complete") {
      assert.equal(opts.method, "POST");
      assert.equal(opts.body, undefined);
      confirmed = true;
      return reply({ ...ref, status:"ready" });
    }
    assert(confirmed);
    if (path === resource) return reply({ ...ref, status:"ready" });
    if (path === url) return new Response(bytes, {headers:{
      "Content-Type":"image/png", "X-Alchemy-Original-Bytes":String(bytes.length),
      "X-Alchemy-Original-SHA256":createHash("sha256").update(bytes).digest("hex"),
    }});
    if (path === "/v1/sessions") {
      assert(body.project_id);
      return reply({id:"session1"});
    }
    if (path.startsWith("/v1/session-submissions/") && opts.method === "GET")
      return reply({session_id:"session1"});
    if (path.endsWith("/projects")) return reply({project:{project_id:"project1"}});
    if (opts.method === "POST") {
      submitted++;
      const key = product === "v1" ? body.idempotency_key : opts.headers["Idempotency-Key"];
      assert.match(key, /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i);
      if (product === "v1") {
        assert.deepEqual(body.asset_ids, ["asset1"]);
        return reply({id:"job1"});
      }
      if (product === "v3") {
        assert.deepEqual(body.uploaded_asset_ids, ["asset1"]);
        return reply({status:"planning",job_id:"",metadata:{current_operation:{operation_id:"op1",state:"planning"}}});
      }
      if (product === "v2") {
        assert.equal(body.template_case_id, "case1");
        assert.equal(body.assets[0].reference_mode, "extract_content");
        assert.equal(body.assets[0].asset_id, "asset1");
      } else {
        assert.deepEqual(body.selected_style_ids, ["style1"]);
        assert.equal(body.reference_assets[0].asset_id, "asset1");
      }
      lostKey = key;
      throw new DOMException("Simulated lost receipt", "TimeoutError");
    }
    if (lostKey && path.endsWith("/submissions/" + lostKey))
      return reply(product === "v2" ? {run_id:"run1"} : {session:{id:"lab1"}});
    if (path === "/v1/image/jobs/job1") return reply({id:"job1",status:"ready",outputs:[{url}]});
    if (path === "/api/v2/creative/runs/run1") return reply({run_id:"run1",status:"completed",generation_jobs:[{outputs:[{url}]}]});
    if (path.endsWith("/planning-operations/op1")) return reply({operation_id:"op1", job_id:"job1"});
    if (path.endsWith("/jobs/job1")) return reply({job_id:"job1",status:"generated"});
    if (path.endsWith("/jobs/job1/export")) return reply({manifest:{generated_assets:[{download_url:url}]}});
    if (path.endsWith("/sessions/lab1")) return reply({
      session:{id:"lab1",status:"completed",variants:[{id:"var1",asset:{output_id:"out1"}}]},
      board:{status:"completed",groups:[{cards:[{variant_id:"var1",image_url:"/v1/outputs/out1/download"}]}]}
    });
    throw new Error("Unknown offline route: " + path);
  };
  try {
    await configureTransport(mock);
    await writeFile(image, bytes);
    const input = { prompt:"Sample poster", image, rights:true };
    if (product === "v2") Object.assign(input, { case:"case1", mode:"extract_content" });
    if (product === "lab") input.style = "style1";
    if (["v2", "lab"].includes(product)) await execute(product, "mock-key", "--list", "", null, "Demo");
    await execute(product, "mock-key", "--generate", task, input);
    readsOnly = true;
    const files = await execute(product, "mock-key", "--resume", task, null);
    assert.equal(submitted, 1);
    assert.deepEqual(await readFile(files[0]), bytes);
    console.log("Offline OK", product, "· upload → ready → task → resume → download · no network or charges");
  } finally {
    for (const name of await readdir(task).catch(() => [])) await unlink(join(task, name));
    await rmdir(task).catch(() => {});
    await unlink(image);
    await rmdir(dir);
  }
}
