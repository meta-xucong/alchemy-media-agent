// The transport is the function embedded in the downloadable examples. No public DNS.
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { readFileSync } from "node:fs";
import net from "node:net";
import tls from "node:tls";
import https from "node:https";
import vm from "node:vm";
import { syncBuiltinESMExports } from "node:module";
import { apiGenerationExample, guideSource, loadGuideExample } from "../scripts/developer_api_examples.mjs";
import { originalResponse, png } from "./original_fixture.mjs";
const host = "alchemy.aiself.vip", base = "https://" + host;
const ips = process.env.ALCHEMY_INGRESS_IPS.split(",");
const source = guideSource("v2-api-submit-example");
const start = source.indexOf("function createIngressDialer(");
assert.ok(start > 0);
const code = source.slice(start, source.indexOf("export async function useAlchemyKeepAlive", start));
// Recorded timeout ms and paired TW1 TCP ms where available. TLS and unsampled legs are simulated.
const unpaired = [5003,5002,5014,5008,5011,5010,5010,5007,5004,5013,5013,5001,5014,5007];
const paired = [[5015,78],[5000,63],[5000,78],[5015,62],[5000,62],[5015,62],[5016,78],
  [5016,94],[5000,78],[5016,78],[5000,93],[5003,323],[5003,334],[5003,348],[5003,297],
  [5000,331],[5003,336],[5005,297],[5005,347],[5004,298],[5005,299]];
const backhaul = [5005,5005,5005,5003,5005,5005,5005,5005,5005,5004,5005];

function simulate(a,b) {
  const events = new Set(), attempts = [], delivered = [];
  let now = 0;
  function later(fn, delay) {
    const event = {fn, at:now+delay}; events.add(event); return event;
  }
  const factory = vm.runInNewContext(code + "\ncreateIngressDialer", {
    setTimeout:later, clearTimeout:event=>events.delete(event), performance:{now:()=>now}, AbortSignal
  });
  const dial = factory(ips, options => {
    assert.equal(options.servername, host);
    assert.equal(options.rejectUnauthorized, true);
    assert.equal(options.port,443);
    const plan = options.host === ips[0] ? a : b;
    const s = Object.assign(new EventEmitter(), {authorized:true, destroy(){this.destroyed=true;}});
    attempts.push(s);
    later(() => {
      if (!s.destroyed) {
        if (plan.err) s.emit("error",Object.assign(new Error(),{code:plan.err}));
        else s.emit("secureConnect");
      }
    },plan.ms);
    return s;
  });
  dial({}, (err, socket) => delivered.push({err, socket, now}));
  while (events.size) {
    const event = [...events].sort((a,b)=>a.at-b.at)[0];
    events.delete(event); now=event.at; event.fn();
  }
  assert.equal(delivered.length,1);
  const r=delivered[0];
  assert.ok(attempts.every(s=>s===r.socket || s.destroyed));
  return {winner:attempts.indexOf(r.socket), n:attempts.length, code:r.err?.code, at:r.now};
}
const fail = ms => ({ms,err:"ETIMEDOUT"});
for (const [ms,tcp] of [...paired,...unpaired.map(x=>[x,100])]) {
  const r=simulate(fail(ms),{ms:tcp+200});
  assert.equal(r.winner,1); assert.equal(r.at,500+tcp+200);
}
for (const ms of backhaul) {
  assert.equal(simulate(fail(5010),fail(ms)).winner,-1);
  assert.equal(simulate({ms:1100},fail(ms)).winner,0);
}
assert.equal(simulate({ms:120},{ms:10}).n,1);
assert.equal(simulate({ms:700},{ms:200}).winner,0);
assert.equal(simulate({ms:12000},{ms:13000}).at,10000);
assert.equal(simulate({ms:10,err:"CERT_HAS_EXPIRED"},{ms:20}).winner,-1);
assert.equal(simulate({ms:5,err:"ECONNREFUSED"},{ms:10}).at,15);
console.log("35 public timeouts, 11 backhaul failures, ties, double stall and certificate rejection passed");

