// Node.js 18+. No packages required. Default mode is entirely offline.
import { prepareV2Task, submitV2Task, readV2Task } from "./v2.mjs";
import { BASE_URL, alchemyJson, useAlchemyKeepAlive } from "./v3.mjs";
import { prepareV1Session, prepareLabSession } from "./v1-lab.mjs";
import assert from "node:assert/strict";

async function offline() {
  const origin = "https://offline.invalid";
  const task = prepareV2Task(null, "Sample poster");
  // Save this object in your application BEFORE sending it. Never store an API key in it.
  const saved = JSON.stringify(task);
  assert.ok(prepareV1Session("sample").headers["Idempotency-Key"]);
  assert.ok(prepareLabSession("Sample", "style").headers["Idempotency-Key"]);
  const transport = globalThis.fetch;
  const calls = [];
  try {
    // Only this in-memory stand-in receives requests. No provider or account is used.
    globalThis.fetch = async (url, options) => {
      assert.equal(url.origin, origin);
      calls.push(options.method);
      if (url.pathname === "/api/v2/creative/runs/async") {
        assert.equal(options.headers["Idempotency-Key"], task.key);
        assert.equal(options.body, task.body);
        throw new DOMException("Simulated loss of receipt", "TimeoutError");
      }
      if (url.pathname === "/api/v2/creative/submissions/" + task.key) {
        return new Response('{"run_id":"run_demo"}', { status: 200 });
      }
      assert.equal(url.pathname, "/api/v2/creative/runs/run_demo");
      return new Response('{"run_id":"run_demo","status":"planning"}', { status: 200 });
    };
    const runId = await submitV2Task(origin, "offline", JSON.parse(saved));
    const original = await readV2Task(origin, "offline", runId);
    assert.equal(original.run_id, "run_demo");
    assert.deepEqual(calls, ["POST", "GET", "GET"]);
    console.log("Offline OK · simulated timeout, original task recovered · no network or charges");
  } finally {
    globalThis.fetch = transport;
  }
}

async function checkAccess(product, balanceOnly = false) {
  if (product && !["v1", "v2", "v3", "lab"].includes(product)) {
    throw new Error("Choose v1, v2, v3 or lab.");
  }
  const apiKey = process.env.ALCHEMY_API_KEY;
  if (!apiKey || apiKey !== apiKey.trim() || /^Bearer\s/i.test(apiKey)) {
    throw new Error("Set ALCHEMY_API_KEY to the raw key without Bearer. See README or https://alchemy.aiself.vip/api-access");
  }
  await useAlchemyKeepAlive();
  if (balanceOnly) {
    const { balance } = await alchemyJson(BASE_URL, apiKey, "/api/access/balance", {},
      data => Number.isFinite(data.balance) ? "" : "balance");
    console.log("Read only · account balance:", balance);
    return;
  }
  const { surfaces } = await alchemyJson(BASE_URL, apiKey, "/api/access/capabilities", {},
    data => Array.isArray(data.surfaces) ? "" : "surfaces");
  console.log("Read only · enabled products:", surfaces.join(", ") || "none");
  if (product && !surfaces.includes(product)) throw new Error("No " + product + " access. Check /api-access.");
}

try {
  if (process.argv.length === 2) await offline();
  else if (process.argv.length === 3 && process.argv[2] === "--balance") await checkAccess(undefined, true);
  else if (process.argv.length <= 4 && process.argv[2] === "--live") await checkAccess(process.argv[3]);
  else throw new Error("Usage: node check.mjs [--balance | --live [v1|v2|v3|lab]]");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
