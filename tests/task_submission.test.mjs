import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { webcrypto } from "node:crypto";
import { readFileSync } from "node:fs";

const read = file => readFileSync(new URL("../src_skeleton/app/" + file, import.meta.url), "utf8");
for (const [dir, script] of [["static", "app.js"], ["mobile_static", "mobile.js"]]) {
  const source = read(dir + "/" + script);
  const code = source.slice(source.indexOf("async function request(path, options = {})"), source.indexOf("\nfunction showNotice(", source.indexOf("async function request(path, options = {})")));
  const shell = read(dir + "/index.html");
  const setup = fetch => {
    const context = { token: "alice", getVeyraToken: () => context.token, crypto: webcrypto, fetch };
    vm.runInNewContext(read("static/task-submission.js") + "\n" + code, context);
    return context;
  };
  test(dir + " uses one UUID per V3 action and repeats the same body only on a lost receipt", async () => {
    assert.ok(shell.indexOf("/static/task-submission.js") >= 0);
    const body = { auto_generate: { count: 2 } };
    const sent = [];
    const app = setup(async (_, init) => {
      sent.push(init);
      if (sent.length === 1) {
        body.auto_generate.count = 3;
        throw new TypeError("network interrupted");
      }
      return { ok: true, json: () => ({ status: "planning" }) };
    });
    const submit = () => app.request("/projects/p/jobs", { method: "POST", body, taskSubmission: "v3" });
    await submit();
    await submit();
    assert.equal(sent.length, 3);
    const [a, b, c] = sent.map(r => r.headers["Idempotency-Key"]);
    assert.match(a, /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/);
    assert.equal(a, b);
    assert.notEqual(a, c);
    assert.equal(sent[0].body, sent[1].body);
    assert.notEqual(sent[1].body, sent[2].body);
  });
  test(dir + " never repeats a conflict or replays across accounts", async () => {
    for (const status of [409, 503]) {
      let calls = 0;
      const app = setup(async () => {
        calls++;
        if (status === 503) app.token = "bob";
        return { ok: false, status, text: async () => "busy" };
      });
      await assert.rejects(app.request("/projects/p/jobs", { method: "POST", body: {}, taskSubmission: "v3" }), /busy/);
      assert.equal(calls, 1);
    }
  });
}
