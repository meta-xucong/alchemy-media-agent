import { readFileSync } from "node:fs";
import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";

const source = path => readFileSync(new URL("../src_skeleton/app/" + path, import.meta.url), "utf8");
const held = { detail: { state: "billing_finalization_paused", reason: "user_balance_insufficient" } };

function surface() {
  const element = () => ({
    children: [], style: {}, append(...items) { this.children.push(...items); },
    remove() { this.removed = true; },
    setAttribute() {}, addEventListener(event, fn) { this["on" + event] = fn; },
  });
  const document = { body: element(), documentElement: {lang: "en"}, createElement: element };
  const ctx = { document, getVeyraToken: () => "owner" };
  vm.runInNewContext(source("static/settlement.js"), ctx);
  return ctx;
}

for (const [product, data, path] of [
  ["V1", {id:"j", status:"generating", error:held}, "/v1/image/jobs/j/resume"],
  ["V2", {run_id:"r", generation_jobs:[{job_id:"v2", status:"failed", error:held}]}, "/image/jobs/v2/resume?settlement_only=true"],
  ["Lab", {id:"s", status:"running", variants:[{status:"running", error:held, provider_metadata:{job_id:"j2"}}]}, "/api/lab/rare-style-explorer/sessions/s/resume?job_id=j2"],
  ["Lab", {id:"s", status:"running", variants:[{status:"running", error:held}]}, "/api/lab/rare-style-explorer/sessions/s/resume"],
  ["V3", {job_id:"p", metadata:{image_billing:{status:"pending", resume_required:true}}}, "/jobs/p/resume"],
]) {
  test(product + " requires a click on the original settlement, even with duplicate polls", async () => {
    const ctx = surface();
    const calls = [];
    const sync = value => ctx.syncAlchemySettlement(product, value, async (url, opts) => calls.push([url,opts.method]));
    assert.ok(sync(data));
    assert.ok(sync(data));
    const root = ctx.document.body.children[0];
    assert.equal(ctx.document.body.children.length,1);
    assert.deepEqual(calls, []);
    const row = root.children[0];
    const button = row.children[1];
    assert.match(button.textContent, /settlement/i);
    let wake = 0;
    const waiting = ctx.waitForAlchemySettlement(product, data).then(() => { wake++; });
    await Promise.resolve();
    assert.equal(wake, 0);
    await Promise.all([button.onclick(),button.onclick()]);
    await waiting;
    assert.equal(wake, 1);
    await button.onclick();
    assert.deepEqual(calls, [[path,"POST"]]);
    assert.ok(!sync({...data, status:"completed", error:null, variants:[], generation_jobs:[], metadata:{}}));
    assert.ok(row.removed);
  });
}

test("no action on preflight, temporary errors or undeliverable files", () => {
  const ctx = surface();
  const sync = ctx.syncAlchemySettlement;
  assert.ok(!sync("V1",{id:"j",status:"failed",error:held}));
  assert.ok(!sync("V2",{run_id:"r",generation_jobs:[{job_id:"i",status:"queued",error:held}]}));
  for (const code of ["delivery_unavailable","wallet_unavailable"]) {
    assert.ok(!sync("V3",{job_id:"p",metadata:{image_billing:{status:"pending",code}}}));
  }
  assert.equal(ctx.document.body.children.length,0);
});

test("both clients load the same action for every product", () => {
  for (const [dir,js] of [["static","app.js"],["mobile_static","mobile.js"]]) {
    assert.ok(source(dir + "/index.html").includes("/static/settlement.js?v="));
    for (const product of ["V1","V2","V3","Lab"]) {
      assert.ok(source(dir + "/" + js).includes('syncAlchemySettlement?.("' + product + '"'));
    }
  }
});
