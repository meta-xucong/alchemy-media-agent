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
  test(dir + " checks V3 operation ownership when planning finishes between two reads", async () => {
    const store = new Map(), paths = [];
    const ctx = setup(async (path, init) => {
      assert.equal(init.method, "GET");
      paths.push(path);
      const body = path.includes("job-submissions") ? {project_id:"p", operation_id:"op"} :
        path.includes("planning-operations") ? {project_id:"p", operation_id:"op", job_id:"exact", state:"completed"} :
        {job_id:"exact", status:"generated", metadata:{project_id:"p", operation_id:"op"}};
      return {ok:true,json:async()=>body};
    });
    ctx.localStorage = {getItem:k=>store.get(k),setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)};
    ctx.AlchemyReceipts.bind(5,ctx.getVeyraToken);
    const create = async () => ({status:"planning", metadata:{current_operation:{operation_id:"op"}}});
    await ctx.postAlchemyTask(create, "/projects/p/jobs", {taskSubmission:"v3",method:"POST",body:{}},ctx.getVeyraToken);
    assert.ok(!ctx.AlchemyReceipts.original("v3","different"));
    const result = await ctx.AlchemyReceipts.checkOriginal("v3","p",ctx.request);
    assert.equal(result.status,"generated");
    assert.equal(paths.length,3);
    assert.ok(paths[2].endsWith("/jobs/exact?read_only=true"));
    assert.ok(!ctx.AlchemyReceipts.original("v3","p"));
  });
  for (const product of ["v1", "revision", "v3"]) {
    test(dir + " " + product + " survives two lost replies and a restart with only exact reads", async () => {
      const data = new Map(), sent = [], reads = [];
      const v3 = product === "v3";
      const mode = v3 ? "v3" : "v1";
      const parent = v3 ? "project1" : "session1";
      const path = v3 ? "/api/v3/creative-agent/projects/project1/jobs" :
        product === "revision" ? "/v1/image/jobs/source/revise" : "/v1/image/jobs";
      const receipt = v3 ? {project_id:parent, operation_id:"op", job_id:"original"} :
        {session_id:parent, job_id:"original"};
      const job = v3 ? {job_id:"original", metadata:{project_id:parent}, status:"generated"} :
        {id:"original", session_id:parent, status:"ready", outputs:[{}]};
      const open = (owner = 12) => {
        const ctx = setup(async (url, init) => {
          if (init.method === "POST") {
            sent.push(v3 ? init.headers["Idempotency-Key"] : JSON.parse(init.body).idempotency_key);
            throw new TypeError("lost");
          }
          reads.push(url);
          return {ok:true, json:async () => url.includes("submissions/") ? receipt : job};
        });
        ctx.localStorage = {getItem:k=>data.get(k), setItem:(k,v)=>data.set(k,v), removeItem:k=>data.delete(k)};
        ctx.AlchemyReceipts.bind(owner, ctx.getVeyraToken);
        return ctx;
      };
      const submit = ctx => ctx.request(path, {method:"POST", taskSubmission:mode, submissionParent:parent,
        body:{prompt:"private text", ...(!v3 && product !== "revision" ? {session_id:parent} : {})}});
      const first = open();
      await assert.rejects(submit(first), e => e.pendingReceipt);
      assert.equal(sent.length, 2);
      assert.equal(sent[0], sent[1]);
      assert.doesNotMatch(JSON.stringify([...data]), /private text|alice/);
      const next = open();
      await assert.rejects(submit(next), e => e.pendingReceipt);
      assert.equal(sent.length, 2);
      assert.ok(!open(13).AlchemyReceipts.original(mode, parent));
      const lookup = () => next.AlchemyReceipts.checkOriginal(mode, parent, next.request);
      job[v3 ? "job_id" : "id"] = "wrong";
      await assert.rejects(lookup);
      assert.ok(next.AlchemyReceipts.original(mode, parent));
      job[v3 ? "job_id" : "id"] = "original";
      assert.equal(await lookup(), job);
      assert.ok(!next.AlchemyReceipts.original(mode, parent));
      assert.ok(reads[0].endsWith("/" + parent + (v3 ? "/job-submissions/" : "/image-submissions/") + sent[0]));
      assert.ok(reads[1].endsWith("/original?read_only=true"));
      assert.equal(sent.length, 2);
    });
  }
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
  test(dir + " binds V1 reference intent and revisions to one body key per click", async () => {
    const sent = [];
    const app = setup(async (_, init) => {
      sent.push(JSON.parse(init.body));
      if (sent.length === 1) return { ok: false, status: 503, text: async () => "lost" };
      return { ok: true, json: () => ({ id: "job" }) };
    });
    const body = { asset_intents: [{ asset_id: "ref", role: "style_reference" }] };
    app.crypto = { getRandomValues: bytes => webcrypto.getRandomValues(bytes) };
    await app.request("/v1/image/jobs", { method: "POST", body, taskSubmission: "v1" });
    await app.request("/v1/image/jobs/job/revise", { method: "POST", body: { feedback: "blue" }, taskSubmission: "v1" });
    assert.equal(sent.length, 3);
    assert.deepEqual(sent[0], sent[1]);
    assert.match(sent[0].idempotency_key, /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/);
    assert.notEqual(sent[0].idempotency_key, sent[2].idempotency_key);
    assert.equal(body.idempotency_key, undefined);
    assert.equal(source.match(/taskSubmission: "v1"/g)?.length, 2);
  });
  test(dir + " never sends a placeholder as revision feedback", async () => {
    const start = source.indexOf("async function reviseSelectedOutput()");
    const context = {
      state: { currentJob: { id: "job" }, selectedOutputId: "out" },
      els: { revisionInput: { value: "  ", placeholder: "example", focus() {} } },
      showNotice: message => { context.warning = message; },
      ensureSession: () => assert.fail("blank revision started"),
    };
    vm.runInNewContext(source.slice(start, source.indexOf("\n}", start) + 2), context);
    await context.reviseSelectedOutput();
    assert.match(context.warning, /修改/);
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
