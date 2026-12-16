import { readFileSync } from "node:fs";
import vm from "node:vm";
import { webcrypto } from "node:crypto";
import assert from "node:assert/strict";
import { test } from "node:test";

const read = path => readFileSync(new URL("../src_skeleton/app/" + path, import.meta.url), "utf8").replaceAll("\r", "");
const library = read("static/task-submission.js");
const keyPattern = /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/;
const noop = () => {};
const ok = payload => ({ok: true, json: async () => payload});
const response = status => ({ok: false, status, text: async () => "{}"});
const lab = {session: {id:"lab_result"}, board:{status:"queued"}};

for (const file of ["static/app.js", "mobile_static/mobile.js"]) {
  const source = read(file);
  function setup(fetch, storage = new Map(), owner = 17) {
    const extract = name => {
      const {index} = source.match(new RegExp("^(?:async )?function " + name + "\\(", "m"));
      return source.slice(index, source.indexOf("\n}", index)+2);
    };
    const notices = [];
    const env = vm.createContext({
      crypto:webcrypto, fetch, token:"private-" + owner, getVeyraToken:() => env.token,
      sessionStorage:{getItem:k => storage.get(k), setItem:(k,v) => storage.set(k,v), removeItem:k => storage.delete(k)},
      els:{labIdeaInput:{value:"private prompt"},labProgress:{},v2TraceId:{}},
      state:{}, labState:{loaded:true,referenceAssets:[],selectedStyleIds:["style"],mode:"custom",seed:""},
      updateLabCountLabel:() => ({total:1,imagesPerStyle:1,canCover:true}),
      labProviderPreference:noop,labReferencePayload:() => [],setLabBusy:noop,stopLabPolling:noop,
      updateLabNotice:m=>notices.push(m), updateLabSessionState:m=>notices.push(m),
      ensureSharedProviderSettings:async()=>true, friendlyError:e=>e.message, renderLabIntentSummary:noop,
      renderLabBoard:noop,updateLabSessionFromPayload:noop,isLabTerminalStatus:()=>false,scheduleLabPolling:noop,
      v2ApiBase:"/api/v2",v2ErrorMessageFromPayload:()=>"rejected",
      v2Delay:async()=>{if(notices.length>8) throw Error("retry limit");},updateV2Notice:m=>notices.push(m),
      withRequestDeadline:fn=>fn(new AbortController().signal), notices,
    });
    vm.runInContext(library+"\n"+["runLabExploration","request","v2Request","submitV2Run"].map(extract).join("\n"), env);
    env.AlchemyReceipts?.bind(owner,env.getVeyraToken);
    return env;
  }

  test(file + " Lab: lost reply and a double click show no premature success, then GET only across refresh", async () => {
    const sent=[], storage=new Map();
    const offline=async(path,options)=>{sent.push({path,...options}); throw new TypeError("offline");};
    const first=setup(offline, storage);
    await Promise.all([first.runLabExploration(), first.runLabExploration()]);
    assert.equal(sent.filter(x=>x.method==="POST").length,1);
    const key=sent[0].headers["Idempotency-Key"];
    assert.match(key,keyPattern);
    assert.equal(first.labState.loading,false);
    assert.doesNotMatch(first.notices.join("")+first.els.labProgress.textContent,/已提交|排队中|失败/);
    assert.match(first.notices.join(""),/确认|查询/);
    assert.doesNotMatch(JSON.stringify([...storage]),/private/);
    await first.runLabExploration();
    assert.equal(sent.filter(x=>x.method==="POST").length,1);
    const refresh=setup(async(path,options)=>{sent.push({path,...options});return ok(lab);},storage);
    refresh.els.labIdeaInput.value="";
    await refresh.runLabExploration();
    assert.equal(refresh.labState.currentSession?.id,"lab_result");
    assert.equal(sent.length,4);
    for (const r of sent.slice(1)) {
      assert.equal(r.method,"GET");
      assert.equal(r.path,"/api/lab/rare-style-explorer/submissions/"+key);
    }
    assert.equal(storage.size,0);
  });

  test(file + " signed-in cold start resolves the owner before deciding to write",async()=>{
    const storage = new Map([["alchemy.receipt.v2.17", "c623e315-f4a8-4ba9-944a-11abe7c68a91"]]);
    const calls = [];
    const app = setup(async (path,options)=>{
      calls.push([path,options.method]);
      return ok({run_id:"original"});
    },storage);
    app.AlchemyReceipts.bind("",app.getVeyraToken);
    app.refreshVeyraAccount = async()=>{};
    await assert.rejects(app.submitV2Run({user_prompt:"new form"}));
    assert.equal(calls.length,0);
    app.refreshVeyraAccount = async()=>app.AlchemyReceipts.bind(17,app.getVeyraToken);
    const receipt = await app.submitV2Run({user_prompt:"new form"});
    assert.equal(receipt.run_id,"original");
    assert.deepEqual(calls,[["/api/v2/creative/submissions/c623e315-f4a8-4ba9-944a-11abe7c68a91","GET"]]);
  });

  test(file + " V2 deadline, mutated form and declined storage still preserve the first action",async()=>{
    const body={user_prompt:"keep this",output:{count:1}};
    const sent=[];
    const app=setup(async (path,options)=>{
      sent.push({path,...options});
      if(sent.length===1) {
        body.output.count=8;
        throw new DOMException("deadline","TimeoutError");
      }
      if(sent.length===2) return response(404);
      if(sent.length===3) return response(503);
      return ok({run_id:"original"});
    });
    Object.defineProperty(app,"sessionStorage",{ get:()=>{throw new Error("unavailable");} });
    await assert.rejects(app.submitV2Run(body), e=>e.pendingReceipt===true);
    const restored=await app.submitV2Run(body);
    assert.equal(restored.run_id,"original");
    assert.deepEqual(sent.map(x=>x.method),["POST","GET","POST","GET"]);
    assert.equal(sent[0].body,sent[2].body);
    assert.equal(JSON.parse(sent[2].body).output.count,1);
    assert.equal(sent[0].headers["Idempotency-Key"],sent[2].headers["Idempotency-Key"]);
    assert.equal(sent[1].path,sent[3].path);
  });

  for(const product of ["lab","v2"]) {
    const payload = product==="lab" ? lab : {run_id:"run_result"};
    const submit = app => product==="lab" ? app.runLabExploration() : app.submitV2Run({user_prompt:"private prompt"});
    test(file+" "+product+" only repeats the frozen body after a missing receipt, then allows a new action",async()=>{
      const sent=[];
      const app=setup(async(path,options)=>{
        sent.push({path,...options});
        if(sent.length===1) return ok({}); // malformed acknowledgement
        if(sent.length===2) return response(404);
        return ok(payload);
      });
      await submit(app);
      assert.deepEqual(sent.map(x=>x.method),["POST","GET","POST"]);
      const key=sent[0].headers["Idempotency-Key"];
      assert.match(key,keyPattern);
      assert.ok(sent[1].path.endsWith("/submissions/"+key));
      assert.equal(sent[2].headers["Idempotency-Key"],key);
      assert.equal(sent[0].body,sent[2].body);
      app.labState.loading=false;
      await submit(app);
      assert.equal(sent.length,4);
      assert.notEqual(sent[3].headers["Idempotency-Key"],key);
    });
    test(file+" "+product+" changed account cannot replay or consume the first receipt",async()=>{
      const storage=new Map(), posts=[];
      const next=async(path,options)=>{posts.push(options); return ok(payload);};
      const first=setup(async(path,options)=>{
        posts.push(options);
        first.token="private-18";
        throw new TypeError("aborted");
      }, storage);
      await submit(first).catch(()=>{});
      assert.equal(posts.length,1);
      await submit(setup(next,storage,18));
      assert.equal(posts[1].method,"POST");
      assert.notEqual(posts[0].headers["Idempotency-Key"],posts[1].headers["Idempotency-Key"]);
      await submit(setup(next,storage,17));
      assert.equal(posts[2].method,"GET");
    });
    test(file+" "+product+" validation errors leave no pending order",async()=>{
      const storage=new Map(), requests=[];
      const app=setup(async(path,options)=>{requests.push(options); return response(422);},storage);
      await submit(app).catch(()=>{});
      assert.equal(storage.size,0);
      assert.equal(requests.length,1);
    });
  }
}
