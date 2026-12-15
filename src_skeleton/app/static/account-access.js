/* Shared account-center API/MCP access panel. API secrets never enter storage or the DOM after the dialog closes. */
(() => {
  "use strict";

  const root = document.querySelector("[data-account-access]");
  if (!root) return;

  const sessionKey = "alchemy_veyra_access_token";
  const secretPattern = /^alk_(?:v3|live)_[A-Za-z0-9_-]{43}$/;
  const state = {
    ready: false,
    creating: false,
    loading: false,
    activeCount: 0,
    secret: "",
    revokeTarget: null,
    epoch: 0,
  };
  const copyFeedbackStates = new WeakMap();
  const messages = {
    api_key_invalid: "密钥已过期、停用或不正确，请创建新密钥。",
    account_login_not_configured: "当前服务尚未启用原账户登录，请联系管理员。",
    account_inactive: "当前账户已停用，请联系管理员。",
    active_key_limit: "最多同时保留 5 把有效密钥，请先停用不再使用的密钥。",
    invalid_key_name: "名称请保持在 50 个字符以内，不要输入控制字符。",
    same_origin_required: "当前页面来源无法验证，请从 Alchemy 内重新打开。",
    key_service_unavailable: "密钥服务暂不可用，请稍后刷新。",
    session_login_required: "请先登录 Alchemy 账户。",
    key_not_found: "密钥已不存在或不属于当前账户，请刷新。",
  };

  const $ = (selector) => root.querySelector(selector) || document.querySelector(selector);
  const accountShell = () => root.closest(".account-center-dialog, .mobile-view") || document;

  function readToken() {
    try {
      return localStorage.getItem(sessionKey) || "";
    } catch {
      return "";
    }
  }

  function errorWithCode(code, status = 0) {
    const error = new Error(code);
    error.status = status;
    return error;
  }

  async function request(path, options = {}) {
    const token = readToken();
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    const headers = { Accept: "application/json", ...(options.headers || {}) };
    headers.Authorization = `Bearer ${token}`;
    if (options.method && options.method !== "GET") {
      headers["Content-Type"] = "application/json";
      headers["X-Alchemy-UI"] = "api-access";
    }
    try {
      const response = await fetch(path, {
        method: options.method || "GET",
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
        priority: "high",
      });
      const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
        const code = payload.detail?.code || payload.detail?.error_code || "request_failed";
        const error = errorWithCode(code, response.status);
        error.endpoint = path;
        throw error;
      }
      return payload;
    } catch (error) {
      if (!error.status) error.unknown = true;
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  function friendly(error) {
    if (messages[error?.message]) return messages[error.message];
    if (error?.status === 401) return "登录已失效，请重新登录。";
    if (error?.status === 403) return "当前账户无权执行此操作。";
    if (error?.status >= 500) return `账户服务暂时不可用（HTTP ${error.status}，${error.message}）。请稍后重试；如果反复出现，请联系管理员。`;
    if (error?.name === "AbortError") return "账户服务响应超时，请检查网络后重试。";
    if (error?.unknown) return "浏览器无法连接账户接口，请检查网络或刷新后重试。";
    return "账户接口暂时无法完成请求，请刷新后重试。";
  }

  function text(tag, value, className = "") {
    const node = document.createElement(tag);
    node.textContent = value;
    if (className) node.className = className;
    return node;
  }

  function date(value) {
    if (!value) return "尚未使用";
    return new Date(value).toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function showNotice(message = "") {
    const notice = $("#accountAccessNotice");
    if (!notice) return;
    notice.textContent = message;
    notice.hidden = !message;
  }

  function setStateLabel(value) {
    const node = $("#accountAccessState");
    if (node) node.textContent = value;
  }

  function clearSecret() {
    state.secret = "";
    const input = $("#accountAccessSecretInput");
    const manual = $("#accountAccessManualCopy");
    if (input) input.value = "";
    if (manual) {
      manual.value = "";
      manual.hidden = true;
    }
    const feedback = $("#accountAccessSecretFeedback");
    if (feedback) feedback.textContent = "";
  }

  function setControls() {
    const create = $("#accountAccessCreateBtn");
    const refresh = $("#accountAccessRefreshBtn");
    if (create) {
      create.disabled = !state.ready || state.creating || state.activeCount >= 5;
      create.textContent = state.creating ? "创建中…" : state.activeCount >= 5 ? "已达上限，请先停用" : "创建密钥";
    }
    if (refresh) refresh.disabled = !state.ready || state.loading;
  }

  function renderSignedOut(error = null) {
    state.ready = false;
    state.activeCount = 0;
    const connectionFailed = Boolean(error?.unknown && !error?.status);
    setStateLabel(connectionFailed ? "连接失败" : error?.status === 403 ? "访问受限" : "未登录");
    const list = $("#accountAccessKeyList");
    if (list) list.replaceChildren(text("p", connectionFailed ? "账户信息暂时无法读取，请刷新后重试。" : "登录后才能查看和创建 API 密钥。", "account-access-empty"));
    showNotice(error ? friendly(error) : "请先登录 Alchemy 账户，再管理 API 和 MCP。");
    setControls();
  }

  function renderKeys(payload) {
    state.activeCount = Number(payload?.summary?.active || 0);
    const list = $("#accountAccessKeyList");
    if (!list) return;
    list.replaceChildren();
    const items = Array.isArray(payload?.items) ? payload.items : [];
    if (!items.length) {
      list.append(text("p", "还没有 API 密钥。创建一把，就能连接脚本或 Codex。", "account-access-empty"));
    }
    const statusLabels = { active: "使用中", revoked: "已停用", expired: "已过期" };
    for (const item of items) {
      const row = text("article", "", "account-access-key-row");
      const info = text("div", "", "account-access-key-info");
      const title = text("div", "", "account-access-key-title");
      title.append(text("strong", item.name || "我的 API"), text("span", statusLabels[item.status] || "未知", `access-status ${item.status || ""}`));
      info.append(title, text("code", item.masked || "alk_…"));
      info.append(text("p", `创建 ${date(item.created_at)} · ${item.expires_at ? `到期 ${date(item.expires_at)}` : "永久有效"}`));
      info.append(text("p", `最近使用：${date(item.last_used_at)} · 已认证请求 ${Number(item.request_count || 0).toLocaleString()}`));
      window.AlchemyV2Mode?.appendToKey(info, item, (path, body) => request(path, { method: "PUT", body }));
      const revoke = text("button", "停用", "button compact secondary");
      revoke.type = "button";
      revoke.disabled = item.status !== "active";
      revoke.setAttribute("aria-label", `停用 ${item.name || "API 密钥"}`);
      revoke.addEventListener("click", () => openRevoke(item));
      row.append(info, revoke);
      list.append(row);
    }
    setControls();
  }

  async function loadKeys({ showErrors = true } = {}) {
    if (state.loading || !state.ready) return;
    state.loading = true;
    setControls();
    const epoch = state.epoch;
    try {
      const payload = await request("/api/access/keys?offset=0&q=");
      if (state.ready && epoch === state.epoch) {
        renderKeys(payload);
        if (showErrors) showNotice("");
      }
    } catch (error) {
      if (error.status === 401 || error.status === 403) renderSignedOut(error);
      else if (showErrors) showNotice(`${friendly(error)} 未清空已有密钥，请刷新重试。`);
    } finally {
      state.loading = false;
      setControls();
    }
  }

  async function refresh() {
    state.epoch += 1;
    clearSecret();
    if ($("#accountAccessSecretDialog")?.open) $("#accountAccessSecretDialog").close();
    try {
      await request("/api/access/me");
      state.ready = true;
      setStateLabel("已接入");
      showNotice("");
      setControls();
      await loadKeys({ showErrors: true });
    } catch (error) {
      renderSignedOut(error);
    }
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

  async function selectForCopy(value, button, message = "") {
    if (!value) return;
    const manual = $("#accountAccessManualCopy");
    const feedback = $("#accountAccessSecretFeedback");
    if (!manual) return;
    try {
      if (!navigator.clipboard?.writeText) throw new Error("clipboard_unavailable");
      await navigator.clipboard.writeText(value);
      manual.value = value;
      manual.hidden = true;
      if (feedback) feedback.textContent = message || "已复制到剪贴板。";
      showCopyFeedback(button, true);
      return;
    } catch {
      // Preserve a keyboard/touch selection fallback when clipboard access is
      // unavailable (for example, browser permissions or an embedded webview).
    }
    manual.value = value;
    manual.hidden = false;
    manual.focus();
    manual.select();
    if (feedback) feedback.textContent = "浏览器未授权直接复制，内容已选中；请使用系统复制操作。";
    showCopyFeedback(button, false);
  }

  function apiGenerationExample(origin, apiKey) {
    const en = globalThis.document?.documentElement?.lang === "en";
    return `// ${en ? "Node.js 18+. Creates a project, submits one real generation request and polls for results. Charges may apply." : "Node.js 18+。本示例会创建项目、提交一次真实生图并轮询结果。"}
// ${en ? "Save as a UTF-8 .mjs file and run it with Node.js." : "含中文的自定义文案请保存为 UTF-8 的 .mjs 文件，再用 node 运行该文件。"}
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
const projectResponse = await call("/api/v3/creative-agent/projects", { method: "POST", body: JSON.stringify({ user_goal: PROMPT, title: "${en ? "API image example" : "API \\u751f\\u56fe\\u793a\\u4f8b"}", primary_template_id: "general_template" }) });
const projectId = projectResponse.project.project_id;
await call(\`/api/v3/creative-agent/projects/\${projectId}/jobs\`, { method: "POST", body: JSON.stringify({ user_input: PROMPT, template_id: "general_template", metadata: { require_real_images: true, requested_image_count: 1, requested_image_size: "1024x1024" }, auto_generate: { quality_mode: "standard", metadata: { require_real_images: true, requested_image_count: 1, requested_image_size: "1024x1024" } } }) });
for (;;) { const project = await call(\`/api/v3/creative-agent/projects/\${projectId}\`); const jobId = project.project?.job_ids?.at(-1); if (!jobId) { await wait(5000); continue; } for (;;) { const job = await call(\`/api/v3/creative-agent/jobs/\${jobId}\`); if (["generated", "failed", "blocked", "cancelled"].includes(job.status)) { if (job.status !== "generated") throw new Error(JSON.stringify(job)); const exported = await call(\`/api/v3/creative-agent/jobs/\${jobId}/export\`); console.log(new URL(exported.manifest.generated_assets?.[0]?.download_url, BASE_URL).href); break; } await wait(5000); } break; }`;
  }

  function mcpConfig(origin, apiKey) {
    return JSON.stringify({ env: { ALCHEMY_PRODUCT_API_BASE_URL: origin, ALCHEMY_PRODUCT_SESSION_TOKEN: apiKey } }, null, 2);
  }

  async function createKey(event) {
    event.preventDefault();
    if (state.creating || !state.ready || state.activeCount >= 5) return;
    state.creating = true;
    setControls();
    showNotice("");
    const epoch = state.epoch;
    try {
      const name = $("#accountAccessKeyName")?.value.trim() || "我的 API";
      const lifetimeValue = $("#accountAccessKeyLifetime")?.value ?? "";
      const payload = await request("/api/access/keys", {
        method: "POST",
        body: {
          name, expires_in_days: lifetimeValue ? Number(lifetimeValue) : null,
          v2_response_mode: $("#accountAccessKeyForm").elements.v2_response_mode?.value || "full",
        },
      });
      if (epoch !== state.epoch || !secretPattern.test(payload?.secret || "")) throw new Error("invalid_response");
      state.secret = payload.secret;
      $("#accountAccessSecretInput").value = state.secret;
      $("#accountAccessKeyName").value = "";
      $("#accountAccessSecretDialog").showModal();
      await loadKeys({ showErrors: false });
    } catch (error) {
      if (error.status === 401 || error.status === 403) renderSignedOut(error);
      else showNotice(error.unknown || error.message === "invalid_response" ? "没有收到完整密钥，创建可能已成功。请先刷新列表确认，不要连续重复点击。" : friendly(error));
    } finally {
      state.creating = false;
      setControls();
    }
  }

  function openRevoke(item) {
    state.revokeTarget = item;
    $("#accountAccessRevokeDescription").textContent = `${item.name || "我的 API"} · ${item.masked || "alk_…"}`;
    $("#accountAccessRevokeFeedback").textContent = "";
    $("#accountAccessConfirmRevoke").disabled = false;
    $("#accountAccessRevokeDialog").showModal();
  }

  async function revoke() {
    if (!state.revokeTarget) return;
    const button = $("#accountAccessConfirmRevoke");
    if (button.disabled) return;
    button.disabled = true;
    try {
      await request(`/api/access/keys/${encodeURIComponent(state.revokeTarget.id)}/revoke`, { method: "POST", body: {} });
      $("#accountAccessRevokeDialog").close();
      showNotice("密钥已停用，新的 API/MCP 请求将被拒绝。");
      await loadKeys({ showErrors: true });
    } catch (error) {
      $("#accountAccessRevokeFeedback").textContent = friendly(error) + (error.unknown ? " 请刷新确认状态。" : "");
    } finally {
      button.disabled = false;
    }
  }

  function setView(view = "overview") {
    const shell = accountShell();
    shell.querySelectorAll("[data-account-view]").forEach((panel) => {
      panel.hidden = panel.dataset.accountView !== view;
    });
    shell.querySelectorAll("[data-account-view-target]").forEach((button) => {
      const active = button.dataset.accountViewTarget === view;
      button.classList.toggle("active", active);
      button.setAttribute("aria-selected", String(active));
    });
    if (view === "access") refresh();
    document.dispatchEvent(new CustomEvent("alchemy:account-view", { detail: { view } }));
  }

  function bind() {
    const serviceAddress = $("#accountAccessServiceAddress");
    if (serviceAddress) serviceAddress.value = location.origin;
    window.AlchemyV2Mode?.createBefore($("#accountAccessCreateBtn"));
    $("#accountAccessKeyForm")?.addEventListener("submit", createKey);
    $("#accountAccessRefreshBtn")?.addEventListener("click", () => refresh());
    $("#accountAccessConfirmRevoke")?.addEventListener("click", revoke);
    document.querySelectorAll("[data-account-access-close-secret]").forEach((button) => button.addEventListener("click", () => { clearSecret(); $("#accountAccessSecretDialog")?.close(); }));
    document.querySelectorAll("[data-account-access-cancel-revoke]").forEach((button) => button.addEventListener("click", () => $("#accountAccessRevokeDialog")?.close()));
    $("#accountAccessSecretDialog")?.addEventListener("cancel", clearSecret);
    $("#accountAccessSecretDialog")?.addEventListener("close", clearSecret);
    $("#accountAccessRevokeDialog")?.addEventListener("close", () => { state.revokeTarget = null; });
    $("[data-account-access-copy-secret]")?.addEventListener("click", (event) => selectForCopy(state.secret, event.currentTarget));
    $("[data-account-access-copy-api]")?.addEventListener("click", (event) => selectForCopy(apiGenerationExample(location.origin, state.secret), event.currentTarget));
    $("[data-account-access-copy-mcp]")?.addEventListener("click", (event) => selectForCopy(
      window.alchemyMcpInstallInstructions(location.origin), event.currentTarget, "安装指令已复制。请粘贴到 Codex 会话。",
    ));
    $("[data-account-access-copy-mcp-env]")?.addEventListener("click", (event) => selectForCopy(mcpConfig(location.origin, state.secret), event.currentTarget));
    $("[data-account-access-copy-address]")?.addEventListener("click", (event) => selectForCopy(location.origin, event.currentTarget, "服务地址已复制到剪贴板。"));
    document.addEventListener("click", (event) => {
      const viewButton = event.target.closest("[data-account-view-target]");
      if (viewButton && accountShell().contains(viewButton)) {
        event.preventDefault();
        setView(viewButton.dataset.accountViewTarget || "overview");
      }
      const opener = event.target.closest("[data-account-open]");
      if (opener) {
        event.preventDefault();
        if (typeof window.openAccountCenter === "function") window.openAccountCenter(opener.dataset.accountOpen || "overview");
        else if (opener.dataset.mobileOpen === "account") window.setTimeout(() => {
          const view = opener.dataset.accountOpen || "overview";
          const panel = accountShell().querySelector(`[data-account-view="${view}"]`);
          // The mobile shell sets the view before loading its visible sections.
          if (!panel || panel.hidden) setView(view);
        }, 0);
      }
    });
    window.addEventListener("pagehide", () => { state.epoch += 1; clearSecret(); if ($("#accountAccessSecretDialog")?.open) $("#accountAccessSecretDialog").close(); });
    window.addEventListener("storage", (event) => { if (event.key === sessionKey || event.key === null) renderSignedOut(errorWithCode("session_login_required", 401)); });
  }

  bind();
  window.AlchemyAccountAccess = { refresh, setView };
})();
