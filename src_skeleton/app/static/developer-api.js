// Shared by both account dialogs and the standalone developer page. The
// serialized function has no browser dependencies or embedded credentials.
(() => {
  "use strict";

  async function alchemyJson(baseUrl, apiKey, path, options = {}, validate = () => "") {
    const base = new URL(baseUrl);
    const url = new URL(path, base);
    if (!apiKey || base.origin !== url.origin || url.protocol !== "https:" && !["localhost", "127.0.0.1"].includes(url.hostname)) {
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
      const hint = method === "GET" ? "只重查原任务，勿另建任务。" : "先查原任务，切勿换键重发。";
      const d = { ...evidence, action: method === "GET" ? "retry_read" : "check_original", hint, ...info, code, message };
      const fields = Array.isArray(d.fields) ? d.fields.map(f => f.path + " " + f.reason) : [];
      const parts = [d.product, stage === d.stage ? stage : stage + "/" + d.stage,
        d.http_status ? "HTTP " + d.http_status : "未收到 HTTP 响应", code, message, ...fields,
        d.content_type, d.bytes != null && d.bytes + " B", d.task_id && "任务 " + d.task_id,
        d.request_id && "请求 " + d.request_id, d.retry_after_seconds && d.retry_after_seconds + "s", d.hint];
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
      if (timeout.aborted || e.name === "TimeoutError") fail("timeout", "请求超时，提交结果可能尚未返回。");
      if (response) fail("body_interrupted", "已收到响应头，但读取响应体时连接中断。");
      fail("network_error", "无法连接服务，请检查服务地址、网络和 TLS 连接。");
    }
    if (!text.trim()) fail("empty_response", "响应体为空，请核对代理转发和服务日志。");
    let value;
    try { value = JSON.parse(text); }
    catch {
      if (/^\s*</.test(text)) fail("html_response", "返回了网页，请检查网关、登录跳转和 API 地址。");
      fail("invalid_json", "响应不是完整的 JSON，请检查传输中断和客户端响应大小限制。");
    }
    const d = value?.diagnostic;
    if (d?.code && d.message) fail(d.code, d.message, d, response.ok ? value : undefined);
    if (!response.ok) {
      const detail = value?.detail;
      const id = detail?.code || detail?.error_code;
      const code = typeof id === "string" && /^(?!alk_|awb_)[a-z][a-z0-9_]{1,64}$/.test(id) ? id : "http_error";
      const fields = Array.isArray(detail) ? detail.slice(0, 12).map(e => ({
        path: e?.loc?.filter?.(k => /^[a-z0-9_]{1,40}$/i.test(k)).join(".") || "body",
        reason: e?.type === "missing" ? "缺少必填字段" : "检查类型和范围",
      })) : [];
      const invalidKey = typeof detail === "string" && detail.startsWith("Idempotency-Key");
      const reason = invalidKey ? "请使用 UUID v4 作为 Idempotency-Key。" : ({
        401: "请检查密钥和 Bearer 鉴权。", 403: "请检查密钥权限。", 404: "未找到资源，请核对原账号和编号。",
        409: "请求冲突，请核对原键和请求体。", 413: "请求体过大。", 422: "请检查参数和幂等键。",
        429: "请求过于频繁，请按 Retry-After 等待。",
      })[response.status];
      fail(code, reason || "服务未能完成请求，请核对请求编号。", { fields });
    }
    if (!value || Array.isArray(value) || typeof value !== "object") fail("invalid_schema", "期望 JSON 对象。");
    const task = value.session || value;
    const state = task.status || task.state;
    if (["failed", "blocked", "blocked_by_policy", "cancelled", "canceled", "partial_success", "rejected", "provider_not_configured", "waiting_for_user"].includes(state)) {
      fail("task_" + state, "任务状态为 " + state + "，请保留已有结果。", { action: "check_original" }, value);
    }
    const missing = validate(value);
    if (missing) fail("invalid_schema", "缺少或不匹配的响应字段 " + missing, {}, value);
    return value;
  }

  function apiGenerationExample(origin) {
    const en = globalThis.document?.documentElement?.lang === "en";
    return `// ${en ? "Node.js 18+. This generates a real image. Your account will be charged according to your plan." : "Node.js 18+。运行前请确认这次调用需要真实生图（会按账户规则计费）。"}
// ${en ? "Save as a UTF-8 .mjs file and run with Node.js. By default, alchemy-v3-task.json is saved next to this script." : "保存为 UTF-8 的 .mjs 文件，再用 node 运行。默认在脚本旁保存 alchemy-v3-task.json。"}
// ${en ? "Reuse the same task file for retries. For a new task, run node example.mjs another-task.json." : "重试时使用同一个任务文件。新任务可运行 node example.mjs another-task.json。"}
import { randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

const BASE_URL = ${JSON.stringify(origin)};
// ${en ? "Set ALCHEMY_API_KEY in your server environment. Do not put it into the script." : "请先在服务端配置环境变量 ALCHEMY_API_KEY，勿将密钥写入脚本。"}
const API_KEY = process.env.ALCHEMY_API_KEY;
const PROMPT = "A clean studio product image of a red apple on a white ceramic plate";
${alchemyJson.toString()}
const call = (path, options, validate) => alchemyJson(BASE_URL, API_KEY, path, options, validate);
const account = await call("/api/access/capabilities", {}, d => !d.user_id || !d.surfaces?.includes("v3") ? "user_id / surfaces.v3" : "");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const taskFile = process.argv[2] || new URL("./alchemy-v3-task.json", import.meta.url);
let task;
try {
  task = JSON.parse(await readFile(taskFile, "utf8"));
} catch (error) {
  if (error.code !== "ENOENT") throw error;
  task = {
    baseUrl: BASE_URL, owner: account.user_id,
    projectKey: randomUUID(),
    projectBody: JSON.stringify({
      user_goal: PROMPT,
      title: "${en ? "API image example" : "API \\u751f\\u56fe\\u793a\\u4f8b"}",
      primary_template_id: "general_template",
    }),
    jobKey: randomUUID(),
    jobBody: JSON.stringify({
      user_input: PROMPT,
      template_id: "general_template",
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
let finished = false;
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
    const download = new URL(result.manifest.generated_assets[0].download_url, BASE_URL);
    if (download.origin !== BASE_URL) throw new Error("Unexpected download origin");
    console.log("${en ? "Authenticated image URL" : "原图地址，下载时使用同一 Bearer 密钥"}", download.href);
    finished = true;
    break;
  }
  await wait(5000);
}
if (!finished) throw new Error("${en ? "Polling stopped. Reuse the same task file to continue." : "轮询已停止。保留任务文件，继续查询原任务。"}");`;
  }

  globalThis.AlchemyDeveloper = Object.freeze({ apiGenerationExample, alchemyJson });
  for (const name of ["v2-api-submit-example", "v1-lab-api-submit-example"]) {
    const code = globalThis.document?.getElementById(name);
    if (code) code.textContent += "\n\n" + alchemyJson.toString();
  }
})();
