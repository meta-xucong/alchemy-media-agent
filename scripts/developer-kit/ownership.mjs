// Server-side only. Account evidence never identifies a shared account's end customer.
import { createHash } from "node:crypto";
import { BASE_URL, alchemyJson, labId } from "./v3.mjs";

const roots = { v1: "/v1", v2: "/api/v2", v3: "/api/v3/creative-agent", lab: "/api/lab" };
const id = s => typeof s === "string" && /^(?!alk_|awb_)[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}$/.test(s);
const uuid = s => typeof s === "string" && /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(s);
const present = s => typeof s === "string" && s.length > 0 && s.trim() === s;
function requireProof(ok) {
  if (!ok) throw new Error("order_not_verified · Keep the original order. Check server records. Do not resubmit.");
}

function identity(row) {
  requireProof(row?.origin === BASE_URL && typeof row.product === "string" && Object.hasOwn(roots, row.product) && id(row.taskId));
  const taskId = row.product === "lab" ? labId(row.taskId) : row.taskId;
  return { origin: BASE_URL, product: row.product, taskId };
}

function checkAccount(account, row) {
  requireProof(Number.isSafeInteger(account?.user_id) && account.user_id > 0 &&
    Array.isArray(account.surfaces) && account.surfaces.includes(row.product) &&
    (row.owner == null || row.owner === account.user_id));
}

async function prove(apiKey, row) {
  const { product, taskId } = row;
  const { parentId, operationId, submissionKey: key } = row;
  const history = row.proof === "history";
  const pending = product === "v3" && !history && id(operationId) && (taskId == null || taskId === "");
  // No task ID is acceptable only in a private pre-assignment V3 receipt.
  const target = pending ? null : identity(row);
  requireProof(history ? key == null : (row.proof == null || row.proof === "key") &&
    (product === "v1" ? typeof key === "string" && key.length > 0 : uuid(key)));
  const expected = { verified: true, product, proof: history ? "history" : "key" };
  const query = new URLSearchParams({ proof: expected.proof });
  if (target) query.set("task_id", expected.task_id = target.taskId);
  if (product === "v1" || product === "v3") {
    requireProof(id(parentId));
    query.set("parent_id", expected.parent_id = parentId);
  } else requireProof(parentId == null);
  if (product === "v2") {
    const kind = row.kind ?? "creative_run";
    requireProof(["creative_run", "revision_run", "image_job"].includes(kind));
    query.set("kind", expected.kind = kind);
  } else requireProof(row.kind == null);
  if (operationId != null || product === "v3" && history) {
    requireProof(product === "v3" && id(operationId));
    query.set("operation_id", expected.operation_id = operationId);
  }
  const headers = {};
  if (!history) {
    const encoded = product === "v1" ? Buffer.from(key, "utf8").toString("base64url") : key;
    requireProof(encoded.length <= 4096);
    headers["X-Alchemy-Order-Key"] = encoded;
  }
  // Never substitute a status read or latest task for the original receipt.
  const response = await alchemyJson(BASE_URL, apiKey, roots[product] + "/order-ownership?" + query,
    { headers, stage: "receipt" });
  const result = product === "lab" ? {...response, task_id:labId(response.task_id)} : response;
  requireProof(Object.entries(expected).every(([name, value]) => result[name] === value));
  if (product === "v3") requireProof(id(result.operation_id) && id(result.task_id));
  return result;
}

// actor comes from the authenticated backend session. Only orderId comes from the browser.
// load() checks the immutable original customer link. ownersOf() must cover ALL tenants.
// bindOwner() is a conditional update under the same uniqueness constraint. See README.
export async function authorizeOrder(options) {
  return (await openOrder(options)).order;
}

