// Run from an extracted release, never from a developer's CLI directory.
import assert from "node:assert/strict";
import { Socket } from "node:net";
import { DatabaseSync } from "node:sqlite";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { randomUUID } from "node:crypto";
import { originalResponse, png } from "./original_fixture.mjs";

Socket.prototype.connect = () => assert.fail("unexpected network");
process.env.ALCHEMY_TRANSPORT = "fetch";
const mod = name => import(pathToFileURL(resolve(name)));
const { readOrder, downloadOrderOriginal } = await mod("customer-orders.mjs");
const { sqliteOrders } = await mod("sqlite-orders.mjs");
const db = new DatabaseSync(":memory:");
const store = sqliteOrders(db);
const origin = "https://alchemy.aiself.vip";
const actor = { tenantId:"t", customerId:"buyer" };
let row, fault, calls, during, files;
const api = { actor, orderId:"local", apiKey:"new", store };
const response = data => new Response(JSON.stringify(data));
const item = (prefix, extra={}) => ({url:prefix+"/outputs/good/download",...extra});
async function simulate(uri, opts) {
  const url = new URL(uri), path = url.pathname;
  assert.equal(url.origin, origin);
  assert.equal(opts.method,"GET");
  calls.push(path);
  if (path.endsWith("/capabilities")) return response({user_id:fault==="foreign"?2:1,
    surfaces:fault==="permission"?[]:[row.product]});
  if (path.endsWith("/order-ownership")) {
    const args = Object.fromEntries(url.searchParams);
    if (row.product === "v3" && !args.task_id) {
      if (args.operation_id !== "op") return new Response("{}", {status:404});
      args.task_id = row.id;
    }
    assert.equal(args.task_id,row.id);
    assert.equal(opts.headers["X-Alchemy-Order-Key"],row.product==="v1" ?
      Buffer.from(row.key).toString("base64url") : row.key);
    return response({...args,product:row.product,verified:true,...(fault==="proof"?{task_id:"bad"}:{})});
  }
  if (path.endsWith("/outputs/good/download")) {
    assert.equal(opts.headers.Authorization ?? opts.headers.authorization, "Bearer new");
    if (row.product==="v2") assert.equal(url.search,"?direct=true");
    files++;
    during?.("file");
    return originalResponse();
  }
  if (path.endsWith("/image-submissions")) {
    assert.equal(opts.headers["X-Alchemy-Image-Key"],Buffer.from(row.key).toString("base64url"));
    return response({job_id:row.id,session_id:fault==="parent"?"other":"s"});
  }
  if (path.includes("/creative/submissions/")) {
    assert(path.endsWith(row.key));
    return response((row.kind==="image_job")!==(fault==="kind")?{job_id:row.id}:{run_id:row.id});
  }
  if (path.includes("/job-submissions/"))
    return response({operation_id:"op",project_id:"p",job_id:fault==="pending"?"":row.id});
  if (path.includes("/rare-style-explorer/"))
    return response({session:{id:row.id,status:"completed",variants:[{id:"var",status:"succeeded",
      session_id:fault==="variant"?"lab_other":"ses_lab_old",asset:{output_id:"good"}}]},
      board:{session_id:"ses_lab_old",groups:[]}});
  if (path.startsWith("/v1/image/jobs/")) {
    assert.equal(url.search,"?read_only=true");
    during?.("status");
    return response({id:row.id,session_id:"s",status:"ready",outputs:[item("/v1",{id:"good",job_id:row.id})]});
  }
  if (path.includes("/creative/runs/") || path.startsWith("/api/v2/image/jobs/")) {
    const job = {job_id:"child",status:"completed",outputs:[item("/api/v2",{output_id:"good",
      job_id:fault==="item"?"other":"child"})]};
    return response(row.kind==="image_job"?job:{run_id:row.id,status:"completed",generation_jobs:[{...job,run_id:row.id}]});
  }
  if (path.endsWith("/jobs/j")) {
    assert.equal(url.search,"?read_only=true&view=compact");
    return response({job_id:"j",status:"generated",metadata:{project_id:"p",current_operation:{operation_id:"op"}}});
  }
  if (path.endsWith("/jobs/j/export")) return response({manifest:{job_id:"j",generated_assets:[
    {job_id:fault==="item"?"other":"j",download_url:item("/api/v3/creative-agent").url}]}});
  assert.fail("unexpected request");
}
let mockError;
globalThis.fetch = async (...args) => {
  try { return await simulate(...args); }
  catch (err) {
    mockError = err;
    return new Response("{}",{status:400});
  }
};
function init(product, kind=null, extra={}) {
  db.exec("DELETE FROM alchemy_orders");
  calls=[];fault="";files=0;during=null;
  row={product,kind,key:product==="v1"?" 旧单/42 # ":randomUUID(),id:product==="lab"?"lab_old":kind==="image_job"?"child":"j"};
  const parentId=product==="v1"?"s":product==="v3"?"p":null;
  return {...actor,orderId:"local",version:1,owner:1,product,origin,parentId,submissionKey:row.key,kind,...extra};
}
const seed = obj => {
  const keys = Object.keys(obj);
  db.prepare("INSERT INTO alchemy_orders("+keys+") VALUES("+keys.map(()=>"?")+")").run(...Object.values(obj));
};
const state = () => store.load({...actor,orderId:"local"});
const download = (id="good",args=api) => downloadOrderOriginal(args,id);
process.env.ALCHEMY_API_KEY="new";
for (const lang of ["", ".en"]) {
  const get = (await mod("service"+lang+".mjs")).orderService(db);
  seed(init("v2","image_job"));
  await assert.rejects(get({...actor,customerId:"other"},"local"));
  assert.equal(calls.length,0);
  const order=await get(actor,"local");
  assert.deepEqual(await get(actor,"local",order.outputIds[0]),png);
}
seed(init("v1"));
const changing={...api};
during = step => { if (step==="status") changing.apiKey="other"; };
assert.deepEqual((await download("good",changing)).data,png);
for(const [p,k] of [["v1"],["v2","image_job"],["v2","revision_run"],["v2","creative_run"],["v3"],["lab"]]) {
  const record=init(p,k);seed(record);
  for(const field of ["tenantId","customerId"]) {
    await assert.rejects(download("good",{...api,actor:{...actor,[field]:"other"}}));
    assert.equal(calls.length,0);
  }
  for(fault of ["foreign","permission","proof",...(p==="v2"?["kind"]:p==="v3"?["pending"]:p==="v1"?["parent"]:["variant"])]) {
    await assert.rejects(download());
    assert.equal(state().version,1);
    assert.equal(files,0);
  }
  fault="";
  const [first,again] = await Promise.all([readOrder(api),readOrder(api)]);
  assert.deepEqual(first,again);
  assert.deepEqual(first.outputIds,["good"]);
  assert.equal(state().version,2);
  assert.equal(state().taskId,row.id);
  await assert.rejects(download("other"));
  if (p==="v3" || p==="v2") {
    fault="item";await assert.rejects(download());fault="";
  }
  assert.equal(files,0);
  const {data}=await download();
  assert.deepEqual(data,png);
  assert.equal(files,1);
  assert.equal(state().version,2);
}
for (const extra of [{owner:null},{submissionKey:null},{proof:"history",submissionKey:null}]) {
  seed(init("v2","creative_run",extra));
  await assert.rejects(download());assert.equal(state().version,1);
}
for(const phase of ["status","file"]) {
  seed(init("v1"));
  during = step => { if (step===phase) db.exec("UPDATE alchemy_orders SET version=version+1"); };
  await assert.rejects(download());assert.equal(files,phase==="file"?1:0);
}
const old = init("lab",null,{taskId:"ses_lab_old"});
seed(old);
assert.deepEqual((await download()).data,png);
assert.equal(state().taskId,"ses_lab_old");
assert.throws(()=>seed({...old,customerId:"other",taskId:"lab_old",submissionKey:randomUUID()}));
const incomplete=init("v3",null,{operationId:"other"});seed(incomplete);
await assert.rejects(download());assert.equal(state().version,1);
seed(init("v3",null,{operationId:"op"}));
assert.deepEqual((await download()).data,png);
assert.equal(state().taskId,"j");
assert(!calls.some(path=>path.includes("/planning-operations/")||path.includes("/job-submissions/")));
const conflict=init("v1");seed(conflict);
seed({...conflict,customerId:"other",taskId:row.id,submissionKey:"another"});
await assert.rejects(download());assert.equal(files,0);assert.equal(state().version,1);
assert.throws(()=>seed({...conflict,customerId:"duplicate"}));
db.close();
if (mockError) throw mockError;
console.log("customer recovery and download OK");
