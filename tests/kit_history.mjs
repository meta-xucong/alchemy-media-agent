// Use the downloadable reader with a pre-upgrade server that returns short pages.
import assert from "node:assert/strict";
import { Socket } from "node:net";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
Socket.prototype.connect = () => assert.fail("unexpected network");
process.env.ALCHEMY_TRANSPORT = "fetch";
const {readHistoryPage} = await import(pathToFileURL(resolve("v3.mjs")));
const calls = [];
let error, cap = 200, empty = false;
globalThis.fetch = async (url, opts) => {
  assert.equal(opts.method, "GET");
  assert.equal(url.origin, "https://alchemy.aiself.vip");
  assert.ok(["/v1/image/history", "/api/lab/history"].includes(url.pathname));
  const offset = Number(url.searchParams.get("offset"));
  calls.push([url.pathname, offset]);
  if (error) return Response.json(error, {status:422});
  const total = 550;
  const n = Math.min(cap, Number(url.searchParams.get("limit")), total - offset);
  return Response.json({total, items:empty ? [] : Array.from({length:n}, (_, i) => ({id:"out_" + (offset+i)}))});
};
for (const product of ["v1","lab"]) {
  const ids = [];
  let offset = 0;
  do {
    const page = await readHistoryPage("test", product, {limit:500,offset});
    ids.push(...page.items.map(i => i.id));
    offset = page.nextOffset;
    assert.ok(calls.length <= 6);
  } while (offset != null);
  assert.deepEqual(ids, Array.from({length:550}, (_, i) => "out_" + i));
}
assert.deepEqual(calls.map(c => c[1]), [0,200,400,0,200,400]);
for (const options of [{limit:0},{limit:1001},{limit:1.5},{offset:-1},{offset:"1"}])
  await assert.rejects(readHistoryPage("test","v1",options));
await assert.rejects(readHistoryPage("test","v2"));
assert.equal(calls.length, 6);
cap = 1000;
assert.equal((await readHistoryPage("test","v1",{limit:1000})).nextOffset,null);
empty = true;
await assert.rejects(readHistoryPage("test","v1"), /invalid_schema/);
error = {detail:[{type:"greater_than_equal",loc:["query","limit"],input:"private",
  ctx:{ge:1,custom:"private"},msg:"private"}]};
await assert.rejects(readHistoryPage("test","lab"), err => {
  assert.equal(err.diagnostic.fields[0].limit,1);
  assert.match(err.message, process.env.ALCHEMY_LANGUAGE === "en" ? /at least 1/ : /至少为 1/);
  assert.ok(!JSON.stringify(err.diagnostic).includes("private"));
  return true;
});
assert.equal(calls.length,9);
