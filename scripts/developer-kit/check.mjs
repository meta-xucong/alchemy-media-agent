// Node.js 18+. No packages required. Default mode is entirely offline.
import { prepareV2Task, submitV2Task, recoverV2Task, readV2Task } from "./v2.mjs";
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
    await assert.rejects(submitV2Task(origin, "offline", task), error =>
      error.diagnostic?.code === "timeout" && error.diagnostic.action === "check_original");
    const runId = await recoverV2Task(origin, "offline", JSON.parse(saved));
    const original = await readV2Task(origin, "offline", runId);
    assert.equal(original.run_id, "run_demo");
    assert.deepEqual(calls, ["POST", "GET", "GET"]);
    console.log("Offline OK · simulated timeout, original task recovered · no network or charges");
  } finally {
    globalThis.fetch = transport;
  }
}

async function checkAccess() {
  const apiKey = process.env.ALCHEMY_API_KEY;
  if (!apiKey) throw new Error("Set ALCHEMY_API_KEY on your server first.");
  const response = await fetch("https://alchemy.aiself.vip/api/access/capabilities", {
    method: "GET", headers: { Authorization: "Bearer " + apiKey },
    redirect: "error", signal: AbortSignal.timeout(15000),
  });
  const id = response.headers.get("x-request-id") || "-";
  if (!response.ok) throw new Error("Access check failed · HTTP " + response.status + " · request " + id);
  const { surfaces } = await response.json();
  if (!Array.isArray(surfaces)) throw new Error("Missing surfaces · request " + id);
  console.log("Read only · enabled products:", surfaces.join(", ") || "none");
}

try {
  if (process.argv.length === 2) await offline();
  else if (process.argv.length === 3 && process.argv[2] === "--live") await checkAccess();
  else throw new Error("Usage: node check.mjs [--live]");
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