export async function openOrder({ apiKey, actor, orderId, store }, recoverMissing) {
  const scope = Object.freeze({ tenantId: actor?.tenantId, customerId: actor?.customerId, orderId });
  requireProof(Object.values(scope).every(present));
  const sameScope = item => Object.keys(scope).every(k => item?.[k] === scope[k]);
  const unique = claims => Array.isArray(claims) && claims.length === 1 && sameScope(claims[0]);
  async function load(allowMissing = false) {
    const row = await store.load(scope);
    requireProof(sameScope(row) && Number.isSafeInteger(row.version) && row.version >= 0);
    const copy = Object.freeze({ ...row });
    requireProof(copy.origin === BASE_URL && Object.hasOwn(roots, copy.product));
    if (copy.taskId == null || copy.taskId === "") {
      requireProof(allowMissing && recoverMissing && Number.isSafeInteger(copy.owner) && copy.owner > 0 &&
        (copy.proof == null || copy.proof === "key") && typeof store.bindTask === "function" &&
        typeof store.ownersOfSubmission === "function" &&
        (copy.product === "v1" ? typeof copy.submissionKey === "string" && copy.submissionKey : uuid(copy.submissionKey)));
    } else requireProof(unique(await store.ownersOf(identity(copy))));
    if (copy.submissionKey != null && store.ownersOfSubmission)
      requireProof(unique(await store.ownersOfSubmission(copy)));
    return copy;
  }
  const saved = await load(true);
  const account = await alchemyJson(BASE_URL, apiKey, "/api/access/capabilities");
  checkAccount(account, saved);
  const missing = !saved.taskId;
  const original = { ...saved };
  if (missing) {
    const recovered = await recoverMissing(apiKey, saved);
    original.taskId = recovered.taskId;
    if (saved.product === "v3") {
      requireProof(!saved.operationId || saved.operationId === recovered.operationId);
      original.operationId = recovered.operationId;
    }
  }
  const receipt = await prove(apiKey, original);
  if (missing) {
    original.taskId = receipt.task_id;
    if (original.product === "v3") original.operationId = receipt.operation_id;
  }
  const link = Object.freeze(identity(original));
  // owner can be stamped BEFORE submission. It proves the account, not the
  // task. This passive GET is mandatory for bound orders and cache hits too.
  if (missing) {
    const claims = await store.ownersOf(link);
    requireProof(Array.isArray(claims) && (!claims.length || unique(claims)));
    if (!claims.length) {
      const won = await store.bindTask(scope, saved.version, saved.owner, link, original.operationId);
      // Concurrent lookups may converge only on the exact same receipt below.
      requireProof(won === true || won === false);
    }
  } else if (original.owner == null) {
    requireProof(await store.bindOwner(scope, original.version, account.user_id, link) === true);
  }
  // Do not serve cached files if the row was replaced or reassigned while awaiting the network.
  const current = await load();
  const fields = ["origin", "product", "taskId", "parentId", "operationId", "kind", "submissionKey", "proof"];
  requireProof(current.owner === account.user_id &&
    (missing ? current.version === saved.version + 1 :
      original.owner == null ? current.version > original.version : current.version === original.version) &&
    fields.every(k => current[k] === original[k]));
  // Stable across key rotation. Old files without a matching scope must miss.
  const cacheScope = createHash("sha256").update(JSON.stringify([
    "alchemy/order/1", scope.tenantId, scope.customerId, orderId, current.version,
    link.origin, account.user_id, link.product, link.taskId, receipt.parent_id,
    receipt.operation_id, receipt.kind, receipt.proof,
  ])).digest("hex");
  const order = Object.freeze({ ...link, owner: account.user_id, version: current.version, cacheScope,
    ...(original.parentId != null && { parentId: original.parentId }),
    ...(original.product === "v3" && { operationId: receipt.operation_id }),
    ...(original.product === "v2" && { kind: original.kind ?? "creative_run" }) });
  async function recheck() {
    const latest = await load();
    requireProof(latest.owner === order.owner && latest.version === order.version &&
      fields.every(k => latest[k] === current[k]));
  }
  return { order, recheck };
}

// Use an output ID selected from the verified task, never the browser's path.
export function originalCacheKey(order, outputId) {
  requireProof(/^[0-9a-f]{64}$/.test(order?.cacheScope) && id(outputId));
  return "alchemy:original:" + order.cacheScope + ":" + outputId;
}

// A perfectly valid receipt can belong to a different directory. Check the
// outer request before establishing a baseline, including on already owned orders.
function privateBody(raw) {
  let data;
  try { data = JSON.parse(raw); } catch { requireProof(false); }
  requireProof(data && typeof data === "object" && !Array.isArray(data));
  return data;
}

