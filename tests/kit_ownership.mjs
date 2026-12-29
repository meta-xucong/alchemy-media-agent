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
const { authorizeOrder, originalCacheKey } = await import(pathToFileURL(resolve("ownership.mjs")));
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
assert.equal(ledger.filter(s=>s.endsWith("/order-ownership")).length,2);
assert.equal(first.version,6);
assert.match(first.cacheScope,/^[0-9a-f]{64}$/);
assert.equal(originalCacheKey(first,"out1"),originalCacheKey(rotated,"out1"));
assert.notEqual(originalCacheKey(first,"out1"),originalCacheKey(first,"out2"));
assert.throws(()=>originalCacheKey(first,"../../out1"));
assert.throws(()=>originalCacheKey(initial,"out1"));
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
// Two different customer orders can still have exactly one claim each after
// an importer swaps their task IDs. An account stamp is not a task receipt.
for (const change of [{taskId:"run2"},{submissionKey:key.slice(0,-1)+"d"},{submissionKey:null}]) {
  reset({owner:73,...change});
  await assert.rejects(authorize());
  assert.deepEqual([binds,cacheReads],[0,0]);
}
for (const changed of [{version:6},{owner:92},{taskId:"run2"},{submissionKey:null}]) {
  reset({owner:73});
  onCheck=()=>{row={...row,...changed};};
  await assert.rejects(authorize());
  assert.deepEqual([binds,cacheReads],[0,0]);
}
reset({owner:73,version:7});
assert.notEqual((await authorize()).cacheScope,first.cacheScope);
reset({owner:73});
onCheck=()=>{claims.push({...scope,customerId:"bob"});};
await assert.rejects(authorize());
assert.deepEqual([binds,cacheReads],[0,0]);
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

// Replay a migrated shared database per product. Both rows keep their own
// original operation key and their task numbers still have unique owners.
for (const product of ["v1","v2","v3","lab"]) {
  const roots={v1:"/v1",v2:"/api/v2",v3:"/api/v3/creative-agent",lab:"/api/lab"};
  const customers = ["alice","bob"].map((customerId,i)=>({
    ...initial, product, owner:73, customerId, taskId:product==="lab"?"ses_lab_"+i:"job_"+i,
    submissionKey:product==="v1"?" key #"+i+" ":key.slice(0,-1)+i,
    ...(["v1","v3"].includes(product) && {parentId:"parent"}),
    ...(product==="v3" && {operationId:"operation_"+i}),
  }));
  const issued = structuredClone(customers);
  const canonical = id=>id.replace(/^ses_lab_/,"lab_");
  const db = {
    load: s=>customers.find(c=>c.customerId===s.customerId),
    ownersOf: link=>customers.filter(c=>canonical(c.taskId)===link.taskId),
    bindOwner: ()=>assert.fail("a bound row cannot be rebound"),
  };
  let checks=0;
  globalThis.fetch=async (url,opts)=>{
    assert.equal(opts.method,"GET");
    const u = new URL(url);
    if (u.pathname==="/api/access/capabilities")
      return json({user_id:opts.headers.Authorization==="Bearer B"?92:73,surfaces:[product]});
    assert.equal(u.pathname,roots[product]+"/order-ownership");
    checks++;
    const q=Object.fromEntries(u.searchParams);
    const source=issued.find(c=>canonical(c.taskId)===q.task_id);
    const key=opts.headers["X-Alchemy-Order-Key"];
    if (!source || q.proof!=="key" || source.operationId!==q.operation_id ||
        source.parentId!==q.parent_id ||
        (product==="v1"?Buffer.from(key,"base64url").toString():key)!==source.submissionKey)
      return json({detail:{code:"order_not_verified"}},404);
    return json({verified:true,product,...q});
  };
  const lookup=(actor,apiKey="A2")=>authorizeOrder({apiKey, actor, orderId:actor.orderId, store:db});
  const old=await lookup(issued[0],"A1");
  assert.deepEqual(await lookup(issued[0]),old);
  assert.notEqual(originalCacheKey(old,"out"),originalCacheKey(await lookup(issued[1]),"out"));
  await assert.rejects(lookup(issued[0],"B"));
  assert.equal(checks,3);
  [customers[0].taskId,customers[1].taskId]=[customers[1].taskId,customers[0].taskId];
  for(const actor of issued) await assert.rejects(lookup(actor));
  assert.equal(checks,5);
}
console.log("offline ownership OK");
