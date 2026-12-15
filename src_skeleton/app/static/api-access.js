/* Access UI only. Existing session storage is read; API secrets are never persisted. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const sessionKey = "alchemy_veyra_access_token";
  const app = $("apiAccessApp"), overview = $("apiAdminOverview");
  if (!app && !overview) return;
  const admin = location.pathname === "/admin/api-access";
  let sessionEpoch = 0;
  let secret = "", offset = 0, query = "", ready = false, creating = false, loading = false, activeCount = 0, revokeTarget = null;
  const copyFeedbackStates = new WeakMap();
  const messages = {
    api_key_invalid: "密钥已过期、停用或不正确，请创建新密钥。",
    account_login_not_configured: "当前服务尚未启用原账户登录。请联系管理员，不要填写模型供应商密钥。",
    account_inactive: "当前账户已停用，请联系管理员。",
    active_key_limit: "最多同时保留 5 把有效密钥，请先停用不再使用的密钥。",
    invalid_key_name: "名称请保持在 50 个字符以内，不要输入控制字符。",
    same_origin_required: "当前页面来源无法验证，请从 Alchemy 内重新打开。",
    key_service_unavailable: "密钥服务暂不可用，请稍后刷新。",
    session_login_required: "请使用原账户登录后管理密钥。",
    key_not_found: "密钥已不存在或不属于当前账户，请刷新。"
  };
  function session() { try { return localStorage.getItem(sessionKey) || ""; } catch { return ""; } }
  async function request(path, options = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    const headers = { Accept: "application/json", ...options.headers };
    const token = session();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.method && options.method !== "GET") { headers["Content-Type"] = "application/json"; headers["X-Alchemy-UI"] = "api-access"; }
    try {
      const response = await fetch(path, { ...options, headers, signal: controller.signal, credentials: "same-origin", cache: "no-store", redirect: "error", priority: "high" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        const error = new Error(payload.detail?.code || payload.detail?.error_code || "request_failed");
        error.status = response.status; error.unknown = response.status >= 500; error.endpoint = path; throw error;
      }
      return payload;
    } catch (error) { if (!error.status) error.unknown = true; throw error; }
    finally { clearTimeout(timeout); }
  }
  function friendly(error) {
    if (messages[error?.message]) return messages[error.message];
    if (error?.status === 401) return "登录已失效，请重新登录。";
    if (error?.status === 403) return "当前账户没有管理员权限。";
    if (error?.status >= 500) return `账户服务暂时不可用（HTTP ${error.status}，${error.message}）。请稍后重试；如果反复出现，请联系管理员。`;
    if (error?.name === "AbortError") return "账户服务响应超时，请检查网络后重试。";
    if (error?.unknown) return "浏览器无法连接账户接口，请检查网络或刷新后重试。";
    return "账户接口暂时无法完成请求，请刷新后重试。";
  }
  function text(tag, value, className) { const node = document.createElement(tag); node.textContent = value; if (className) node.className = className; return node; }
  function date(value) { return value ? new Date(value).toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" }) : "尚未使用"; }
  function notice(message) { $("accessAlert").textContent = message; $("accessAlert").hidden = !message; }
  function clearSecret() { secret = ""; if ($("newSecret")) $("newSecret").value = ""; if ($("manualCopy")) { $("manualCopy").value = ""; $("manualCopy").hidden = true; } }
  function signedOut(error) {
    sessionEpoch += 1; ready = false; clearSecret(); if ($("secretDialog")?.open) $("secretDialog").close();
    if ($("revokeDialog")?.open) $("revokeDialog").close();
    $("keyList").replaceChildren(text("p", "登录后才能查看密钥。", "access-empty"));
    $("adminSummary").replaceChildren(); $("adminLink").hidden = true;
    $("accountLabel").textContent = error.status === 403 ? "访问受限" : "未登录"; $("loginLink").hidden = error.status !== 401;
    notice(friendly(error)); controls();
  }
  function controls() {
    $("createKeyButton").disabled = !ready || creating || activeCount >= 5;
    $("createKeyButton").textContent = creating ? "创建中…" : activeCount >= 5 ? "已达上限，请先停用" : "创建密钥";
    $("refreshKeys").disabled = !ready || loading;
  }
  function stats(target, summary) {
    target.replaceChildren();
    for (const [key, label] of [["active", "有效密钥"], ["total", "全部密钥"], ["requests", "已认证请求（非生图次数）"]]) {
      const cell = text("div", "", "access-stat"); cell.append(text("strong", Number(summary[key] || 0).toLocaleString()), text("span", label)); target.append(cell);
    }
  }
  function render(payload) {
    activeCount = payload.summary.active;
    const list = $("keyList"); list.replaceChildren();
    if (!payload.items.length) list.append(text("p", query ? "没有找到对应密钥，试试其他名称或账户 ID。" : "还没有密钥。创建一把，就能连接其他工具。", "access-empty"));
    for (const item of payload.items) {
      const row = text("article", "", "access-key"), info = text("div", "", "access-key-info"), title = text("div", "", "access-key-title");
      title.append(text("strong", item.name), text("span", { active: "使用中", revoked: "已停用", expired: "已过期" }[item.status] || "未知", `access-status ${item.status}`));
      info.append(title, text("code", item.masked));
      info.append(text("p", `${admin ? `账户 #${item.owner_id} · ` : ""}创建 ${date(item.created_at)} · ${item.expires_at ? `到期 ${date(item.expires_at)}` : "永久有效"}`));
      info.append(text("p", `最近使用：${date(item.last_used_at)} · 已认证请求 ${item.request_count}`));
      window.AlchemyV2Mode?.appendToKey(info, item, admin ? null :
        (path, body) => request(path, { method: "PUT", body: JSON.stringify(body) }));
      const button = text("button", "停用", "access-button secondary"); button.type = "button"; button.disabled = item.status !== "active";
      button.setAttribute("aria-label", `停用 ${item.name}`); button.addEventListener("click", () => openRevoke(item)); row.append(info, button); list.append(row);
    }
    $("keyPagination").hidden = !offset && !payload.has_more;
    $("prevKeys").disabled = offset === 0; $("nextKeys").disabled = !payload.has_more;
    $("pageCount").textContent = `第 ${Math.floor(offset / 20) + 1} 页 · 共 ${payload.total} 把`;
    if (admin) { $("adminSummary").hidden = false; stats($("adminSummary"), payload.summary); }
    controls();
  }
  async function loadKeys() {
    if (loading || !ready) return;
    loading = true; controls();
    const epoch = sessionEpoch;
    try { const result = await request(`/api/access/${admin ? "admin/" : ""}keys?offset=${offset}&q=${encodeURIComponent(query)}`); if (ready && epoch === sessionEpoch) render(result); }
    catch (error) { if (error.status === 401 || error.status === 403) signedOut(error); else { $("keyList").replaceChildren(text("p", "读取失败，未清空您的密钥。请点击刷新重试。", "access-empty")); notice(friendly(error)); } }
    finally { loading = false; controls(); }
  }
  async function createKey(event) {
    event.preventDefault(); if (creating || !ready || activeCount >= 5) return;
    creating = true; controls(); notice("");
    const epoch = sessionEpoch;
    try {
      const lifetimeValue = $("keyLifetime").value;
      const payload = await request("/api/access/keys", { method: "POST", body: JSON.stringify({
        name: $("keyName").value.trim() || "我的 API",
        expires_in_days: lifetimeValue ? Number(lifetimeValue) : null,
        v2_response_mode: $("createKeyForm").elements.v2_response_mode?.value || "full",
      }) });
      if (!ready || epoch !== sessionEpoch) return;
      if (!/^alk_(?:v3|live)_[A-Za-z0-9_-]{43}$/.test(payload.secret || "")) throw new Error("invalid_response");
      secret = payload.secret; $("newSecret").value = secret; $("secretFeedback").textContent = "";
      $("manualCopy").hidden = true; $("secretDialog").showModal(); $("copySecret").focus();
      $("keyName").value = ""; offset = 0; await loadKeys();
    } catch (error) {
      if (error.status === 401) signedOut(error);
      else notice(error.unknown || error.message === "invalid_response"
        ? `没有收到完整密钥，创建结果需要核对${error.status ? `（HTTP ${error.status}，${error.message}）` : ""}。请先刷新列表；如出现新记录，停用它后再新建，不要连续重复点击。`
        : friendly(error));
    } finally { creating = false; controls(); }
  }
  function openRevoke(item) {
    revokeTarget = item; $("revokeDescription").textContent = `${item.name} · ${item.masked}${admin ? ` · 账户 #${item.owner_id}` : ""}`;
    $("revokeFeedback").textContent = ""; $("confirmRevoke").disabled = false; $("revokeDialog").showModal(); $("cancelRevoke").focus();
  }
  async function revoke() {
    if (!revokeTarget || $("confirmRevoke").disabled) return;
    $("confirmRevoke").disabled = true;
    try {
      await request(`/api/access/${admin ? "admin/" : ""}keys/${encodeURIComponent(revokeTarget.id)}/revoke`, { method: "POST", body: "{}" });
      $("revokeDialog").close(); notice("密钥已停用，新的调用将被拒绝。"); await loadKeys();
    } catch (error) { $("revokeFeedback").textContent = friendly(error) + (error.unknown ? " 请刷新确认是否已停用。" : ""); }
    finally { $("confirmRevoke").disabled = false; }
  }
  function showCopyFeedback(button, copied) {
    if (!button) return;
    let feedbackState = copyFeedbackStates.get(button);
    if (!feedbackState) {
      feedbackState = { defaultText: button.textContent.trim(), defaultAriaLabel: button.getAttribute("aria-label"), timer: 0 };
      copyFeedbackStates.set(button, feedbackState);
    }
    if (feedbackState.timer) window.clearTimeout(feedbackState.timer);
    button.textContent = copied ? "已复制 ✓" : "请手动复制";
    button.setAttribute("aria-label", copied ? feedbackState.defaultText + "，已复制到剪贴板" : feedbackState.defaultText + "，请手动复制");
    feedbackState.timer = window.setTimeout(() => {
      button.textContent = feedbackState.defaultText;
      if (feedbackState.defaultAriaLabel === null) button.removeAttribute("aria-label");
      else button.setAttribute("aria-label", feedbackState.defaultAriaLabel);
      copyFeedbackStates.delete(button);
    }, 1800);
  }
  async function selectForCopy(value, button) {
    if (!value) return;
    const field = $("manualCopy"); field.value = value; field.hidden = false;
    try {
      if (!navigator.clipboard?.writeText) throw new Error("clipboard_unavailable");
      await navigator.clipboard.writeText(value);
      field.hidden = true;
      $("secretFeedback").textContent = "已复制到剪贴板。";
      showCopyFeedback(button, true);
    } catch {
      field.hidden = false;
      field.focus(); field.select();
      $("secretFeedback").textContent = "浏览器未授权直接复制，内容已选中；请使用系统复制操作。";
      showCopyFeedback(button, false);
    }
  }
  function apiGenerationExample(origin, apiKey) {
    const en = globalThis.document?.documentElement?.lang === "en";
    return `// ${en ? "Node.js 18+. This generates a real image. Your account will be charged according to your plan." : "Node.js 18+。运行前请确认这次调用需要真实生图（会按账户规则计费）。"}
// ${en ? "Save as a UTF-8 .mjs file and run with Node.js. By default, alchemy-v3-task.json is saved next to this script." : "保存为 UTF-8 的 .mjs 文件，再用 node 运行。默认在脚本旁保存 alchemy-v3-task.json。"}
// ${en ? "Reuse the same task file for retries. For a new task, run node example.mjs another-task.json." : "重试时使用同一个任务文件。新任务可运行 node example.mjs another-task.json。"}
import { randomUUID } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";

const BASE_URL = ${JSON.stringify(origin)};
const API_KEY = ${JSON.stringify(apiKey)};
const PROMPT = "A clean studio product image of a red apple on a white ceramic plate";
const headers = { Authorization: \`Bearer \${API_KEY}\`, "Content-Type": "application/json" };

async function call(path, options = {}) {
  const response = await fetch(BASE_URL + path, { ...options, headers: { ...headers, ...(options.headers || {}) } });
  const data = await response.json();
  if (!response.ok) throw new Error(JSON.stringify(data));
  return data;
}
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const taskFile = process.argv[2] || new URL("./alchemy-v3-task.json", import.meta.url);
let task;
try {
  task = JSON.parse(await readFile(taskFile, "utf8"));
} catch (error) {
  if (error.code !== "ENOENT") throw error;
  task = {
    baseUrl: BASE_URL,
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
if (task.baseUrl !== BASE_URL) throw new Error("${en ? "Use the original service URL and task file" : "请使用原服务地址和任务文件"}");

// 1. ${en ? "Create or resume the project" : "创建或恢复项目"}
const projectResponse = await call("/api/v3/creative-agent/projects", {
  method: "POST",
  headers: { "Idempotency-Key": task.projectKey },
  body: task.projectBody,
});
const projectId = projectResponse.project.project_id;
// 2. ${en ? "Submit or resume the image task" : "提交或恢复生图任务"}
const accepted = await call(
  \`/api/v3/creative-agent/projects/\${projectId}/jobs\`,
  {
    method: "POST",
    headers: { "Idempotency-Key": task.jobKey },
    body: task.jobBody,
  },
);
const operationId = accepted.metadata?.current_operation?.operation_id;
console.log("${en ? "Submitted. Project ID:" : "已提交，项目 ID："}", projectId, "${en ? "Operation ID:" : "操作 ID："}", operationId || accepted.job_id);

// 3. ${en ? "Poll for the task and get the export URL" : "查询任务并拿到导出地址"}
let jobId = accepted.job_id;
if (!jobId && !operationId) throw new Error("${en ? "Missing job or planning operation ID" : "未收到任务或规划操作编号"}");
while (!jobId) {
  const operation = await call(\`/api/v3/creative-agent/projects/\${projectId}/planning-operations/\${operationId}\`);
  jobId = operation.job_id;
  if (jobId) break;
  if (operation.terminal) throw new Error(JSON.stringify(operation));
  await wait(5000);
}
for (;;) {
  const job = await call(\`/api/v3/creative-agent/jobs/\${jobId}\`);
  console.log("${en ? "Task status:" : "任务状态："}", job.status);
  if (["generated", "failed", "blocked", "cancelled"].includes(job.status)) {
    if (job.status !== "generated") throw new Error(JSON.stringify(job));
    const exported = await call(\`/api/v3/creative-agent/jobs/\${jobId}/export\`);
    const downloadUrl = exported.manifest.generated_assets?.[0]?.download_url;
    console.log("${en ? "Image download URL:" : "图片下载地址："}", new URL(downloadUrl, BASE_URL).href);
    break;
  }
  await wait(5000);
}`;
  }
  async function start() {
    const epoch = sessionEpoch;
    if (overview) {
      try {
        const payload = await request("/api/access/admin/keys");
        const grid = text("div", "", "access-stats"); stats(grid, payload.summary);
        overview.replaceChildren(grid, text("p", "这里只统计已认证的请求，不代表生图数量或费用。"));
      } catch (error) { overview.replaceChildren(text("p", friendly(error))); }
      return;
    }
    if (admin) {
      $("pageTitle").textContent = "API 管理";
      $("pageDescription").textContent = "查看密钥使用情况，停用不再需要的访问。账户和费用仍由原系统管理。";
      $("createPanel").hidden = true; $("usageHelp").hidden = true; $("adminSearch").hidden = false;
      $("listTitle").textContent = "全部账户的密钥";
      $("listHelp").textContent = "仅展示脱敏信息。管理员不能查看完整密钥，也不能代替用户创建密钥。";
      $("adminLink").href = "/admin/billing"; $("adminLink").textContent = "计费与设置";
    }
    $("serviceAddress").value = location.origin;
    try {
      const me = await request("/api/access/me");
      if (epoch !== sessionEpoch) return;
      $("accountLabel").textContent = me.email || `账户 #${me.user_id}`; $("adminLink").hidden = !me.is_admin;
      if (admin && !me.is_admin) { const error = new Error("forbidden"); error.status = 403; throw error; }
      ready = true; controls(); await loadKeys();
    } catch (error) { signedOut(error); }
  }
  if (app) {
    window.AlchemyV2Mode?.createBefore($("createKeyButton"));
    $("createKeyForm").addEventListener("submit", createKey);
    $("refreshKeys").addEventListener("click", () => { notice(""); loadKeys(); });
    $("adminSearch").addEventListener("submit", (event) => { event.preventDefault(); if (loading) return; query = $("keySearch").value.trim(); offset = 0; loadKeys(); });
    $("prevKeys").addEventListener("click", () => { if (loading) return; offset = Math.max(0, offset - 20); loadKeys(); });
    $("nextKeys").addEventListener("click", () => { if (loading) return; offset += 20; loadKeys(); });
    $("closeSecret").addEventListener("click", () => { clearSecret(); $("secretDialog").close(); });
    $("secretDialog").addEventListener("cancel", clearSecret);
    $("secretDialog").addEventListener("close", clearSecret);
    $("cancelRevoke").addEventListener("click", () => $("revokeDialog").close());
    $("revokeDialog").addEventListener("close", () => { revokeTarget = null; });
    $("confirmRevoke").addEventListener("click", revoke);
    $("copySecret").addEventListener("click", (event) => selectForCopy(secret, event.currentTarget));
    $("copyApi").addEventListener("click", (event) => { if (secret) selectForCopy(apiGenerationExample(location.origin, secret), event.currentTarget); });
    $("copyMcp").addEventListener("click", (event) => selectForCopy(window.alchemyMcpInstallInstructions(location.origin), event.currentTarget));
    $("copyMcpEnv").addEventListener("click", (event) => { if (secret) selectForCopy(JSON.stringify({ env: { ALCHEMY_PRODUCT_API_BASE_URL: location.origin, ALCHEMY_PRODUCT_SESSION_TOKEN: secret } }, null, 2), event.currentTarget); });
    $("copyAddress").addEventListener("click", async (event) => {
      try {
        await navigator.clipboard.writeText(location.origin);
        notice("服务地址已复制到剪贴板。");
        showCopyFeedback(event.currentTarget, true);
      } catch {
        $("serviceAddress").focus(); $("serviceAddress").select(); notice("浏览器未授权直接复制，地址已选中；请使用系统复制操作。");
        showCopyFeedback(event.currentTarget, false);
      }
    });
    window.addEventListener("pagehide", () => { sessionEpoch += 1; ready = false; clearSecret(); if ($("secretDialog").open) $("secretDialog").close(); });
    window.addEventListener("pageshow", (event) => { if (event.persisted) start(); });
    window.addEventListener("storage", (event) => { if (event.key === sessionKey || event.key === null) { const error = new Error("session_login_required"); error.status = 401; signedOut(error); } });
  }
  start();
})();
