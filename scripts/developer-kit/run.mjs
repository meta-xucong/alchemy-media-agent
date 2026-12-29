// Node 18+. All examples are offline unless an explicit action is supplied.
// Only --generate may upload or submit. Never put an API key in an argument or task file.
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { basename, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { randomUUID } from "node:crypto";
import { verifyPrivateFolder, checkPrivateInputs } from "./ownership.mjs";
import { BASE_URL, alchemyJson, saveImages, runV3, imageChoices, outputMismatch, useAlchemyKeepAlive, labId, labSessionId } from "./v3.mjs";
import { prepareV2Task, submitV2Task, recoverV2Task, waitV2Task, useAlchemyKeepAlive as useV2 } from "./v2.mjs";
import { prepareV1Session, prepareV1Image, prepareLabSession, submitSavedTask, recoverV1Task, recoverLabTask,
  useAlchemyKeepAlive as useV1Lab } from "./v1-lab.mjs";

const uploads = {
  v1: "/v1/assets", v2: "/api/v2/uploads",
  v3: "/api/v3/creative-agent/uploads", lab: "/api/lab/uploads"
};
const lab = "/api/lab/rare-style-explorer";
const products = Object.keys(uploads);
const usage = "node run.mjs <v1|v2|v3|lab> [--list [query] | --resume DIR | --generate DIR --prompt TEXT ...]";
const validId = x => typeof x === "string" && /^[A-Za-z0-9_-]{1,160}$/.test(x);
function requireValue(ok, message) {
  if (!ok) throw new Error(message);
}

function options(product, args) {
  const allowed = ["--prompt", "--image", "--rights", "--count", "--aspect-ratio"];
  if (product === "v2") allowed.push("--case", "--mode", "--notes", "--direct");
  if (product === "lab") allowed.push("--style");
  const input = {};
  while (args.length) {
    const flag = args.shift(), name = flag.slice(2);
    requireValue(allowed.includes(flag) && !Object.hasOwn(input, name), usage);
    const value = flag === "--rights" || flag === "--direct" ? true : args.shift();
    requireValue(value && value.toString().trim() && !value.toString().startsWith("--"), "Missing value for " + flag);
    input[name] = value;
  }
  requireValue(input.prompt, "Use --prompt TEXT for a new task.");
  requireValue(!input.case || (validId(input.case) && input.case !== "CASE_ID"), "Choose a valid --case from v2 --list.");
  requireValue(product !== "lab" || (validId(input.style) && input.style !== "STYLE_ID"), "Choose --style ID from lab --list.");
  requireValue(!input.image || input.rights, "Confirm image rights with --rights before uploading.");
  requireValue(input.image || !(input.mode || input.notes || input.rights), "Missing --image FILE.");
  requireValue(!input.mode || ["preserve", "extract_content", "style_only", "replace_slot"].includes(input.mode),
    "Expected --mode preserve, extract_content, style_only or replace_slot.");
  if (input.count !== undefined) {
    requireValue(/^[1-9][0-9]*$/.test(input.count), "Expected a positive integer for --count.");
    input.count = Number(input.count);
  }
  input.aspectRatio = input["aspect-ratio"];
  imageChoices(product, input);
  return input;
}

async function catalog(product, query, call) {
  if (product === "lab") {
    const data = await call(lab + "/styles", { stage: "catalog" });
    return data.styles.filter(s => s.is_enabled !== false &&
      [s.id, s.display_name, s.family, ...(s.tags || [])].join(" ").toLowerCase().includes(query.toLowerCase()))
      .map(s => [s.id, s.display_name]);
  }
  const rows = [];
  let cursor;
  for (let page = 0; page < 5; page++) {
    const data = await call("/api/v2/prompt-cases/search", { method: "POST", stage: "catalog",
      body: JSON.stringify({ query_text: query, limit: 24, cursor }) });
    rows.push(...data.cases.map(c => [c.case_id, c.title || c.name || ""]));
    if (!data.has_more) break;
    requireValue(data.next_cursor && data.next_cursor !== cursor, "Invalid case cursor.");
    cursor = data.next_cursor;
    if (page === 4) console.log("Showing up to 120 results. Narrow the search to see more.");
  }
  return rows.slice(0, 120);
}

async function upload(product, input, call, remember) {
  const bytes = await readFile(input.image);
  // Conservative limit for this example, not a service limit.
  requireValue(bytes.length <= 8 * 1024 * 1024, "Example accepts files up to 8 MiB.");
  const mime = bytes.subarray(0, 8).toString("hex") === "89504e470d0a1a0a" ? "image/png"
    : bytes.subarray(0, 3).toString("hex") === "ffd8ff" ? "image/jpeg"
    : bytes.toString("ascii", 0, 4) === "RIFF" && bytes.toString("ascii", 8, 12) === "WEBP" ? "image/webp" : "";
  requireValue(mime && input.rights, "Choose an authorized PNG, JPEG or WebP file.");
  const role = input.mode === "style_only" ? "style_reference" : "subject_reference";
  const ticket = { filename: basename(input.image), mime_type: mime, size_bytes: bytes.length };
  ticket[product === "v1" ? "declared_role" : "role"] = role;
  if (product === "v1" || product === "lab") ticket.consent = { user_confirmed_rights: true };
  const root = uploads[product];
  const created = await call(product === "v1" ? root + "/upload-url" : root,
    { stage: "upload-ticket", method: "POST", body: JSON.stringify(ticket) });
  const asset_id = created.asset_id;
  requireValue(validId(asset_id), "Invalid upload ID.");
  await remember("upload", { asset_id });
  const resource = root + "/" + asset_id;
  // Some rejected tickets still have an ID but no upload URL. Never send the
  // bytes unless the ticket authorizes this account's exact product route.
  const content = resource + "/content";
  requireValue(typeof created.upload_url === "string" && created.upload_url &&
    (!created.status || created.status === "upload_requested"),
    "Upload rejected for " + asset_id + ". Check file type, size and usage rights. No image sent.");
  requireValue([content, BASE_URL + content].includes(created.upload_url),
    "Upload URL mismatch for " + asset_id + ". Check the original account, product and ticket. No image sent.");
  const check = (record, status) => {
    const id = product === "v1" ? record.id : record.asset_id;
    requireValue(id === asset_id && record.status === status, "Check original upload " + asset_id + ". Expected " + status);
  };
  check(await call(content, { stage: "upload-bytes", method: "PUT",
    body: JSON.stringify({ content_base64: bytes.toString("base64"), mime_type: mime }) }), "stored");
  check(await call(resource + "/complete", { stage: "upload-confirm", method: "POST" }), "ready");
  check(await call(resource, { stage: "upload-check" }), "ready");
  return { asset_id, role };
}

async function prepare(product, input, call, remember) {
  if (product === "lab") {
    const entries = await catalog("lab", "", call);
    requireValue(entries.some(([id]) => id === input.style), "Unknown style. Check lab --list.");
  }
  const ref = input.image ? await upload(product, input, call, remember) : null;
  const ids = ref ? [ref.asset_id] : [];
  if (product === "v1") return { session: prepareV1Session(), assetIds: ids, prompt: input.prompt };
  if (product === "v3") return { assetIds: ids, prompt: input.prompt, projectKey:randomUUID(), jobKey:randomUUID() };
  if (product === "v2") {
    const refs = ref ? [{ ...ref, reference_mode: input.mode || "preserve", notes: input.notes }] : [];
    return prepareV2Task(input.case || null, input.prompt, refs, input);
  }
  return prepareLabSession(input.prompt, input.style, ref ? [ref] : [], input);
}

// Keep the original error contract of the copied example. A terminal response
// can carry both an accepted session ID and outputs that must be delivered.
async function labResult(promise) {
  try { return await promise; }
  catch (error) {
    if (!["partial_success","failed","cancelled","canceled"].includes(error.result?.session?.status)
        || error.diagnostic?.stage === "settlement") throw error;
    return error.result;
  }
}

function labImages(data, expected) {
  const check = ok => requireValue(ok, "invalid_schema · Lab session / variant / output mismatch. Check the original receipt.");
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
      const code = variant.error?.code;
      console.error("Lab item", validId(variant.id) ? variant.id : "-",
        /^(?!alk_|awb_)[a-z0-9_]{1,64}$/.test(code || "") ? code : "task_failed");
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
  if (data.session.status !== "completed") {
    console.error("Lab", data.session.status, "Keep the original session. No automatic resubmission.");
    process.exitCode = 1;
  }
  return paths;
}

async function poll(product, id, key, call, initial, sessionId) {
  if (product === "v2") {
    const run = await waitV2Task(BASE_URL, key, id);
    return run.generation_jobs.flatMap(j => (j.outputs || []).map(o => o.url));
  }
  const deadline = Date.now() + 1200000;
  while (Date.now() < deadline) {
    if (product === "v1") {
      const path = "/v1/image/jobs/" + id;
      const job = await call(path + "?read_only=true", { taskId: id }, d =>
        d.id !== id || !d.status || d.session_id != null && d.session_id !== sessionId
          ? "id / status / session_id" : d.status === "ready" ? outputMismatch(BASE_URL,"v1",id,[d]) : "");
      if (job.status === "ready") return job.outputs.map(o => o.url);
    } else {
      const done = ["completed", "partial_success", "failed", "cancelled", "canceled"];
      const data = done.includes(initial?.session?.status) ? initial
        : await labResult(call(lab + "/sessions/" + id, { taskId: id }));
      const status = data.session?.status || data.board?.status;
      requireValue(labSessionId(data, id) && status, "invalid_schema · Lab session mismatch.");
      if (done.includes(status)) return labImages(data, id);
    }
    await sleep(5000);
  }
  throw new Error("Polling stopped. Keep your task directory and use --resume.");
}

async function execute(product, key, action, dir, input, query = "") {
  const call = (path, opts, validate) => alchemyJson(BASE_URL, key, path, opts, validate);
  const account = await call("/api/access/capabilities");
  requireValue(Number.isSafeInteger(account.user_id) && account.user_id > 0 &&
    Array.isArray(account.surfaces) && account.surfaces.includes(product), "Key lacks " + product + " access. Check /api-access.");
  if (action === "--list") {
    const entries = await catalog(product, query, call);
    if (!entries.length) console.log("No results. Try a different search.");
    for (const [id, title] of entries) console.log(id, title);
    return;
  }

  // One private directory per business action. A second new request cannot reuse it.
  const file = name => join(dir, name + ".json");
  async function remember(name, obj) {
    await writeFile(file(name), JSON.stringify(obj, null, 2), { flag: "wx", mode: 0o600 });
    return obj;
  }
  async function load(name, suffix = "") {
    try { return JSON.parse(await readFile(file(name) + suffix, "utf8")); }
    catch (e) { if (e.code === "ENOENT") return null; throw e; }
  }
  const fresh = !!input;
  if (fresh) {
    requireValue(action === "--generate", "Only --generate can start a new task.");
    await mkdir(dir, { mode: 0o700 });
    const original = await prepare(product, input, call, remember);
    await remember("request", { origin: BASE_URL, owner: account.user_id, product, original });
  }
  const saved = await load("request");
  requireValue(saved && (saved.owner === account.user_id || saved.owner == null && action === "--resume") &&
    saved.product === product && saved.origin === BASE_URL,
    "Missing request.json or wrong account, product or origin. Check your original directory.");
  if (!fresh && saved.owner != null)
    requireValue(await load("verified-owner") === null, "Conflicting order records. Check your original directory.");
  const recovered = saved.owner == null
    ? await verifyPrivateFolder({ saved, account, apiKey: key, load, remember }) : null;
  const task = saved.original;
  if (product === "v3") {
    return runV3({ mode: action, taskFile: file("v3"), apiKey: key, verifiedAccount: account, recovered,
      directoryKeys: fresh ? task : undefined,
      checkDirectory: fresh || recovered ? undefined : async (request, projectId) =>
        checkPrivateInputs(saved, request, projectId, await load("upload"), key),
      prompt: task.prompt, assetIds: task.assetIds, allowNew: fresh, options:input ?? undefined });
  }

  let request = task;
  if (product === "v1") {
    request = recovered?.request ?? await load("image");
    if (!request) {
      if (!fresh) {
        const { session_id } = await recoverV1Task(BASE_URL, key, task.session);
        throw new Error("Recovered V1 session " + session_id + ". Missing image.json. Locate the original image request. No submission made.");
      }
      const session = await submitSavedTask(BASE_URL, key, task.session);
      requireValue(validId(session.id), "Missing V1 session.id");
      request = await remember("image", prepareV1Image(session.id, task.prompt, task.assetIds, input));
    }
    if (!fresh && !recovered) await checkPrivateInputs(saved, request, undefined, await load("upload"), key);
  }
  const submission = product === "v2" ? request.key : product === "lab"
    ? request.headers["Idempotency-Key"] : JSON.parse(request.body).idempotency_key;
  requireValue(product === "v1" && !fresh ? typeof submission === "string" && submission.length > 0 : validId(submission),
    "Missing original submission key.");
  let receipt = recovered?.receipt ?? await load("receipt"), initial;
  try {
    if (!receipt) {
      let id;
      if (!fresh) {
        // Reopening an order never authorizes a second write, including on 404.
        if (product === "v1") id = (await recoverV1Task(BASE_URL, key, request)).job_id;
        else if (product === "v2") id = await recoverV2Task(BASE_URL, key, request);
        else {
          initial = await labResult(recoverLabTask(BASE_URL, key, request));
          id = labSessionId(initial);
        }
      } else {
        requireValue(action === "--generate", "Only --generate can submit.");
        if (product === "v2") id = await submitV2Task(BASE_URL, key, request, {direct: input.direct});
        else {
          const sent = submitSavedTask(BASE_URL, key, request);
          initial = product === "lab" ? await labResult(sent) : await sent;
          id = product === "lab" ? labSessionId(initial) : initial.id;
        }
      }
      requireValue(validId(id), "Invalid task receipt.");
      receipt = await remember("receipt", { submission, id });
    }
    requireValue(receipt.submission === submission && validId(receipt.id), "Mismatched receipt.");
    console.log(product, "task", receipt.id);
    const taskId = recovered?.verified.task_id ?? (product === "lab" ? labId(receipt.id) : receipt.id);
    const paths = await poll(product, taskId, key, call, initial,
      product === "v1" ? JSON.parse(request.body).session_id : undefined);
    return saveImages(BASE_URL, key, paths, join(dir, "image"), product, taskId);
  } catch (error) {
    const held = error.diagnostic?.settlement;
    if (!held || held.product !== product || (receipt && (product === "lab" ? labId(receipt.id) : receipt.id) !== held.task_id)) throw error;
    if (!receipt) await remember("receipt", { submission, id:held.task_id });
    // A paid sibling can already be delivered. Never download the unpaid child.
    const siblings = product === "v2" && Array.isArray(error.result.generation_jobs)
      ? error.result.generation_jobs.filter(j => j?.status === "completed" && j.run_id === held.task_id) : [];
    const paths = product === "lab" ? labImages(error.result, held.task_id)
      : siblings.length && !outputMismatch(BASE_URL, "v2", held.task_id, siblings)
        ? siblings.flatMap(j => j.outputs.map(o => o.url)) : [];
    if (paths.length) {
      try { await saveImages(BASE_URL, key, paths, join(dir, "image"), product, held.task_id); }
      catch (download) { console.error(download.message); }
    }
    throw error;
  }
}

async function configureTransport(shared) {
  const transport = await useAlchemyKeepAlive(shared);
  await useV2(transport);
  await useV1Lab(transport);
}

async function main([product, action, dir, ...rest]) {
  requireValue(products.includes(product), usage);
  if (!action) {
    const { simulate } = await import("./demo.mjs");
    return simulate(product, execute, configureTransport);
  }
  if (action === "--list") {
    requireValue(["lab", "v2"].includes(product) && !rest.length && !dir?.startsWith("--"), usage);
  } else {
    requireValue(["--resume", "--generate"].includes(action) && dir && !dir.startsWith("--"), usage);
    requireValue(action !== "--resume" || !rest.length, "Read-only --resume takes only DIR.");
  }
  const input = rest.length ? options(product, rest) : null;
  const key = process.env.ALCHEMY_API_KEY;
  requireValue(key && key === key.trim() && !/^Bearer\s/i.test(key), "Set ALCHEMY_API_KEY to the raw key on your server. See README.");
  await configureTransport();
  const files = await execute(product, key, action, dir, input, dir || "");
  if (files) console.log("Saved", ...files);
}

main(process.argv.slice(2)).catch(e => {
  console.error(e.message);
  if (e.diagnostic?.retry_after_seconds) console.error("Wait at least", e.diagnostic.retry_after_seconds, "seconds.");
  if (e.result) console.error("Task stopped or partially delivered. Keep the receipt and existing outputs. Do not resubmit.");
  process.exitCode = 1;
});
