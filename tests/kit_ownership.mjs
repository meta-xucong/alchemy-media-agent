// Run against the unpacked kit with all network access disabled.
import assert from "node:assert/strict";
import { Socket } from "node:net";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { originalResponse, png } from "./original_fixture.mjs";
import { readFile } from "node:fs/promises";
Socket.prototype.connect = () => assert.fail("unexpected network");
process.env.ALCHEMY_TRANSPORT = "fetch";
// Simulate the full read-retry schedule, without spending real time on backoff.
let waits = 0;
globalThis.setTimeout = (fn,ms) => {
  assert(ms >= 250 && ms <= 30000 && ++waits <= 8);
  queueMicrotask(fn);
};
const { authorizeOrder } = await import(pathToFileURL(resolve("ownership.mjs")));
const { BASE_URL, saveImages } = await import(pathToFileURL(resolve("v3.mjs")));
const key = "12345678-1234-4123-a123-1234567890ab";
const scope = { tenantId:"shop", customerId:"alice", orderId:"order-1" };
const initial = { ...scope, origin:BASE_URL, product:"v2", taskId:"run1", version:5, submissionKey:key };
const alice = {tenantId:"shop",customerId:"alice"};
const ledger = [];
let row, claims, onCheck, binds, mode, cacheReads;
const store = {
  // Deliberately return the row even on the wrong scope to exercise the helper's own guard.
  async load() { return row; },
  async ownersOf(link) { assert.equal(link.origin, BASE_URL); return claims; },
  async bindOwner(actor, version, owner, link) {
    assert.deepEqual(actor, scope);
    assert.equal(owner, 73);
    if (row.version !== version || row.owner != null || claims.length !== 1 || row.taskId !== link.taskId) return false;
    row = {...row, owner, version:version+1};
    binds++;
    return true;
  },
};
function reset(changes={}) {
  row = {...initial, ...changes};
  claims = [scope];
  onCheck = () => {};
  ledger.length = binds = cacheReads = 0;
  mode = "";
}
const json = (data,status=200) => new Response(JSON.stringify(data),{status});
globalThis.fetch = async (uri, opts) => {
  const url = new URL(uri);
  assert.equal(url.origin,BASE_URL);
  assert.equal(opts.method,"GET");
  assert(!url.href.includes(key));
  const credential = opts.headers.Authorization;
  ledger.push(url.pathname);
  if (url.pathname === "/api/access/capabilities") return json({
    user_id:credential==="Bearer B" ? 92 : 73,
    surfaces:credential==="Bearer limited" ? ["v1"] : ["v1","v2","v3","lab"],
  });
  if (url.pathname === "/api/v2/outputs/out1/download") {
    assert.equal(credential,"Bearer A2");
    return originalResponse();
  }
  assert.equal(url.pathname, "/api/v2/order-ownership");
  const params = Object.fromEntries(url.searchParams);
  const header = opts.headers["X-Alchemy-Order-Key"];
  onCheck();
  if (mode==="offline") throw new TypeError("Failed to fetch");
  if (mode==="ambiguous" || credential==="Bearer B" ||
      params.task_id!=="run1" || (params.proof==="key" ? header!==key : header!=null))
    return json({detail:{code:"order_not_verified"}},404);
  return json({verified:true, product:"v2", ...params, ...({
    wrongTask:{task_id:"run2"}, wrongProduct:{product:"lab"}, wrongKind:{kind:"image_job"},
    downgraded:{proof:"history"}, notVerified:{verified:false}
  })[mode]});
};
async function authorize(apiKey="A2", actor=alice, orderId=scope.orderId) {
  const order = await authorizeOrder({apiKey, actor, orderId, store});
  // Same check must protect the cache, even when no call to the image endpoint is needed.
  cacheReads++;
  return order;
}
reset();
const first=await authorize("A1");
const rotated=await authorize("A2");
assert.deepEqual(first,rotated);
assert.equal(binds,1);
assert.equal(row.submissionKey,key);
assert.equal(ledger.filter(s=>s.endsWith("/order-ownership")).length,1);
await saveImages(BASE_URL,"A2",["/api/v2/outputs/out1/download"],"verified","v2",rotated.taskId);
assert.deepEqual(await readFile("verified-1.png"),png);
await assert.rejects(authorize("B"));
assert.equal(cacheReads,2);
assert.equal(binds,1);
for (const owner of [null,73]) {
  reset({owner});
  await assert.rejects(authorize("A2",{...alice,customerId:"bob"}));
  await assert.rejects(authorize("A2",{...alice,tenantId:"other"}));
  await assert.rejects(authorize("A2",alice,"order-2"));
  claims.push({...scope,customerId:"bob",orderId:"order-2"});
  await assert.rejects(authorize());
  assert.deepEqual([ledger.length,binds,cacheReads],[0,0,0]);
}
for (const change of [{customerId:null},{taskId:null},{version:null},{submissionKey:null},
  {proof:"history"},{submissionKey:key.slice(0,-1)+"d"},{origin:"https://wrong.invalid"},{owner:92}]) {
  reset(change);
  await assert.rejects(authorize());
  assert.deepEqual([binds,cacheReads],[0,0]);
}
for(const credential of ["B","limited"]) {
  reset();
  await assert.rejects(authorize(credential));
  assert.equal(ledger.length,credential==="B"?2:1);
  assert.deepEqual([binds,cacheReads],[0,0]);
}
for(const test of ["wrongTask","wrongProduct","wrongKind","downgraded","notVerified","ambiguous","offline"]) {
  reset();
  mode=test;
  await assert.rejects(authorize());
  assert.deepEqual([binds,cacheReads],[0,0]);
  if (test === "offline") {
    assert.equal(waits,8);
    assert.equal(ledger.filter(v => v.endsWith("/order-ownership")).length,9);
  }
}
reset();
onCheck=()=>{row={...row,version:6,customerId:"bob"};};
await assert.rejects(authorize());
assert.deepEqual([binds,cacheReads],[0,0]);
reset({submissionKey:null,proof:"history"});
await authorize();
assert.equal(binds,1);
reset();
const pair=await Promise.allSettled([authorize(),authorize()]);
assert.equal(pair.filter(r=>r.status==="fulfilled").length,1);
assert.deepEqual([binds,cacheReads],[1,1]);
console.log("offline ownership OK");
