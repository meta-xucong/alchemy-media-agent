import assert from "node:assert/strict";
import https from "node:https";
import net from "node:net";
import { gzipSync } from "node:zlib";
import { readFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";
import { loadGuideExample, apiGenerationExample } from "../scripts/developer_api_examples.mjs";
import { originalResponse, png } from "./original_fixture.mjs";

const calls = [], sockets = new Map();
const key = "private-test-key";
function reply(req, res) {
  const socket = req.socket;
  if (!sockets.has(socket)) sockets.set(socket, sockets.size + 1);
  // No keep-alive hint. The server itself leaves idle connections open.
  res.setHeader("Connection","keep-alive");
  calls.push({socket:sockets.get(socket),path:req.url,method:req.method,encoding:req.headers["accept-encoding"]});
  if (req.url === "/control") return res.end("{}");
  if (req.url === "/hint") {
    res.setHeader("Keep-Alive","timeout=60");
    return res.end("{}");
  }
  assert.equal(req.headers.authorization, "Bearer " + key);
  if (req.url.includes("/outputs/")) {
    for (const [k,v] of originalResponse().headers) res.setHeader(k,v);
    res.setHeader("Content-Length",png.length);
    if (calls.filter(x => x.path.includes("/outputs/")).length === 1) {
      res.write(png.subarray(0,10));
      setTimeout(() => socket.destroy(), 10);
      return;
    }
    return res.end(png);
  }
  if (req.method === "POST") {
    req.resume();
    req.on("end", () => socket.destroy()); // receipt lost after acceptance
    return;
  }
  if (req.url.includes("submissions/")) return res.end('{"session_id":"session1"}');
  res.setHeader("Content-Encoding","gzip");
  res.end(gzipSync('{"run_id":"run_secret","status":"generating"}'));
}
const tls = {cert:readFileSync("cert.pem"), key:readFileSync("key.pem")};
const server = https.createServer(tls, reply), hint = https.createServer(tls, reply);
server.keepAliveTimeout = hint.keepAliveTimeout = 60000;
async function start(s) {
  await new Promise(resolve => s.listen(0, "127.0.0.1", resolve));
  return "https://127.0.0.1:" + s.address().port;
}
const base = await start(server), hinted = await start(hint);
try {
  const v2 = await loadGuideExample("v2-api-submit-example");
  const mixed = await loadGuideExample("v1-lab-api-submit-example");
  const v3 = await import("data:text/javascript;base64," + Buffer.from(apiGenerationExample(base)).toString("base64"));
  const control = async () => {
    const response = await fetch(base + "/control");
    assert.equal(response.headers.get("Keep-Alive"),null);
    return response.text();
  };
  // Collect the stock fetch control in parallel with the same five-second interval.
  await control();
  const pool = await v3.useAlchemyKeepAlive();
  await v2.useAlchemyKeepAlive(pool);
  await mixed.useAlchemyKeepAlive(pool);
  await (await fetch(hinted + "/hint")).text();
  await v3.alchemyJson(base, key, "/private-path");
  await sleep(5200);
  await control();
  await v2.readV2Task(base, key, "run_secret");
  await (await fetch(hinted + "/hint")).text();
  const [a,h,b,c,d,i] = calls;
  console.log("Across 5.2s idle, stock fetch connections", new Set([a.socket,c.socket]).size,
    "with hint",new Set([h.socket,i.socket]).size,"kit connections", new Set([b.socket,d.socket]).size);
  assert.equal(b.socket,d.socket);
  assert.equal(h.socket,i.socket);
  assert.match(b.encoding,/gzip/);
  await assert.rejects(v3.alchemyJson(base.replace("://","://user@"), key, "/private-path"), /HTTPS/);
  assert.equal((await mixed.submitSavedTask(base, key, mixed.prepareV1Session())).id, "session1");
  assert.equal(calls[6].socket, d.socket);
  assert.notEqual(calls[7].socket, d.socket);
  const image = await v2.downloadV2Original(base,key,"/api/v2/outputs/example/download","run_secret");
  assert.deepEqual(image.data, png);
  assert.deepEqual(calls.slice(6).map(c => c.method), ["POST","GET","GET","GET"]);
  assert.equal(calls[7].socket,calls[8].socket);
  assert.notEqual(calls[8].socket,calls[9].socket);

  // TCP succeeds, but the peer never completes TLS. No HTTP request can be sent.
  const stalled = [];
  const silent = net.createServer(socket => { stalled.push(socket); socket.resume(); });
  try {
    const address = await start(silent);
    const begin = performance.now();
    await assert.rejects(v3.alchemyJson(address,key,"/private-path",{method:"POST"}), error => {
      assert.equal(error.diagnostic.network_phase, "tls");
      assert.equal(error.diagnostic.network_code, "ETIMEDOUT");
      assert.equal(error.diagnostic.http_status, null);
      assert.equal(error.diagnostic.code, "timeout");
      return true;
    });
    assert.equal(stalled.length,1);
    console.log("TLS timeout after TCP connect (ms)", Math.round(performance.now()-begin));
  } finally {
    silent.close();
    for (const socket of stalled) socket.destroy();
  }
} finally {
  for (const s of [server,hint]) { s.close(); s.closeAllConnections(); }
}
