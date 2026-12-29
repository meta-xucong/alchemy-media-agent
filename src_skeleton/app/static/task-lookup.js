// Passive recovery only. No URL inputs, replay, credentials form or background polling.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const panel = $("taskLookup");
  const product = $("lookupProduct"), kind = $("lookupKind");
  const value = $("lookupValue"), parent = $("lookupParent"), errorInput = $("lookupError");
  const button = $("lookupButton"), copy = $("copyLookup");
  const language = () => document.documentElement.lang === "en" ? "en" : "zh-CN";
  const t = (zh, en) => language() === "en" ? en : zh;
  const kinds = {
    v1: ["job", "submission", "sessionKey"], v2: ["run", "job", "submission"],
    v3: ["job", "operation", "submission", "projectKey"], lab: ["session", "submission"],
  };
  const labels = {
    job: ["生图任务", "Image job"], run: ["创意任务", "Creative run"],
    session: ["风格会话", "Style session"], operation: ["规划操作", "Planning operation"],
    submission: ["生图提交键", "Image key"], projectKey: ["创建项目的键", "Project key"],
    sessionKey: ["创建会话的键", "Session key"], diagnostic: ["本地分析错误", "Analyze error"],
  };
  const id = x => typeof x === "string" && /^(?!alk_|awb_|awt_|sk-|bearer|token)[a-z0-9][a-z0-9_-]{0,127}$/i.test(x);
  const uuid = x => /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(x);
  const requestId = x => typeof x === "string" && /^[a-f0-9]{32}$/i.test(x) ? x : undefined;
  const integer = (n, min, max) => Number.isInteger(n) && n >= min && n <= max ? n : undefined;
  const states = new Set(("created pending queued running generating finalizing ready completed generated selected " +
    "partial_success partial failed error planning planned preparing processing reviewing cancelled canceled " +
    "succeeded blocked rejected waiting_for_user blocked_by_policy partially_failed not_found " +
    "retrieving_cases composing_prompt safety_checking planning_failed pending_confirmation").split(" "));
  const stages = new Set(("authorization validation gateway capacity planning generation settlement upload " +
    "delivery receipt request download submit").split(" "));
  const actions = new Set(["check_settlement", "check_original", "check_access", "check_account",
    "check_resource", "fix_request", "retry_read"]);
  let latest, active, catalog;

  // Read the public catalog once on opening the panel. Pasted text never enters a request.
  function loadCatalog() {
    if (!catalog) {
      catalog = fetch($("publicSpec").href, {
        mode: "same-origin", credentials: "omit", redirect: "error", signal: AbortSignal.timeout(8000),
      }).then(r => r.ok ? r.json() : {}).catch(() => ({}));
    }
    return catalog;
  }

  function clear() {
    active?.abort();
    active = null;
    latest = "";
    button.disabled = false;
    $("lookupResult").replaceChildren();
    $("lookupOutput").hidden = $("manualCopy").hidden = true;
    $("manualCopy").textContent = "";
    copy.textContent = t("复制脱敏摘要", "Copy sanitized report");
  }

  function controls() {
    clear();
    const type = kind.value, p = product.value, local = type === "diagnostic";
    if (p === "v1" && type === "submission") value.removeAttribute("maxlength");
    else value.maxLength = 256;
    $("productLabel").textContent = local ? t("未标明时使用", "Fallback product") : t("产品", "Product");
    const context = (type === "submission" && ["v1", "v3"].includes(p)) || type === "operation";
    $("parentControl").hidden = !context;
    $("parentLabel").textContent = p === "v1" ? "session_id" : "project_id";
    $("valueControl").hidden = local;
    $("errorControl").hidden = !local;
    $("valueLabel").textContent = ({job: "job_id", run: "run_id", session: "session_id",
      operation: "operation_id", submission: p === "v1" ? "idempotency_key" : "Idempotency-Key"})[type] || "Idempotency-Key";
    $("errorLabel").textContent = t("错误码或 diagnostic JSON", "Error code or diagnostic JSON");
    $("switchLookup").textContent = local ? t("返回任务查询", "Back to lookup") : t("用错误码排查", "Check an error code");
    $("lookupNote").textContent = local
      ? t("仅在本机解析。请先去掉密钥、提示词和链接。", "Analyzed on this device. Remove credentials, prompts and links first.")
      : t("请用提交任务的账号登录。只查原任务，无需输入 API 密钥。", "Sign in with the original account. No API key is needed.");
    $("lookupHint").textContent = local
      ? t("分析后自动清空输入。只复制排障所需的信息。", "Input is cleared after analysis. The report contains only diagnostic details.")
      : p === "v1" && type === "submission"
      ? t("保留原键中的空格。含换行或超过 3072 字节时请在后端核对原记录。", "Preserve spaces. Check the backend record for keys with line breaks or more than 3072 UTF-8 bytes.")
      : t("查询不会发起生图或扣费。已授权的后台任务仍可能继续并结算。", "This lookup cannot start generation or charge you. Authorized work can continue and settle independently.");
    button.textContent = local ? t("分析错误", "Analyze error") : t("查询原任务", "Look up task");
  }

  function setup(reset) {
    const selected = reset ? "" : kind.value;
    $("kindLabel").textContent = t("查询方式", "Lookup by");
    kind.replaceChildren(...[...kinds[product.value], "diagnostic"].map(k => new Option(t(...labels[k]), k)));
    if (selected) kind.value = selected;
    if (reset) value.value = parent.value = errorInput.value = "";
    controls();
  }

  const localErrors = {
    multiline_key: ["单行输入会丢失换行。请在后端核对原键，勿重新提交。", "This input cannot preserve line breaks. Verify the original key on the backend. Do not resubmit."],
    legacy_key_too_long: ["原键超过 3072 个 UTF-8 字节。请在后端核对原始记录，不要截短或重提。", "This key exceeds 3072 UTF-8 bytes. Check the original backend record. Do not truncate or resubmit."],
    identity_mismatch: ["回执编号不一致或缺失。已停止查询，请核对原记录。", "Missing or conflicting receipt IDs. Check the original record."],
    invalid_identifier: ["请核对原编号。提交键应为 UUID v4，V1 生图键沿用原值。", "Check the ID. Use a UUID v4 for submission keys or the original V1 image key."],
    network_error: ["未能连接到服务。", "Could not connect to the service."],
    billing_finalization_paused: ["图片已保存，结算暂停。", "Images saved. Settlement paused."],
    timeout: ["等待超时。任务可能仍在处理。", "The request timed out. The task may still be running."],
    invalid_json: ["响应格式异常。请凭请求编号核对。", "Invalid response. Check the request ID."],
    empty_response: ["服务未返回内容。", "The response was empty."],
    body_interrupted: ["响应传输中断。", "The response was interrupted."],
    html_response: ["收到网页而非接口数据。请核对服务地址。", "Received HTML. Check your API base URL."],
    unknown_error: ["未识别此错误。请核对错误码或原请求编号。", "Unrecognized error. Check the code or original request ID."],
  };
  const progress = {
    ready: ["任务已完成", "Task complete"], queued: ["任务排队中", "Queued"],
    planning: ["正在规划", "Planning"], processing: ["任务处理中", "In progress"],
    planned: ["规划已完成，等待生成", "Planning complete, awaiting generation"],
    receipt: ["已找回原回执", "Original receipt found"], unknown: ["状态暂未确认", "Status unconfirmed"],
  };
  const stateErrors = {
    partial_success: "task_partial", partial: "task_partial", partially_failed: "task_partial",
    failed: "task_failed", error: "task_failed", blocked: "task_blocked", rejected: "task_blocked",
    cancelled: "task_cancelled", canceled: "task_cancelled", waiting_for_user: "task_waiting",
    pending_confirmation: "task_waiting",
    not_found: "job_not_found", blocked_by_policy: "task_blocked", planning_failed: "planning_unavailable",
  };

  function statusLabel(state) {
    if (["completed", "generated", "ready", "selected", "succeeded"].includes(state)) return "ready";
    return ["queued", "planned", "planning", "receipt", "unknown"].includes(state) ? state : "processing";
  }

  function advice(info) {
    const {code, action, http_status: status, state} = info;
    if (["invalid_identifier", "identity_mismatch", "legacy_key_too_long", "multiline_key"].includes(code)) return "";
    if (code === "source_image_required")
      return t("先补充原图或明确从零创作。不要自动重提。", "Supply the original or request a new design. Do not resubmit automatically.");
    if (code === "billing_finalization_paused" || action === "check_settlement")
      return t("先核对结果和余额，经确认后只处理原任务结算。不要重新生图。", "Check results and balance. Confirm before settling the original job. Do not regenerate.");
    if (status === 401 || status === 403 || action === "check_access")
      return t("核对原账号、登录状态和产品权限。请勿粘贴密钥。", "Check the original account, sign-in and product permissions. Never paste your key.");
    if (status === 404 || status === 409 || code?.includes("not_found"))
      return t("核对账号、产品和原编号。暂未查到回执仍可能已受理，请勿换键重发。", "Verify the account, product and ID. A missing receipt does not rule out acceptance. Do not change keys or resubmit.");
    if (status === 422 || action === "fix_request")
      return t("对照公开规范核对字段。先确认原任务是否已受理。", "Check the fields against OpenAPI. Verify acceptance before making changes.");
    if (code === "task_partial")
      return t("保留已交付的结果，核对未完成项。请勿整组重跑。", "Keep delivered results. Check incomplete items without resubmitting the batch.");
    if (code)
      return t("保留原始回执。稍后只查原任务，勿重新提交。", "Keep the original receipt. Check that task again later without resubmitting.");
    if (state === "receipt")
      return t("这里只确认创建回执。查图片请使用生图提交键或任务编号。", "This confirms creation only. Look up images using the generation key or job ID.");
    if (state === "planned")
      return t("只读查询不会唤醒任务。正常读取原任务可能继续已授权的生成，请勿再次调用 generate。", "Passive lookup does not wake the task. A normal status read may continue authorized work. Do not call generate again.");
    if (statusLabel(state) === "ready")
      return t("用示例包的 --resume 和原任务目录下载结果。", "Use --resume with the original task directory to download results.");
    return t("保存编号，稍后查询同一任务。", "Save the ID and check the same task later.");
  }

  function present(spec, info, ids) {
    const {code, state, http_status: status, request_id: rid, retry_after_seconds: wait, stage} = info;
    const catalogMessage = spec["x-alchemy-errors"]?.[code]?.[language()];
    const label = code ? (catalogMessage || t(...(localErrors[code] || localErrors.unknown_error)))
                       : t(...progress[statusLabel(state)]);
    const result = $("lookupResult");
    result.replaceChildren();
    const add = (tag, text) => {
      if (!text) return;
      const el = document.createElement(tag);
      el.textContent = text;
      result.append(el);
    };
    add("strong", label);
    add("p", advice(info));
    if (wait !== undefined) add("p", t("建议至少等待 " + wait + " 秒再查询。", "Wait at least " + wait + " seconds before checking again."));
    add("code", [info.product.toUpperCase(), status && "HTTP " + status, stage, state, code].filter(Boolean).join(" · "));
    for (const [key, identifier] of Object.entries(ids)) add("code", key + " = " + identifier);
    for (const field of info.fields || []) add("code", field.path + " · " + (field.reason || field.type));
    if (rid) add("code", "request_id = " + rid);
    latest = JSON.stringify(info, null, 2);
    $("lookupOutput").hidden = false;
    copy.hidden = false;
  }

  function diagnosticProduct(value) {
    if (typeof value !== "string") return;
    const name = value.trim().toLowerCase();
    if (name === "access" || Object.hasOwn(kinds, name)) return name;
  }

  // Never copy server prose, arbitrary field names, resource IDs, request bodies or raw JSON.
  function report(spec, raw, read) {
    const d = raw?.diagnostic || raw || {};
    const status = integer(read?.status ?? d.http_status, 100, 599);
    const state = read ? read.state : undefined;
    const code = d.code || stateErrors[state] || (status >= 400 && spec["x-alchemy-http-errors"]?.[status])
      || (Array.isArray(raw?.detail) && raw.detail.some(f => Array.isArray(f?.loc)) && "request_validation_error");
    const known = typeof code === "string" && (Object.hasOwn(localErrors, code)
      || Object.hasOwn(spec["x-alchemy-errors"] || {}, code));
    const safe = {
      product: read ? product.value : diagnosticProduct(d.product) || diagnosticProduct(raw?.product) || product.value,
      state, http_status: status,
      code: known ? code : (!read || code || status >= 400 ? "unknown_error" : undefined),
      stage: stages.has(d.stage) ? d.stage : read?.stage,
      action: actions.has(d.action) ? d.action : undefined,
      request_id: requestId(read?.requestId) || requestId(d.request_id),
      retry_after_seconds: integer(d.retry_after_seconds, 0, 9999999) ?? read?.wait,
    };
    const fields = Array.isArray(d.fields) ? d.fields : raw?.detail;
    if (Array.isArray(fields)) {
      const names = new Set(["body", "header", "query", "path", "Idempotency-Key"]);
      // Only walk published schema properties, including inline metadata.
      // References point to components already covered by the outer loop.
      function collectNames(model) {
        if (!model || typeof model !== "object") return;
        for (const [name, property] of Object.entries(model.properties || {})) {
          names.add(name);
          collectNames(property);
        }
        if (model.items) collectNames(model.items);
        for (const group of ["oneOf", "anyOf", "allOf"]) {
          for (const child of model[group] || []) collectNames(child);
        }
      }
      for (const model of Object.values(spec.components?.schemas || {})) collectNames(model);
      for (const item of Object.values(spec.paths || {})) {
        for (const op of Object.values(item)) for (const param of op.parameters || []) names.add(param.name);
      }
      const fieldErrors = spec["x-alchemy-field-errors"] || {};
      const errors = new Set(("invalid missing too_long too_short string_too_long string_too_short " +
        "literal_error int_parsing string_type extra_forbidden uuid4 greater_than less_than " +
        "greater_than_equal less_than_equal list_type enum bool_parsing").split(" "));
      safe.fields = fields.slice(0, 12).map(field => {
        const loc = Array.isArray(field?.loc) ? field.loc : [];
        const path = field?.path ?? loc.slice(0, 12).reduce((s, part) =>
          Number.isSafeInteger(part) ? s + "[" + part + "]" :
            s + (s ? "." : "") + (typeof part === "string" ? part : "?"), "");
        const valid = typeof path === "string" && path.length <= 150 && path.split(".").every(part =>
          names.has(part.replace(/(?:\[\d{1,6}\])+$/, "")));
        const type = typeof field?.type === "string" && (Object.hasOwn(fieldErrors, field.type) || errors.has(field.type))
          ? field.type : "invalid";
        const bound = AlchemyDeveloper.displayBound(type, field, language() === "en");
        const reason = fieldErrors[type]?.[language()] || (type === "missing" ? t("缺少必填字段", "Required field missing")
          : type === "uuid4" ? t("请使用 UUID v4", "Use a UUID v4")
          : t("请核对字段类型和取值范围", "Check the field type and allowed values"));
        return {path: valid ? path : "body", type, reason, ...bound};
      });
    }
    return safe;
  }

  function parseError() {
    const text = errorInput.value.trim();
    errorInput.value = "";
    if (/^[a-z0-9_]+$/.test(text)) return {code: text};
    try { return JSON.parse(text); } catch { return {code: "unknown_error"}; }
  }

  async function recover(signal, read, ids) {
    const p = product.value, type = kind.value, context = parent.value.trim();
    const v1BodyKey = p === "v1" && type === "submission";
    const key = v1BodyKey ? value.value : value.value.trim();
    if (v1BodyKey && new TextEncoder().encode(key).length > 3072) return {code: "legacy_key_too_long"};
    const isKey = type === "submission" || type.endsWith("Key");
    if ((v1BodyKey ? !key || /^\s*(alk_|awb_|awt_|sk-|bearer|token|https?:\/\/)/i.test(key) : !id(key) || (isKey && !uuid(key)))
        || (!$("parentControl").hidden && !id(context))) return {code: "invalid_identifier"};

    const headers = {"Accept-Language": language(), "X-Alchemy-Diagnostics": "1"};
    try {
      const session = localStorage.getItem("alchemy_veyra_access_token");
      if (session) headers.Authorization = "Bearer " + session;
    } catch { /* Same-origin session cookies remain available. */ }

    let lastPath;
    async function get(path, stage = "receipt", extra = {}) {
      lastPath = path;
      Object.assign(read, {stage, status: undefined, requestId: undefined, wait: undefined});
      const response = await fetch(path, {method: "GET", headers:{...headers,...extra}, signal, mode: "same-origin",
        credentials: "same-origin", redirect: "error", cache: "no-store"});
      read.status = response.status;
      read.requestId = response.headers.get("X-Request-ID");
      const retry = response.headers.get("Retry-After");
      if (/^\d{1,7}$/.test(retry)) read.wait = Number(retry);
      let text;
      try { text = await response.text(); } catch { throw {code: "body_interrupted"}; }
      if (!text.trim()) throw {code: "empty_response"};
      let data;
      try { data = JSON.parse(text); } catch { throw {code: /^\s*</.test(text) ? "html_response" : "invalid_json"}; }
      if (!response.ok) throw {diagnostic: data?.diagnostic || {}};
      if (!data || typeof data !== "object" || Array.isArray(data)) throw {code: "invalid_json"};
      return data;
    }

    function verify(test) {
      if (!test) throw {code: "identity_mismatch"};
    }
    function bind(name, identifier) {
      verify(id(identifier) && (!ids[name] || ids[name] === identifier));
      ids[name] = identifier;
      return identifier;
    }
    function finish(data, status) {
      verify(typeof status === "string" && status);
      read.state = states.has(status) ? status : "unknown";
      // Native state is still authoritative when a large response bypasses projection.
      const hold = AlchemyDeveloper.settlementAction(lastPath, data, ids.run_id || ids.job_id || ids.session_id);
      if (hold || data.diagnostic?.code === "billing_finalization_paused") {
        if (hold) verify(hold.target_id);
        read.stage = "settlement";
        return {code: "billing_finalization_paused", action: "check_settlement"};
      }
      if (p === "v3" && (data.metadata?.delivery_settling || data.metadata?.image_billing?.status === "pending")) {
        read.stage = "settlement";
        read.state = "finalizing";
      }
      return {diagnostic: data.diagnostic || {}};
    }

    if (p === "v1") {
      if (type === "sessionKey") {
        bind("session_id", (await get("/v1/session-submissions/" + key)).session_id);
        read.state = "receipt";
        return {};
      }
      let job = key;
      if (type === "submission") {
        const endpoint = "/v1/sessions/" + context + "/image-submissions";
        const row = id(key) ? await get(endpoint + "/" + key) : await get(endpoint, "receipt", {
          "X-Alchemy-Image-Key": btoa(Array.from(new TextEncoder().encode(key), byte => String.fromCharCode(byte)).join(""))
            .replaceAll("+","-").replaceAll("/","_").replace(/=+$/, ""),
        });
        verify(row.session_id === context);
        bind("session_id", context);
        job = row.job_id;
      }
      const data = await get("/v1/image/jobs/" + bind("job_id", job) + "?read_only=true", "generation");
      verify(data.id === job && (!ids.session_id || data.session_id == null || data.session_id === context));
      return finish(data, data.status);
    }
    if (p === "v2") {
      const row = type === "submission" ? await get("/api/v2/creative/submissions/" + key) : {[type + "_id"]: key};
      verify((row.run_id != null) !== (row.job_id != null));
      const run = row.run_id != null, field = run ? "run_id" : "job_id";
      const target = bind(field, row[field]);
      const path = run ? "/api/v2/creative/runs/" + target + "?view=compact" : "/api/v2/image/jobs/" + target;
      const data = await get(path, "generation");
      verify(data[field] === target);
      return finish(data, data.status);
    }
    if (p === "lab") {
      const expected = type === "submission" ? undefined : AlchemyDeveloper.labId(key);
      const data = await get("/api/lab/rare-style-explorer/" +
        (type === "submission" ? "submissions/" + key : "sessions/" + expected), "generation");
      const session = AlchemyDeveloper.labSessionId(data, expected);
      verify(session);
      bind("session_id", session);
      return finish(data, data.session.status);
    }

    const base = "/api/v3/creative-agent";
    if (type === "projectKey") {
      bind("project_id", (await get(base + "/project-submissions/" + key)).project_id);
      read.state = "receipt";
      return {};
    }
    if (type !== "job") {
      const project = base + "/projects/" + bind("project_id", context);
      if (type === "submission") {
        const row = await get(project + "/job-submissions/" + key);
        verify(row.project_id === context);
        bind("operation_id", row.operation_id);
        if (row.job_id != null && row.job_id !== "") bind("job_id", row.job_id);
      } else {
        bind("operation_id", key);
      }
      const op = await get(project + "/planning-operations/" + ids.operation_id, "planning");
      verify(op.operation_id === ids.operation_id && (op.project_id == null || op.project_id === context));
      if (op.state !== "completed") {
        verify(!ids.job_id || op.job_id === ids.job_id);
        return finish(op, op.state);
      }
      bind("job_id", op.job_id);
    } else {
      bind("job_id", key);
    }
    const data = await get(base + "/jobs/" + ids.job_id + "?read_only=true", "generation");
    verify(data.job_id === ids.job_id);
    for (const source of [data, data.metadata]) {
      for (const [name, expected] of Object.entries(ids)) {
        verify(source?.[name] == null || source[name] === expected);
      }
    }
    return finish(data, data.status);
  }

  async function lookup() {
    if (active) return;
    clear();
    const current = active = new AbortController();
    const local = kind.value === "diagnostic";
    const read = local ? undefined : {}, ids = {};
    const timeout = setTimeout(() => current.abort(), 20000);
    button.disabled = true;
    copy.hidden = true;
    $("lookupOutput").hidden = false;
    $("lookupResult").textContent = t("正在核对…", "Checking…");
    let raw;
    try {
      raw = local ? parseError() : await recover(current.signal, read, ids);
    } catch (error) {
      if (current.signal.aborted) raw = {code: "timeout"};
      else if (error?.diagnostic || Object.hasOwn(localErrors, error?.code)) raw = error;
      else raw = {code: "network_error"};
      if (raw?.code === "identity_mismatch") {
        for (const name of Object.keys(ids)) delete ids[name];
      }
    } finally {
      clearTimeout(timeout);
    }
    const spec = await loadCatalog();
    if (active !== current) return;
    active = null;
    button.disabled = false;
    const info = report(spec, raw, read);
    if (local && info.product !== product.value && Object.hasOwn(kinds, info.product)) {
      product.value = info.product;
      setup(false); // Keep diagnostic mode and prepare the correct task lookup options.
    }
    present(spec, info, ids);
  }

  copy.addEventListener("click", async () => {
    const report = latest;
    if (!report) return;
    try {
      await navigator.clipboard.writeText(report);
      if (report === latest) copy.textContent = t("已复制", "Copied");
    } catch {
      if (report !== latest) return;
      $("manualCopy").hidden = false;
      $("manualCopy").textContent = report;
      $("manualCopy").focus();
      copy.textContent = t("请手动复制下方摘要", "Copy the report below");
    }
  });
  function reset() {
    value.value = parent.value = errorInput.value = "";
    clear();
  }
  window.addEventListener("storage", e => {
    if (!e.key || e.key === "alchemy_veyra_access_token") reset();
  });
  window.addEventListener("pagehide", reset);
  window.addEventListener("hashchange", reset);
  panel.addEventListener("toggle", () => panel.open ? loadCatalog() : reset());
  product.addEventListener("change", () => setup(true));
  kind.addEventListener("change", () => { reset(); controls(); });
  $("switchLookup").addEventListener("click", () => {
    kind.value = kind.value === "diagnostic" ? kinds[product.value][0] : "diagnostic";
    reset();
    controls();
    (kind.value === "diagnostic" ? errorInput : value).focus();
  });
  button.addEventListener("click", lookup);
  // A single-line input would silently merge distinct historical body keys.
  value.addEventListener("paste", event => {
    if (product.value !== "v1" || kind.value !== "submission" ||
        !/[\r\n]/.test(event.clipboardData?.getData("text/plain"))) return;
    event.preventDefault();
    clear();
    value.value = "";
    present({}, {product:"v1", code:"multiline_key"}, {});
  });
  for (const input of [value, parent, errorInput]) {
    input.addEventListener("input", clear);
    if (input !== errorInput) input.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.isComposing && !e.repeat) lookup();
    });
  }
  new MutationObserver(() => setup(false)).observe(document.documentElement, {attributes: true, attributeFilter: ["lang"]});
  setup(true);
})();