export async function checkPrivateInputs(saved, request, projectId, upload, apiKey) {
  const original = saved.original;
  const agree = (valid, ...values) => {
    const supplied = values.filter(value => value !== undefined);
    requireProof(supplied.every(value => valid(value) && JSON.stringify(value) === JSON.stringify(supplied[0])));
  };
  const text = s => typeof s === "string";
  const assets = a => Array.isArray(a) && a.every(id);
  const uploaded = upload == null ? undefined : [upload.asset_id];
  if (saved.product === "v1") {
    const image = privateBody(request.body);
    requireProof((request.path === undefined || request.path === "/v1/image/jobs") && id(image.session_id));
    agree(text, original.prompt, image.prompt);
    agree(assets, original.assetIds, image.asset_ids, uploaded);
    agree(id, original.sessionId, original.session_id, original.session?.id, image.session_id);
    const session = original.session;
    if (session?.headers?.["Idempotency-Key"] !== undefined) {
      const key = session.headers["Idempotency-Key"];
      requireProof(uuid(key) && session.path === "/v1/sessions");
      const parent = await alchemyJson(BASE_URL, apiKey, "/v1/session-submissions/" + key, {stage:"receipt"});
      requireProof(parent.session_id === image.session_id);
    }
  } else if (saved.product === "v3") {
    const project = privateBody(request.projectBody), job = privateBody(request.jobBody);
    agree(text, original.prompt, project.user_goal, job.user_input);
    agree(assets, original.assetIds, project.uploaded_asset_ids, job.uploaded_asset_ids, uploaded);
    agree(id, original.projectId, original.project_id, project.project_id, job.project_id,
      job.metadata?.project_id, job.auto_generate?.metadata?.project_id, projectId);
    agree(id, project.primary_template_id, job.template_id);
    agree(uuid, original.projectKey, request.projectKey);
    agree(uuid, original.jobKey, request.jobKey);
  }
}

// Only for private, single-operator CLI folders. Shared services must use authorizeOrder.
// Keep the original files byte-for-byte. A create-only sidecar pins the verified snapshot.
export async function verifyPrivateFolder({ saved, account, apiKey, load, remember }) {
  requireProof(saved?.origin === BASE_URL && saved.owner == null && saved.original && Object.keys(saved).every(k =>
    ["origin", "owner", "product", "original", "keyFingerprint", "apiKeyFingerprint"].includes(k)));
  checkAccount(account, saved);
  const row = { origin: saved.origin, product: saved.product };
  let request = saved.original, receipt, project;
  if (row.product === "v3") {
    request = await load("v3");
    project = await load("v3", ".project");
    receipt = await load("v3", ".job");
    requireProof(request?.baseUrl === BASE_URL && (request.owner == null || request.owner === account.user_id) &&
      uuid(request.projectKey) && request.projectKey === project?.key && request.jobKey === receipt?.key &&
      request.projectBody && request.jobBody && project?.data && project.data === receipt?.data?.projectId);
    Object.assign(row, { taskId: receipt.data.jobId, operationId: receipt.data.operationId,
      parentId: project.data, submissionKey: request.jobKey });
  } else {
    receipt = await load("receipt");
    if (row.product === "v1") {
      request = await load("image");
      const body = privateBody(request?.body);
      row.parentId = body.session_id;
      row.submissionKey = body.idempotency_key;
    } else row.submissionKey = row.product === "v2" ? request.key : request.headers?.["Idempotency-Key"];
    requireProof(receipt && row.submissionKey && row.submissionKey === receipt.submission);
    row.taskId = receipt.id;
  }
  const digest = createHash("sha256").update(JSON.stringify([saved, request, project, receipt])).digest("hex");
  const previous = await load("verified-owner");
  if (previous) requireProof(previous.owner === account.user_id && previous.digest === digest);
  await checkPrivateInputs(saved, request, project?.data, await load("upload"), apiKey);
  const verified = await prove(apiKey, row);
  if (row.product === "v3") {
    const parent = await alchemyJson(BASE_URL, apiKey,
      "/api/v3/creative-agent/project-submissions/" + request.projectKey, {stage:"receipt"});
    requireProof(parent.project_id === row.parentId);
  }
  const stamp = { ...identity({ ...row, taskId: verified.task_id }), owner: account.user_id, digest };
  if (previous) requireProof(Object.keys(stamp).every(k => previous[k] === stamp[k]));
  else await remember("verified-owner", stamp);
  if (row.product === "v3") {
    // Use this completed job directly. Never poll a planning route that could start generation.
    receipt = { ...receipt, data: { ...receipt.data, jobId: verified.task_id, operationId: verified.operation_id } };
  }
  return { verified, request, receipt, project };
}
