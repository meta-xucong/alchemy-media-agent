import { test, afterEach } from "node:test";
import assert from "node:assert/strict";
import { loadGuideExample } from "../scripts/developer_api_examples.mjs";
import { originalResponse, png } from "./original_fixture.mjs";

const v2 = await loadGuideExample("v2-api-submit-example");
const base = "https://offline.invalid", key = "offline-secret";
const original = globalThis.fetch;
afterEach(() => { globalThis.fetch = original; });

function clock(t) {
  const time = { ms: 0, waits: [] };
  t.mock.method(Date, "now", () => time.ms);
  t.mock.method(globalThis, "setTimeout", (fn, ms) => {
    assert.ok(time.waits.length < 500, "unbounded recovery");
    time.waits.push(ms);
    time.ms += ms;
    queueMicrotask(fn);
  });
  return time;
}

function connectError(code = "ETIMEDOUT") {
  return new TypeError("fetch failed", {cause: Object.assign(new Error(key), {code, syscall:"connect"})});
}

// Dec 28. Real elapsed times and observed failure order, synthetic task IDs.
// The client sees only the queue's public result, never its internal retry jobs.
for (const [id, elapsed] of [["cake_a",195820],["cake_b",1229636]]) {
  test("follow the accepted cake order to its sole output: " + id, async t => {
    const timer = clock(t), calls = [];
    const url = "/api/v2/outputs/out_" + id + "/download";
    let reads = 0;
    globalThis.fetch = async (u, opts) => {
      calls.push(opts.method + " " + u.pathname);
      if (opts.method === "POST") return Response.json({run_id:id}, {status:202});
      if (u.pathname === url) {
        assert.equal(u.search, "?direct=true");
        return originalResponse();
      }
      assert.equal(u.pathname, "/api/v2/creative/runs/" + id);
      assert.equal(u.search, "?view=compact");
      reads++;
      if (id === "cake_a" && reads === 14) throw connectError();
      if (id === "cake_b" && reads === 14) throw connectError("ECONNRESET");
      if (id === "cake_b" && reads === 15) {
        timer.ms += 6110;
        return new Response("Bad Gateway", {status:502});
      }
      return Response.json(timer.ms < elapsed ? {run_id:id, status:"generating"} :
        {run_id:id, status:"completed", generation_jobs:[{run_id:id, job_id:"job1",
          status:"completed",outputs:[{job_id:"job1",output_id:"out_"+id, url}]}]});
    };
    const task = v2.prepareV2Task(null, "offline");
    assert.equal(await v2.submitV2Task(base, key, task), id);
    const run = await v2.waitV2Task(base, key, id);
    const file = await v2.downloadV2Original(base, key, run.generation_jobs[0].outputs[0].url, id);
    assert.deepEqual(file.data, png);
    assert.deepEqual(calls.filter(v => !v.startsWith("GET ")), ["POST /api/v2/creative/runs/async"]);
    assert.equal(calls.filter(v => v.endsWith(url)).length, 1);
  });
}

test("lost acknowledgement, delayed receipt and the recorded TCP timeout burst never repeat a POST", async t => {
  const time = clock(t), task = v2.prepareV2Task(null, "offline"), calls = [];
  // New TCP connections in round 2, attempts 9-12, in milliseconds.
  const burst = [5011,5007,5009,5012];
  globalThis.fetch = async (u, opts) => {
    calls.push(opts.method + " " + u.pathname);
    if (opts.method === "POST") throw connectError("ECONNRESET");
    if (calls.length === 2) return Response.json({}, {status:404});
    if (burst.length) { time.ms += burst.shift(); throw connectError(); }
    return Response.json({run_id:"cake_a"});
  };
  assert.equal(await v2.submitV2Task(base, key, task), "cake_a");
  assert.deepEqual(calls, ["POST /api/v2/creative/runs/async",
    ...Array(6).fill("GET /api/v2/creative/submissions/" + task.key)]);
});

test("rapid resets outlast the 20.972s outage, and the read window is bounded", async t => {
  const time = clock(t);
  let reads = 0;
  globalThis.fetch = async () => {
    reads++;
    if (time.ms < 20972) throw connectError("ECONNRESET");
    return Response.json({run_id:"r",status:"queued"});
  };
  assert.equal((await v2.readV2Task(base,key,"r")).status, "queued");
  assert.ok(reads <= 9);
  reads = 0;
  globalThis.fetch = async () => { reads++; time.ms += 44000; throw connectError(); };
  await assert.rejects(v2.readV2Task(base,key,"r"), e => {
    assert.equal(e.diagnostic.network_code, "ETIMEDOUT");
    assert.equal(e.diagnostic.network_phase, "tcp");
    assert.ok(!e.message.includes(key));
    return true;
  });
  assert.ok(reads <= 3);
});

test("a previous download response must not supply the next attempt's status or request id", async t => {
  clock(t);
  let calls = 0;
  globalThis.fetch = async () => {
    if (++calls === 1) return new Response("proxy", {status:502, headers:{"X-Request-ID":"0123456789abcdef"}});
    throw connectError();
  };
  await assert.rejects(v2.downloadV2Original(base,key,"/api/v2/outputs/o/download","cake_a"), e => {
    assert.equal(e.diagnostic.http_status,null);
    assert.equal(e.diagnostic.request_id,undefined);
    assert.equal(e.diagnostic.task_id,"cake_a");
    assert.equal(e.diagnostic.network_phase,"tcp");
    return true;
  });
  assert.equal(calls,9);
});

test("no retry on certificate errors, long server cooldown, or an unrelated 404", async t => {
  const time = clock(t);
  for (const failure of [
    () => { throw connectError("ERR_TLS_CERT_ALTNAME_INVALID"); },
    () => Response.json({}, {status:503,headers:{"Retry-After":"60"}}),
    () => Response.json({}, {status:404}),
  ]) {
    globalThis.fetch = failure;
    await assert.rejects(v2.readV2Task(base,key,"r"));
    assert.equal(time.ms,0);
  }
});
