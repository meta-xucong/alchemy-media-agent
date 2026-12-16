// Shared by both account dialogs and the standalone developer page. The
// serialized function has no browser dependencies or embedded credentials.
(() => {
  "use strict";

  // Include only the active language in each self-contained example.
  const messages = {
    read: ["只重查原任务，勿另建任务。","Look up the original task. Do not create a new one."],
    submit: ["先查原任务，切勿换键重发。","Check the original task first. Do not retry with a new key."],
    lookup: ["仅重试查询。","Retry only this lookup."],
    upload: ["检查原素材和上传状态，尚未提交生图。","Check the asset ID and upload status. No generation was submitted."],
    noResponse: ["未收到 HTTP 响应","No HTTP response"],
    task: ["任务 ","Task "],
    request: ["请求 ","Request "],
    timeout: ["请求超时，提交结果可能尚未返回。","Request timed out. A submission may still be running."],
    interrupted: ["已收到响应头，但读取响应体时连接中断。","Connection lost while reading the response body."],
    network: ["无法连接服务，请检查服务地址、网络和 TLS 连接。","Check the service URL, network and TLS connection."],
    empty: ["响应体为空，请核对代理转发和服务日志。","Empty response. Check the proxy and service logs."],
    html: ["返回了网页，请检查网关、登录跳转和 API 地址。","Received HTML. Check the gateway, login redirects and API URL."],
    invalidJson: ["响应不是完整的 JSON，请检查传输中断和客户端响应大小限制。","Incomplete JSON. Check connection and client size limits."],
    missing: ["缺少必填字段","Required field missing"],
    type: ["检查类型和范围","Check type and range"],
    uuid: ["请使用 UUID v4 作为 Idempotency-Key。","Use a UUID v4 for Idempotency-Key."],
    auth: ["请检查密钥和 Bearer 鉴权。","Check the API key and Bearer authorization."],
    forbidden: ["请检查密钥权限。","Check the key permissions."],
    notFound: ["未找到资源，请核对原账号和编号。","Resource not found. Check the original account and ID."],
    conflict: ["请求冲突，请核对原键和请求体。","Conflict. Check the original key and request body."],
    large: ["请求体过大。","Request body too large."],
    invalid: ["请检查参数和幂等键。","Check parameters and idempotency key."],
    limit: ["请求过于频繁，请按 Retry-After 等待。","Rate limited. Observe Retry-After."],
    failed: ["服务未能完成请求，请核对请求编号。","Request failed. Check the request ID."],
    object: ["期望 JSON 对象。","Expected a JSON object."],
    state: ["任务状态为 ","Task status "],
    keep: ["，请保留已有结果。",". Keep any existing results."],
    responseField: ["缺少或不匹配的响应字段 ","Missing or mismatched response field "],
  };
  function diagnosticText(en) {
    return Object.fromEntries(Object.entries(messages).map(([id, pair]) => [id, pair[en ? 1 : 0]]));
  }
  const clientText = diagnosticText(false);
  function requestSource(en) {
    return "const clientText = " + JSON.stringify(diagnosticText(en), null, 2) + ";\n\n" + alchemyJson.toString();
  }

  async function alchemyJson(baseUrl, apiKey, path, options = {}, validate = () => "") {
    const base = new URL(baseUrl);
    const url = new URL(path, base);
    if (!apiKey || apiKey.trim() !== apiKey || /^Bearer\s/i.test(apiKey) || base.origin !== url.origin || url.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(url.hostname)) {
      throw new Error("Use the HTTPS Alchemy origin and your server-side ALCHEMY_API_KEY.");
    }
    const method = options.method || "GET";
    const stage = options.stage || (method === "GET" ? "query" : "submit");
    const timeout = AbortSignal.timeout(45000);
    const evidence = { stage, method, http_status: null };
    if (typeof options.taskId === "string" && /^(?!alk_|awb_)[a-zA-Z0-9_-]{1,160}$/.test(options.taskId)) {
      evidence.task_id = options.taskId;
    }
    function fail(code, message, info = {}, result) {
      const lookup = stage === "catalog" || path === "/api/access/capabilities";
      const hint = lookup ? clientText.lookup : stage.startsWith("upload") ? clientText.upload
        : method === "GET" ? clientText.read : clientText.submit;
      const d = { ...evidence, action: lookup || method === "GET" ? "retry_read" : "check_original", hint, ...info, code, message };
      const fields = Array.isArray(d.fields) ? d.fields.map(f => f.path + " " + f.reason) : [];
      const parts = [d.product, stage === d.stage ? stage : stage + "/" + d.stage,
        d.http_status ? "HTTP " + d.http_status : clientText.noResponse, code, message, ...fields,
        d.content_type, d.bytes != null && d.bytes + " B", d.task_id && clientText.task + d.task_id,
        d.request_id && clientText.request + d.request_id, d.retry_after_seconds && d.retry_after_seconds + "s", d.hint];
      const error = new Error(parts.filter(Boolean).join(" · "));
      error.diagnostic = d;
      // Keep partial outputs accessible without logging the original prompt or response.
      if (result) Object.defineProperty(error, "result", { value: result });
      throw error;
    }
    let response, text;
    try {
      response = await fetch(url, { method, body: options.body, signal: timeout, redirect: "error",
        headers: { "Content-Type": "application/json", ...options.headers, Authorization: "Bearer " + apiKey } });
      evidence.http_status = response.status;
      const type = response.headers.get("content-type")?.split(";")[0] || "";
      if (/^[\w+.-]+\/[\w+.-]+$/.test(type)) evidence.content_type = type;
      const requestId = response.headers.get("x-request-id");
      if (requestId && /^[\da-f-]{16,64}$/i.test(requestId)) evidence.request_id = requestId;
      const delay = response.headers.get("retry-after");
      if (delay && /^\d{1,7}$/.test(delay)) evidence.retry_after_seconds = Number(delay);
      text = await response.text();
      evidence.bytes = new TextEncoder().encode(text).length;
    } catch (e) {
      if (timeout.aborted || e.name === "TimeoutError") fail("timeout", clientText.timeout);
      if (response) fail("body_interrupted", clientText.interrupted);
      fail("network_error", clientText.network);
    }
    if (!text.trim()) fail("empty_response", clientText.empty);
    let value;
    try { value = JSON.parse(text); }
    catch {
      if (/^\s*</.test(text)) fail("html_response", clientText.html);
      fail("invalid_json", clientText.invalidJson);
    }
    const d = value?.diagnostic;
    if (d?.code && d.message) fail(d.code, d.message, d, response.ok ? value : undefined);
    if (!response.ok) {
      const detail = value?.detail;
      const id = detail?.code || detail?.error_code;
      const code = typeof id === "string" && /^(?!alk_|awb_)[a-z][a-z0-9_]{1,64}$/.test(id) ? id : "http_error";
      const fields = Array.isArray(detail) ? detail.slice(0, 12).map(e => ({
        path: e?.loc?.filter?.(k => /^[a-z0-9_]{1,40}$/i.test(k)).join(".") || "body",
        reason: e?.type === "missing" ? clientText.missing : clientText.type,
      })) : [];
      const invalidKey = typeof detail === "string" && detail.startsWith("Idempotency-Key");
      const reason = invalidKey ? clientText.uuid : ({
        401: clientText.auth, 403: clientText.forbidden, 404: clientText.notFound,
        409: clientText.conflict, 413: clientText.large, 422: clientText.invalid,
        429: clientText.limit,
      })[response.status];
      fail(code, reason || clientText.failed, { fields });
    }
    if (!value || Array.isArray(value) || typeof value !== "object") fail("invalid_schema", clientText.object);
    const task = value.session || value;
    const state = task.status || task.state;
    if (["failed", "blocked", "blocked_by_policy", "cancelled", "canceled", "partial_success", "rejected", "provider_not_configured", "waiting_for_user", "partially_completed", "deleted", "scan_failed", "analysis_failed"].includes(state)) {
      fail("task_" + state, clientText.state + state + clientText.keep, { action: "check_original" }, value);
    }
    const missing = validate(value);
    if (missing) fail("invalid_schema", clientText.responseField + missing, {}, value);
    return value;
  }

  // Included verbatim in the standalone script. Never forward a credential to a
  // different host or follow a redirect returned by a storage gateway.
  async function saveImages(base, key, paths, prefix, product = "v3") {
    const root = { v1: "/v1", v2: "/api/v2", v3: "/api/v3/creative-agent", lab: "/api/lab" }[product];
    if (!paths.length) throw new Error("No delivered images. Keep your task and check its status.");
    const files = [];
    for (const path of new Set(paths)) {
      if (typeof path !== "string" || !path) throw new Error("Missing download URL");
      const url = new URL(path, base);
      if (url.origin !== base || url.protocol !== "https:" || url.username || url.password ||
          !url.pathname.startsWith(root + "/outputs/") || !/^\/outputs\/[a-zA-Z0-9_-]+\/download$/.test(url.pathname.slice(root.length))) {
        throw new Error("Unexpected download URL. No credentials sent.");
      }
      const response = await fetch(url, { method: "GET", redirect: "error", signal: AbortSignal.timeout(60000),
        headers: { Authorization: "Bearer " + key } });
      if (!response.ok) throw new Error("Download HTTP " + response.status + ". Use --resume with your original task.");
      const data = Buffer.from(await response.arrayBuffer());
      const ext = data.subarray(0, 8).toString("hex") === "89504e470d0a1a0a" ? "png"
        : data.subarray(0, 3).toString("hex") === "ffd8ff" ? "jpg"
        : data.toString("ascii", 0, 4) === "RIFF" && data.toString("ascii", 8, 12) === "WEBP" ? "webp" : "";
      if (!ext) throw new Error("Expected PNG/JPEG/WebP. Check the original download, do not regenerate.");
      const file = prefix + "-" + (files.length + 1) + "." + ext;
      try { await writeFile(file, data, { flag: "wx", mode: 0o600 }); }
      catch (e) {
        if (e.code !== "EEXIST" || !(await readFile(file)).equals(data)) throw e;
      }
      files.push(file);
    }
    return files;
  }

  function apiGenerationExample(origin) {
    const en = globalThis.document?.documentElement?.lang === "en";
    return `// ${en ? "Node.js 18+. Save as v3.mjs. Offline by default. Only --generate permits a billable submission." : "Node.js 18+。保存为 v3.mjs，默认不联网。仅 --generate 允许提交付费任务。"}
// ${en ? "Save as a UTF-8 .mjs file and run with Node.js. By default, alchemy-v3-task.json is saved next to this script." : "保存为 UTF-8 的 .mjs 文件，再用 node 运行。默认在脚本旁保存 alchemy-v3-task.json。"}
// ${en ? "Read only: node v3.mjs --resume task.json. Paid: node v3.mjs --generate task.json. Reuse the original file." : "只读查询用 node v3.mjs --resume task.json。付费运行用 node v3.mjs --generate task.json。重试沿用原文件。"}
import { randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

export const BASE_URL = ${JSON.stringify(origin)};
// ${en ? "Set ALCHEMY_API_KEY in your server environment. Do not put it into the script." : "请先在服务端配置环境变量 ALCHEMY_API_KEY，勿将密钥写入脚本。"}
const sample = "A clean studio product image of a red apple on a white ceramic plate";
${requestSource(en)}
${saveImages.toString()}
export { alchemyJson, saveImages };

export async function runV3({ mode, taskFile, apiKey: API_KEY, prompt: PROMPT = sample, assetIds = [], verifiedAccount, allowNew = true }) {
  if (!["--generate", "--resume"].includes(mode)) throw new Error("Choose --resume or --generate explicitly.");
  const call = (path, options, validate) => alchemyJson(BASE_URL, API_KEY, path, options, validate);
  // The kit has already checked this account before preparing a reference upload.
  const account = verifiedAccount ?? await call("/api/access/capabilities");
  if (!account.user_id || !account.surfaces?.includes("v3")) throw new Error("Check V3 access at /api-access.");
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  let task;
  try {
    task = JSON.parse(await readFile(taskFile, "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT" || mode !== "--generate" || !allowNew) throw error;
    task = {
      baseUrl: BASE_URL, owner: account.user_id,
      projectKey: randomUUID(),
      projectBody: JSON.stringify({
        user_goal: PROMPT,
        title: "${en ? "API image example" : "API \\u751f\\u56fe\\u793a\\u4f8b"}",
        primary_template_id: "general_template", uploaded_asset_ids: assetIds,
      }),
      jobKey: randomUUID(),
      jobBody: JSON.stringify({
        user_input: PROMPT,
        template_id: "general_template", uploaded_asset_ids: assetIds,
        metadata: { require_real_images: true, requested_image_count: 1, requested_image_size: "1024x1024" },
        auto_generate: { quality_mode: "standard", metadata: { require_real_images: true, requested_image_count: 1, requested_image_size: "1024x1024" } }
      }),
    };
    await writeFile(taskFile, JSON.stringify(task, null, 2), { flag: "wx", mode: 0o600 });
  }
  if (task.baseUrl !== BASE_URL || task.owner !== account.user_id || !task.projectKey || !task.jobKey || !task.projectBody || !task.jobBody) throw new Error("${en ? "Use the original service URL and task file" : "请使用原服务地址和任务文件"}");

  // ${en ? "Reuse each confirmed receipt. Never select the newest project job." : "回执保存后只查询原操作，项目里的其他任务互不影响。"}
  async function receipt(suffix, key, send, valid) {
    const path = typeof taskFile === "string" ? taskFile + suffix : new URL(taskFile.href + suffix);
    let saved;
    try { saved = JSON.parse(await readFile(path, "utf8")); }
    catch (e) {
      if (e.code !== "ENOENT") throw e;
      if (mode !== "--generate") throw new Error("Missing " + suffix + " receipt. No submission made. Check the original task first.");
      saved = { key, data: await send() };
      if (!valid(saved.data)) throw new Error("Invalid receipt. Check the original task.");
      await writeFile(path, JSON.stringify(saved), { flag: "wx", mode: 0o600 });
    }
    if (saved.key !== key || !valid(saved.data)) throw new Error("Receipt mismatch. Check the original task.");
    return saved.data;
  }
  const id = x => typeof x === "string" && /^[a-zA-Z0-9_-]{1,160}$/.test(x);
  // 1. ${en ? "Create or resume the project" : "创建或恢复项目"}
  const projectId = await receipt(".project", task.projectKey, async () => {
    const created = await call("/api/v3/creative-agent/projects", {
      method: "POST", stage: "project",
      headers: { "Idempotency-Key": task.projectKey }, body: task.projectBody,
    }, data => id(data.project?.project_id) ? "" : "project.project_id");
    return created.project.project_id;
  }, id);
  // 2. ${en ? "Submit or resume one generation" : "提交或恢复生图任务"}
  const root = "/api/v3/creative-agent";
  const project = root + "/projects/" + projectId;
  const accepted = await receipt(".job", task.jobKey, async () => {
    const result = await call(project + "/jobs", {
      method: "POST", stage: "submit",
      headers: { "Idempotency-Key": task.jobKey }, body: task.jobBody,
    }, data => id(data.job_id) || id(data.metadata?.current_operation?.operation_id) ? "" : "job_id / operation_id");
    return { projectId, operationId: result.metadata?.current_operation?.operation_id, jobId: result.job_id };
  }, r => r?.projectId === projectId && (id(r.jobId) || id(r.operationId)));
  let jobId = id(accepted.jobId) ? accepted.jobId : null;
  console.log("project", projectId, "operation", accepted.operationId || "-", "job", jobId || "-");
  // 3. ${en ? "Only follow this operation. Stop polling after 20 minutes." : "只跟踪本次操作，20 分钟后停止轮询。"}
  const deadline = Date.now() + 1200000;
  while (Date.now() < deadline) {
    if (!jobId) {
      const op = await call(project + "/planning-operations/" + accepted.operationId, { stage: "planning", taskId: accepted.operationId },
        d => d.operation_id && d.operation_id !== accepted.operationId ? "operation_id" :
          !id(d.job_id) && (d.terminal || !d.state) ? "operation.job_id / state" : "");
      if (!id(op.job_id)) { await wait(5000); continue; }
      jobId = op.job_id;
    }
    const jobPath = root + "/jobs/" + jobId;
    const job = await call(jobPath, { stage: "generation", taskId: jobId },
      d => d.job_id === jobId && d.status ? "" : "job_id / status");
    console.log("job", jobId, job.status);
    if (["generated", "selected", "completed"].includes(job.status)) {
      const result = await call(jobPath + "/export", { stage: "export", taskId: jobId },
        d => d.manifest?.generated_assets?.[0]?.download_url ? "" : "manifest.generated_assets[0].download_url");
      return saveImages(BASE_URL, API_KEY, result.manifest.generated_assets.map(a => a.download_url), taskFile + ".image");
    }
    await wait(5000);
  }
  throw new Error("${en ? "Polling stopped. Reuse the same task file to continue." : "轮询已停止。保留任务文件，继续查询原任务。"}");
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [mode, name, ...extra] = process.argv.slice(2);
  if (!["--generate", "--resume"].includes(mode) || extra.length || name === "" || name?.startsWith("-")) {
    console.log("No request sent. --resume is read only. Only --generate can incur charges.${en ? "" : " 用 --resume 查原任务。只有 --generate 才允许付费生图。"}");
    if (mode) process.exitCode = 1;
  } else {
    const taskFile = name || fileURLToPath(new URL("./alchemy-v3-task.json", import.meta.url));
    try {
      const files = await runV3({ mode, taskFile, apiKey: process.env.ALCHEMY_API_KEY });
      console.log("Saved", ...files);
    } catch (e) { console.error(e.message); process.exitCode = 1; }
  }
}`;
  }

  globalThis.AlchemyDeveloper = Object.freeze({ apiGenerationExample, alchemyJson });
  for (const name of ["v2-api-submit-example", "v1-lab-api-submit-example"]) {
    const code = globalThis.document?.getElementById(name);
    if (!code) continue;
    const example = code.textContent;
    const render = () => {
      code.textContent = example + "\n\n" + requestSource(document.documentElement?.lang === "en");
    };
    render();
    if (document.documentElement) {
      new MutationObserver(render).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    }
  }
})();