const seen=[], dials=[], waiting=[];
const v3Root="/api/v3/creative-agent";
let downloads=0;
const silent = net.createServer(s=>{waiting.push(s);s.resume()});
const server = https.createServer({cert:readFileSync("cert.pem"),key:readFileSync("key.pem")},(req,res)=>{
  assert.equal(req.socket.servername,host);
  assert.equal(req.headers.host,host);
  assert.equal(req.headers.authorization,"Bearer offline-only");
  let body="";
  req.on("data",buf=>{body+=buf});
  req.on("end",()=>{
    seen.push([req.method,req.url,req.headers["idempotency-key"] || (body && JSON.parse(body).idempotency_key)]);
    if (req.method==="POST") return req.socket.destroy();
    if (req.url.includes("image-submissions/")) return res.end('{"session_id":"s1","job_id":"j1"}');
    if (req.url.includes("creative/submissions/")) return res.end('{"run_id":"r1"}');
    if (req.url.includes("rare-style-explorer/submissions/")) return res.end('{"session":{"id":"lab_1"}}');
    if (req.url.includes("/project-submissions/")) return res.end('{"project_id":"p1"}');
    if (req.url.includes("/projects/p1/job-submissions/"))
      return res.end('{"project_id":"p1","operation_id":"op1","job_id":"job1"}');
    if (req.url===v3Root+"/jobs/job1?read_only=true&view=compact")
      return res.end('{"job_id":"job1","status":"generated","metadata":{"current_operation":{"operation_id":"op1"}}}');
    if (req.url===v3Root+"/jobs/job1/export")
      return res.end(JSON.stringify({manifest:{generated_assets:[{output_id:"out1",download_url:v3Root+"/outputs/out1/download"}]}}));
    if (req.url===v3Root+"/outputs/out1/download") {
      for (const [k,v] of originalResponse().headers) res.setHeader(k,v);
      res.setHeader("Content-Length",png.length);
      if (++downloads===1) {
        res.write(png.subarray(0,8));
        setTimeout(()=>req.socket.destroy(), 10);
        return;
      }
      return res.end(png);
    }
    res.writeHead(403);res.end("{}");
  });
});
for(const s of [silent,server]) await new Promise(r=>s.listen(0,"127.0.0.1",r));
const original = tls.connect;
const netConnect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function(...args) {
  const opts = Array.isArray(args[0]) ? args[0][0] : args[0];
  assert.ok(opts.host==="127.0.0.1" && [server.address().port,silent.address().port].includes(opts.port));
  return netConnect.apply(this,args);
};
tls.connect = options => {
  assert.ok(ips.includes(options.host));
  dials.push(options.host);
  return original({...options,host:"127.0.0.1",port:(options.host===ips[0]?silent:server).address().port});
};
syncBuiltinESMExports();
try {
  const v2=await loadGuideExample("v2-api-submit-example"), mixed=await loadGuideExample("v1-lab-api-submit-example");
  const key="offline-only", shared=await v2.useAlchemyKeepAlive();
  await mixed.useAlchemyKeepAlive(shared);
  const v1=mixed.prepareV1Image("s1","offline");
  assert.equal((await mixed.submitSavedTask(base,key,v1)).id,"j1");
  for (const direct of [true,false]) {
    assert.equal(await v2.submitV2Task(base,key,v2.prepareV2Task(null,"offline"),{direct}),"r1");
  }
  assert.equal((await mixed.submitSavedTask(base,key,mixed.prepareLabSession("offline","style1"))).session.id,"lab_1");
  assert.deepEqual(dials.slice(0,2),ips);
  assert.equal(dials.filter(ip=>ip===ips[0]).length,1);
  assert.equal(seen.length,8);
  for(let i=0;i<8;i+=2) {
    assert.equal(seen[i][0],"POST");assert.equal(seen[i+1][0],"GET");
    assert.ok(seen[i][2] && seen[i+1][1].endsWith(seen[i][2]));
  }
  const v3 = await import("data:text/javascript;base64," + Buffer.from(apiGenerationExample(base)).toString("base64"));
  await v3.useAlchemyKeepAlive(shared);
  const opts = {taskFile:"offline-order.json",apiKey:key,verifiedAccount:{user_id:1,surfaces:["v3"]}};
  for (const mode of ["--generate","--resume"]) {
    const [file] = await v3.runV3({...opts,mode});
    assert.deepEqual(readFileSync(file),png);
    assert.deepEqual(seen.slice(8).filter(([m])=>m==="POST").map(([,p])=>p),
      [v3Root+"/projects",v3Root+"/projects/p1/jobs"]);
  }
  assert.equal(downloads,3);
  for (const i of [8,10]) assert.ok(seen[i][2] && seen[i+1][1].endsWith(seen[i][2]));
  console.log("V3 lost project + job acknowledgements, truncated download and resume passed");
  console.log("Verified standby TLS, exact Host, original receipts and no HTTP on losing socket");
} finally {
  tls.connect=original;
  net.Socket.prototype.connect=netConnect;
  syncBuiltinESMExports();
  silent.close();server.close();server.closeAllConnections();
  for(const s of waiting)s.destroy();
}
