// Server-only. Get actor from authentication and apiKey from server settings.
// No POST, polling loop, implicit settlement, user-supplied URL or cache fallback.
import { openOrder } from "./ownership.mjs";
import { BASE_URL, alchemyJson, labSessionId, originalRequest,
  outputMismatch, readOriginal } from "./v3.mjs";
import { recoverV1Task, recoverLabTask } from "./v1-lab.mjs";
import { recoverV2Receipt } from "./v2.mjs";

const v3 = "/api/v3/creative-agent";
const validId = x => typeof x === "string" && /^(?!alk_|awb_)[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(x);
function check(ok) {
  if (!ok) throw new Error("order_not_verified · Check the original receipt. Do not resubmit.");
}

// Lab can deliver successful items alongside a terminal error. Never treat
// a billing hold or another session as a partial delivery.
async function labRead(promise) {
  try { return await promise; }
  catch (e) {
    if (e.diagnostic?.stage === "settlement" || e.result?.session?.status !== "partial_success") throw e;
    return e.result;
  }
}

async function recoverMissing(key, row) {
  const { product, submissionKey, parentId, operationId } = row;
  if (product === "v1") {
    check(validId(parentId) && Buffer.byteLength(submissionKey) <= 3072);
    const receipt = await recoverV1Task(BASE_URL,key,{ path:"/v1/image/jobs",
      body:JSON.stringify({ session_id:parentId, idempotency_key:submissionKey }) });
    return {taskId:receipt.job_id};
  }
  if (product === "v2") {
    const kind = row.kind ?? "creative_run";
    const r = await recoverV2Receipt(BASE_URL,key,{key:submissionKey},kind);
    return {taskId:kind === "image_job" ? r.job_id : r.run_id};
  }
  if (product === "lab") {
    const data = await labRead(recoverLabTask(BASE_URL,key,{headers:{"Idempotency-Key":submissionKey}}));
    const taskId = labSessionId(data);
    check(taskId);
    return { taskId };
  }
  check(product === "v3" && validId(parentId));
  // A saved operation is resolved by /order-ownership itself. An incomplete
  // operation stays unbound. Do not query a route that starts planning.
  if (operationId != null) {
    check(validId(operationId));
    return { operationId };
  }
  const receipt = await alchemyJson(BASE_URL,key,v3+"/projects/"+parentId+"/job-submissions/"+submissionKey,
    {stage:"receipt"});
  check(receipt.project_id === parentId && validId(receipt.operation_id) && validId(receipt.job_id));
  return {taskId:receipt.job_id, operationId:receipt.operation_id};
}

export function labPaths(data, expected, onFailure) {
  const check = ok => { if (!ok) throw new Error("invalid_schema · Lab session / variant / output mismatch."); };
  check(labSessionId(data, expected));
  check(Array.isArray(data.session.variants) && Array.isArray(data.board?.groups ?? []));
  const cards = new Map(), variants = new Set(), outputs = new Set();
  for (const group of data.board?.groups || []) {
    check(Array.isArray(group?.cards));
    for (const card of group.cards) {
      check(validId(card?.variant_id) && !cards.has(card.variant_id));
      cards.set(card.variant_id, card);
    }
  }
  const paths = [];
  for (const variant of data.session.variants || []) {
    if (variant.id != null) {
      check(validId(variant.id) && !variants.has(variant.id));
      variants.add(variant.id);
    }
    if (variant.status === "failed") {
      onFailure?.(variant);
      continue;
    }
    if (variant.status && variant.status !== "succeeded") continue;
    const asset = variant.asset, card = cards.get(variant.id);
    check(!asset?.job_id || !variant.provider_metadata?.job_id || asset.job_id === variant.provider_metadata.job_id);
    const ids = [asset?.output_id, card?.output_id].filter(id => id != null);
    for (const path of [asset?.url, card?.image_url]) {
      if (!path) continue;
      let url;
      try { url = new URL(path, BASE_URL); } catch { check(false); }
      check(url.origin === new URL(BASE_URL).origin && !url.username && !url.password);
      ids.push(/^\/(?:v1|api\/lab)\/outputs\/([A-Za-z0-9_-]+)\/(?:download|preview|thumbnail)$/.exec(url.pathname)?.[1]);
    }
    const [id] = ids;
    check(validId(id) && ids.every(value => value === id) && !outputs.has(id));
    outputs.add(id);
    paths.push("/api/lab/outputs/" + id + "/download");
  }
  return paths;
}

function verifyV3(data, order) {
  check(data && typeof data === "object");
  for (const source of [data,data.metadata,data.metadata?.current_operation]) {
    if (source?.project_id != null) check(source.project_id === order.parentId);
    if (source?.job_id != null) check(source.job_id === order.taskId);
    if (source?.operation_id != null) check(source.operation_id === order.operationId);
  }
}

// Return a safe projection only after validating the complete set. A task
// reference in a download error is diagnostic context, never proof of ownership.
async function inspect({ apiKey, actor, orderId, store }) {
  const {order, recheck} = await openOrder({apiKey,actor,orderId,store},recoverMissing);
  const {product,taskId,kind} = order;
  const get = path => alchemyJson(BASE_URL,apiKey,path,{taskId});
  const outputs = new Map();
  function add(path, declared) {
    const {evidence} = originalRequest(BASE_URL,path,product,taskId);
    const id = evidence.output_id;
    check(!outputs.has(id) && (declared == null || declared === id));
    outputs.set(id,path);
  }
  let status;
  if (product === "lab") {
    const data = await labRead(get("/api/lab/rare-style-explorer/sessions/"+taskId));
    check(labSessionId(data,taskId));
    status = data.session.status;
    if (["completed","partial_success"].includes(status))
      for (const path of labPaths(data,taskId)) add(path);
  } else if (product === "v3") {
    const path = v3+"/jobs/"+taskId;
    const job = await get(path+"?read_only=true&view=compact");
    verifyV3(job,order);
    check(job.job_id === taskId);
    status = job.status;
    if (job.metadata?.delivery_settling || job.metadata?.image_billing?.status === "pending") status="finalizing";
    if (["generated","selected","completed"].includes(status)) {
      await recheck();
      const result = await get(path+"/export");
      verifyV3(result,order);
      verifyV3(result.manifest,order);
      const images = result.manifest.generated_assets;
      check(Array.isArray(images) && images.length);
      for (const asset of images) {
        verifyV3(asset,order);
        add(asset.download_url,asset.output_id);
      }
    }
  } else {
    const v1 = product === "v1", single = kind === "image_job";
    const path = v1 ? "/v1/image/jobs/"+taskId+"?read_only=true" :
      single ? "/api/v2/image/jobs/"+taskId : "/api/v2/creative/runs/"+taskId+"?view=compact";
    const data = await get(path);
    if (v1) check(data.id === taskId && (data.session_id == null || data.session_id === order.parentId));
    else check((single ? data.job_id : data.run_id) === taskId);
    status = data.status;
    if (status === (v1 ? "ready" : "completed")) {
      const jobs = v1 || single ? [data] : data.generation_jobs;
      check(!outputMismatch(BASE_URL,product,single ? data.run_id : taskId,jobs));
      for (const job of jobs) for (const asset of job.outputs) add(asset.url,v1 ? asset.id : asset.output_id);
    }
  }
  check(validId(status));
  await recheck();
  return {order, status, outputs, recheck};
}

export async function readOrder(options) {
  const {order,status,outputs} = await inspect(options);
  return {product:order.product,taskId:order.taskId,status,outputIds:[...outputs.keys()]};
}

export async function downloadOrderOriginal({apiKey, actor, orderId, store}, outputId) {
  check(validId(outputId));
  const {order,outputs,recheck} = await inspect({apiKey, actor, orderId, store});
  check(outputs.has(outputId));
  const file = await readOriginal(apiKey,outputs.get(outputId),order.product,order.taskId);
  await recheck();
  return file;
}
