import { readFileSync } from "node:fs";
import vm from "node:vm";
import { webcrypto } from "node:crypto";
import assert from "node:assert/strict";
import { test } from "node:test";

const source = path => readFileSync(new URL("../src_skeleton/app/" + path, import.meta.url), "utf8").replaceAll("\r", "");
const noop = () => {};
const queued = {run_id:"original", status:"queued"};
const done = {...queued, status:"completed"};
const lib = source("static/task-submission.js");

for (const file of ["static/app.js", "mobile_static/mobile.js"]) {
  const js = source(file);
  function setup(responses, storage=new Map(), user=17) {
    const extract = name => {
      const {index} = js.match(new RegExp("^(?:async )?function " + name + "\\(", "m"));
      return js.slice(index, js.indexOf("\n}", index)+2);
    };
    const calls=[], waits=[];
    const env=vm.createContext({
      crypto:webcrypto, v2ApiBase:"/api/v2", v2RunLongWaitAttempt:120, v2State:{}, els:{v2TraceId:{}},
      sessionStorage:{getItem:k=>storage.get(k), setItem:(k,v)=>storage.set(k,v), removeItem:k=>storage.delete(k)},
      getVeyraToken:()=>"session-"+user, v2ErrorMessageFromPayload:()=>"offline",
      handleVeyraUnauthorized:noop, updateV2ProgressFromRun:noop, setV2Progress:noop,
      shouldShowV2ProfessionalProgress:()=>true, renderV2Run:noop, syncAlchemySettlement:(_p,r)=>!!r.paused,
      withRequestDeadline:fn=>fn(new AbortController().signal), readWithTimeout:(load,path)=>load(path),
      v2Delay:async ms=>{waits.push(ms);if(waits.length>10) throw Error("Infinite loop");},
      fetch:async (path,opts)=>{
        calls.push([opts.method,path]);
        const value = responses.shift();
        if (typeof value === "function") return value(env);
        if (value instanceof Error) throw value;
        return Response.json(value||{}, typeof value?.code==="number" ? {
          status:value.code, headers:{"Retry-After":value.after || ""}
        } : {});
      }
    });
    vm.runInContext(lib+"\n"+["submitV2Run","v2Request","v2IsTerminalRun","pollV2Run"].map(extract).join("\n"),env);
    env.AlchemyReceipts.bind(user,env.getVeyraToken);
    const run = async () => {
      const pending = env.AlchemyReceipts.pending("v2",env.getVeyraToken);
      const initial=await env.submitV2Run(pending?null:{user_prompt:"secret"}, pending, true);
      return env.pollV2Run(initial.run_id, {}, initial, !pending);
    };
    return {calls,waits,storage,env,run};
  }

  test(file+" pauses an uncertain original instead of starting or polling indefinitely",async()=>{
    const original = setup([queued, {...queued, status:"pending_confirmation"}]);
    await assert.rejects(original.run(), e=>e.pollPaused===true);
    assert.equal(original.calls.length,2);
    assert.deepEqual([...original.storage.values()],["run:original"]);
    const reopened = setup([{...queued, status:"pending_confirmation"}], original.storage);
    await assert.rejects(reopened.run(), e=>e.pollPaused===true);
    assert.deepEqual(reopened.calls.map(c=>c[0]),["GET"]);
  });

  for (const [code,limit] of [[401,1],[403,1],[404,3],[422,1],[429,5],[503,5],[502,5],[0,5]]) {
    test(file+" pauses on "+code+" and restores the same run across reload without a POST",async()=>{
      const error=code ? {code} : new DOMException("network", "TimeoutError");
      const first=setup([queued,...Array(10).fill(error)]);
      await assert.rejects(first.run(),e=>e.pollPaused===true);
      assert.equal(first.calls.length,1+limit);
      assert.deepEqual([...first.storage.values()],["run:original"]);
      assert.equal(setup([],first.storage,18).env.AlchemyReceipts.pending("v2",()=>"session-18"),null);
      const next=setup([{code:404}],first.storage);
      await assert.rejects(next.run(), e=>e.pollPaused===true);
      assert.deepEqual(next.calls,[["GET","/api/v2/creative/runs/original"]]);
      const restored=setup([done],first.storage);
      assert.equal((await restored.run()).status,"completed");
      assert.deepEqual(restored.calls,next.calls);
      assert.equal(first.storage.size,0);
    });
  }
  test(file+" follows Retry-After seconds and HTTP dates, resets the backoff after success",async()=>{
    const after = new Date(Date.now()+16000).toUTCString();
    const task = setup([queued,{code:429,after:"11"},{code:503,after},queued,{code:503},done]);
    assert.equal((await task.run()).status,"completed");
    assert.ok(task.waits[1]>=11000 && task.waits[2]>=14000);
    assert.ok(task.waits[4] < 5000);
    assert.equal(task.calls.filter(([method])=>method==="POST").length,1);
  });
  for (const [name,steps,count] of [
    ["settlement at admission",[{...done, paused:true}],1],
    ["settlement while polling",[queued,{...done,paused:true}],2],
    ["receipt mismatch",[queued,{...done,run_id:"other"}],2],
    ["missing after a valid read",[queued,queued,{code:404}],3],
    ["owner changes before response",[queued,env=>{env.AlchemyReceipts.bind(18,env.getVeyraToken); return Response.json(done);}],2],
  ]) test(file+" stops on "+name,async()=>{
    const task=setup(steps);
    await assert.rejects(task.run(),e=>e.pollPaused===true);
    assert.equal(task.calls.length,count);
    assert.deepEqual([...task.storage.values()],["run:original"]);
  });
}
