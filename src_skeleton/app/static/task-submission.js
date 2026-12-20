// A batch can be alternatives on one canvas. Only infer separate frames
// when the user asks for them. The server validates the final output list.
function alchemyGeneralVariationMode(prompt, {requestedCount, hasReference, selectedSize}) {
  const text = String(prompt || "").toLowerCase().replace(/“[^”]*”|"[^"]*"|「[^」]*」|\x60[^\x60]*\x60|‘[^’]*’|(?:^|\s)'[^'\n]+'/g, "");
  const count = Number.parseInt(requestedCount, 10);
  if (count === 1) {
    const hasCanvas = (selectedSize && selectedSize !== "auto") ||
      /\d\s*[:：x×]\s*\d|横版|横向|方图|正方形|\b(?:square|landscape|horizontal)\b/.test(text);
    if (!hasCanvas && /适配|改版|裁[切剪](?:成|为|到)|\b(?:adapt(?:ation|ing)?|crop\s+(?:to|into))\b/.test(text)) {
      return "format_layout_adaptation";
    }
  } else if (alchemyFormatSetRequested(text, count)) {
    return "format_layout_adaptation";
  }
  if (/探索|不同方向|不同概念|尝试新风格|不同风格|多种风格|explore|different directions|different concepts|try new styles|different styles|new concepts/.test(text)) return "creative_exploration";
  if (/沿.{0,12}方向.{0,12}(一组|系列|套图)|套图|一组|系列|组图|延展|扩展|\b(series|suite|set|extend|campaign)\b/.test(text)) return "delivery_suite";
  if (/相似|备选|多给|挑选|同一|同款|不同姿势|不同角度|similar|alternative|same person|same product|different pose|different angle/.test(text)) return "selection_candidates";
  if (count > 1 || hasReference) return "selection_candidates";
  return "delivery_suite";
}

// This only supplies a hint to both clients. V3 binds the actual frames on the server.
function alchemyFormatSetRequested(text, count) {
  const event = new RegExp([
    /(?<reset>[,，。.;；!?\n]|\b(?:but|instead)\b|而是|改为)/,
    /(?<output>\b(?:create|generate|output|render)\b|生成|输出|做成)/,
    /(?<source>\b(?:reference|source|original|example)\b|参考|原图|示例)/,
    /(?<negative>\b(?:not|no|never|avoid|without)\b|不要|不是|避免|不得)/,
    /(?<multiple>(?:多(?:个|种)?|不同的?)(?:尺寸|画幅|比例|版式)|(?:尺寸|版式|画幅)适配|\b(?:format adaptations|(?:different|multiple|various)\s+(?:formats|sizes|ratios|layouts))\b)/,
    /(?<uniform>(?:统一|同一)(?:种|的)?(?:画幅|尺寸|比例)|\b(?:same|uniform|single|consistent)\s+(?:aspect ratio|canvas|format|orientation|size)\b)/,
    /(?<size>\d+(?:\.\d+)?\s*[:：x×]\s*\d+(?:\.\d+)?)/,
    /(?<vertical>竖版|竖图|竖屏|竖向|\b(?:vertical|portrait)\b)/,
    /(?<square>方图|正?方形|方版|\bsquare\b)/,
    /横版|横图|横屏|横向|\b(?:landscape|horizontal)\b/,
  ].map(pattern => pattern.source).join("|"), "g");
  const join = /^\s*(?:formats?|versions?|layouts?|images?|posters?|covers?|banners?|版式|海报|封面|图片)?\s*(?:[,，、/;+；&\n]\s*(?:and\s+)?|\band\s+|和|与|及|以及|再来|再做)\s*(?:(?:one|a|another|the other|then|one in)\s+|(?:the )?(?:second|third|fourth|\d+)(?: image| version)?\s*[:：]?\s*|(?:另?一|第[一二三四五六七八九十\d]+)(?:张|幅|版)(?:做|用|为|是|[:：])?\s*)?$/;
  const sizes = [], groups = [];
  let end, source = false, negative = false, multiple = false, uniform = false;
  for (const match of text.matchAll(event)) {
    const token = match.groups;
    if (token.reset) { source = negative = false; continue; }
    if (token.source) { source = true; continue; }
    if (token.negative) { negative = true; continue; }
    if (token.output) { source = false; continue; }
    const next = match.index + match[0].length;
    if (source || negative || /^\s*(?:references?\b|sources?\b|examples?\b|参考|原图|示例)/.test(text.slice(next))) continue;
    if (token.multiple) { multiple = true; continue; }
    if (token.uniform) { uniform = true; continue; }
    if (token.size) {
      sizes.push(token.size.replace(/\s/g, "").replace("：", ":").replace("×", "x"));
      continue;
    }
    if (end === undefined || !join.test(text.slice(end, match.index))) groups.push([]);
    groups[groups.length - 1].push({word: match[0], start: match.index, end: next,
      axis: token.vertical ? "vertical" : token.square ? "square" : "horizontal"});
    end = next;
  }
  if (sizes.length) return sizes.length === count && new Set(sizes).size > 1;
  if (uniform || /(?:统一|每张|全部|所有|张(?:图片?|海报|照片)?(?:都|均))(?:图片?|海报|照片)?(?:都|均)?(?:要|用|为|使用|保持|是|输出)?(?:横版|竖版|方图|正?方形)/.test(text) ||
      /\b(?:both|all|each|every|same|uniform|consistent)\s+(?:(?:images?|outputs?|pictures?|posters?)\s+)?(?:(?:must|should|be|in|use|are|a|the)\s+)*(?:square|vertical|horizontal)\b(?!\s*(?:and\b|\/|&))/.test(text)) return false;
  if (multiple) return true;
  const lists = groups.filter(group => {
    if (new Set(group.map(item => item.axis)).size < 2) return false;
    const tail = text.slice(group[group.length - 1].end).trimStart();
    if (/^(?:(?:formats?|versions?|canvases|canvas|orientations?|layouts?|modes?|frames?)\b|版式|画幅|画布|比例)/.test(tail)) return true;
    if (group.every(item => /^(?:portrait|landscape)$/.test(item.word)) &&
        !/(?:^|\b(?:one|first(?: image| version)?|formats?|versions?|orientations?|outputs?|create|make|generate))\s*[:=]?\s*$/.test(text.slice(0, group[0].start))) return false;
    return /^(?:$|[,，。.!?;；]|各|两种|三种|(?:images?|pictures?|photos?|posters?|prints?|illustrations?|covers?|banners?|landscapes?|portraits?)\b|图|画|照片|海报|封面|风景|人像|插画|构图|壁纸)/.test(tail);
  });
  return lists.length === 1 && lists[0].length === count;
}

function alchemyTaskId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // Older WebViews may expose only getRandomValues.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (value, index) =>
    ([4, 6, 8, 10].includes(index) ? "-" : "") + value.toString(16).padStart(2, "0")
  ).join("");
}

// V2 and Lab share one in-flight action per product and signed-in tab.
// Only a submission UUID or accepted V2 run ID survives a reload. A restored page can read the receipt,
// never reconstruct a paid request from whatever happens to be in the form.
globalThis.AlchemyReceipts = (() => {
  const products = {
    lab: { button: "labGenerateBtn", lookup: "/api/lab/rare-style-explorer/submissions/" },
    v2: { button: "v2RunBtn", lookup: "/creative/submissions/" },
  };
  const active = new Map();
  const watching = new Map();
  const memory = new Map();
  let account = "";
  let token;
  let readToken;
  const changed = () => new Error("Account changed. Check the original account’s history.");
  const current = (product, getToken) => {
    const session = getToken();
    if (readToken && session !== token) throw changed();
    return { product, session, getToken, account, slot: "alchemy.receipt." + product + "." + account };
  };
  const same = ctx => ctx.session === ctx.getToken() && ctx.account === account;

  function pendingId(ctx) {
    if (ctx.account) {
      try {
        const saved = globalThis.sessionStorage?.getItem(ctx.slot);
        if (saved) return saved;
      } catch { /* session storage disabled */ }
    }
    const entry = memory.get(ctx.slot);
    return entry && (ctx.account || entry.session === ctx.session) ? entry.id : null;
  }

  function remember(ctx, id) {
    if (id) memory.set(ctx.slot, { id, session: ctx.account ? undefined : ctx.session });
    else memory.delete(ctx.slot);
    if (!ctx.account) return;
    try {
      if (id) globalThis.sessionStorage?.setItem(ctx.slot, id);
      else globalThis.sessionStorage?.removeItem(ctx.slot);
    } catch { /* In a restricted WebView keep the current page protected. */ }
  }

  function render(product) {
    renderActions(product, false);
    if (product === "v2") renderActions(product, true);
  }

  function renderActions(product, simple) {
    const primary = globalThis.document?.getElementById(simple ? "v2SimpleRunBtn" : products[product].button);
    const actions = primary?.closest(simple ? ".simple-actions" : ".composer-actions");
    if (!actions || !readToken) return;
    const ctx = current(product, readToken);
    const id = pendingId(ctx);
    const name = (simple ? "v2Simple" : product) + "ReceiptActions";
    let panel = document.getElementById(name);
    const visible = Boolean(id && !active.has(ctx.slot) && !watching.has(ctx.slot));
    if (!visible) {
      if (panel) {
        panel.remove();
        actions.style.removeProperty("display");
      }
      return;
    }
    if (panel) panel.remove();
    panel = document.createElement("div");
    panel.id = name;
    panel.className = actions.className + " receipt-actions";
    const label = document.createElement("span");
    label.className = "micro-copy";
    label.textContent = id.startsWith("run:") ? "原任务已受理，可继续查询进度。" : "上次提交待确认，查询不会再次扣费。";
    const check = document.createElement("button");
    check.type = "button";
    check.className = "button primary";
    check.textContent = "继续查询";
    const start = document.createElement("button");
    start.type = "button";
    start.className = "button ghost";
    start.textContent = "新建另一张";
    const valid = () => same(ctx) && id === pendingId(ctx) && !active.has(ctx.slot) && !watching.has(ctx.slot);
    check.onclick = async () => {
      if (!valid()) return;
      check.disabled = start.disabled = true;
      try {
        if (product === "lab") await runLabExploration();
        else if (simple) await runV2SimpleMode();
        else await runV2Creative();
      } finally {
        check.disabled = start.disabled = false;
      }
    };
    start.onclick = () => {
      if (!valid()) return;
      const message = document.documentElement.lang.startsWith("en")
        ? "The previous task may still run. Stop checking it and prepare another? Submitting again may incur a new charge."
        : "原任务可能仍在执行。停止查询并准备新任务？再次提交可能另行扣费。";
      if (!globalThis.confirm(message) || !valid()) return;
      remember(ctx, null);
      render(product);
      const notice = "已回到编辑区。原任务可在历史记录中查看。";
      if (product === "lab") {
        updateLabNotice(notice);
        updateLabSessionState("待命");
        if (els.labProgress) els.labProgress.textContent = "";
      } else {
        updateV2Notice(notice);
        updateSimpleNotice("v2", notice);
      }
    };
    panel.append(label, check, start);
    actions.before(panel);
    actions.style.display = "none";
  }

  function bind(ownerId, getToken) {
    account = ownerId ? String(ownerId) : "";
    token = getToken();
    readToken = getToken;
    for (const product of Object.keys(products)) render(product);
    renderOriginals();
  }

  function pending(product, getToken) {
    if (readToken && token !== getToken()) return null;
    return pendingId(current(product, getToken));
  }

  async function submit(product, send, path, options, getToken) {
    const { body, onRecover, receiptOnly, followRun, ...args } = options;
    const snapshot = JSON.stringify(body);
    // A quick click can beat the initial account read on a cold page. Resolve
    // the owner before looking up pending receipts or sending any paid POST.
    if (readToken && !account && getToken()) {
      const session = getToken();
      await refreshVeyraAccount();
      if (session !== getToken()) throw changed();
      if (!account) throw new Error("暂时无法确认登录账号，未提交新任务。");
    }
    const ctx = current(product, getToken);
    const previous = pendingId(ctx);
    const inflight = active.get(ctx.slot);
    if (inflight) {
      if (inflight.session !== ctx.session) throw changed();
      return inflight.promise;
    }
    if (receiptOnly && receiptOnly !== previous) throw changed();
    const id = previous || alchemyTaskId();
    if (!previous) remember(ctx, id);
    const ensureOwner = () => { if (!same(ctx)) throw changed(); };
    const validate = payload => {
      ensureOwner();
      const reference = product === "lab" ? payload?.session?.id : payload?.run_id;
      if (typeof reference !== "string" || !reference.trim()) throw new Error("Missing task receipt");
      return payload;
    };
    const read = async () => {
      ensureOwner();
      const url = products[product].lookup + encodeURIComponent(id);
      return validate(await withRequestDeadline(signal => send(url, {method:"GET", signal})));
    };
    const post = async () => {
      ensureOwner();
      const headers = {...args.headers, "Idempotency-Key":id};
      return validate(await withRequestDeadline(signal => send(path, {
        ...args, headers, body:JSON.parse(snapshot), signal,
      })));
    };
    async function recover() {
      if (product === "v2" && previous?.startsWith("run:")) {
        return validate({ run_id: previous.slice(4) });
      }
      if (previous) return read();
      try {
        return await post();
      } catch (error) {
        ensureOwner();
        if (error.status >= 400 && error.status < 500 && error.status !== 408) {
          remember(ctx, null);
          throw error;
        }
        await onRecover?.();
        try {
          return await read();
        } catch (lookup) {
          // A failed or unreadable lookup is not permission to write. Only
          // this live operation still has its exact original request.
          if (lookup.status !== 404) throw lookup;
          return post();
        }
      }
    }

    const promise = recover();
    active.set(ctx.slot, {session:ctx.session, promise});
    try {
      const result = await promise;
      ensureOwner();
      remember(ctx, product === "v2" && followRun ? "run:" + result.run_id : null);
      return result;
    } catch (error) {
      if (!same(ctx)) throw changed();
      if (!pendingId(ctx)) throw error;
      throw Object.assign(new Error("Unconfirmed submission"), { pendingReceipt:true, cause:error });
    } finally {
      active.delete(ctx.slot);
      if (same(ctx)) render(product);
    }
  }
  // Status reads cannot submit or resume settlement. Save the ID across
  // refreshes until a matching terminal response or an explicit user reset.
  async function followV2(initial, fresh, getToken, { read, delay, settlement, terminal, update, retry }) {
    const ctx = current("v2", getToken);
    const id = "run:" + initial.run_id;
    const deadline = Date.now() + 20 * 60 * 1000;
    const later = "查询已暂停，请稍后继续查询原任务。";
    const accountNotice = "查询已暂停，请确认登录的是原账号。";
    function pause(message) {
      throw Object.assign(new Error(message), { pollPaused: true });
    }
    function checkOwner() {
      if (!same(ctx) || pendingId(ctx) !== id || watching.get(ctx.slot) !== ctx) pause(accountNotice);
    }
    function finished(run) {
      if (run.status === "pending_confirmation") pause(language(
        "原任务执行情况待核实，请保留编号，不要重新提交。", "Keep the original ID for manual verification. Do not resubmit."));
      if (settlement(run)) pause("图片已保留，结算已暂停。处理后请继续查询原任务。");
      if (!terminal(run)) return false;
      remember(ctx, null);
      return true;
    }
    if (watching.has(ctx.slot)) pause(later);
    watching.set(ctx.slot, ctx);
    try {
      checkOwner();
      render("v2");
      if (finished(initial)) return initial;
      let wait = fresh ? 800 : 0;
      let errors = 0;
      let visible = false;
      for (let attempt = 1; ; attempt++) {
        if (Date.now() + wait >= deadline) pause(later);
        if (wait) await delay(wait);
        checkOwner();
        if (Date.now() >= deadline) pause(later);
        let run;
        try {
          run = await read();
        } catch (error) {
          checkOwner();
          const status = error?.status;
          if (status === 401 || status === 403) pause(accountNotice);
          errors++;
          if (status === 404) {
            // Only a just-admitted operation can still be reaching the read side.
            if (!fresh || visible || attempt >= 3) pause("暂时找不到原任务，请核对账号，稍后继续查询。");
          } else if (errors >= 5 || (status && status < 500 && ![408, 429].includes(status))) {
            pause(later);
          }
          const header = error?.retryAfter?.trim() || "";
          const minimum = /^\d+$/.test(header) ? Number(header) * 1000 : Date.parse(header) - Date.now();
          wait = Math.max(2000 * 2 ** (errors - 1), minimum || 0);
          if (Date.now() + wait >= deadline) pause(later);
          retry(errors);
          continue;
        }
        checkOwner();
        if (run?.run_id !== initial.run_id || !run.status) pause("任务编号不匹配，已停止查询，请核对历史记录。");
        visible = true;
        errors = 0;
        wait = 2000;
        if (finished(run)) return run;
        update(run, attempt);
      }
    } finally {
      watching.delete(ctx.slot);
      if (same(ctx)) render("v2");
    }
  }

  // A V1 reload may already have a different session. V3 projects are
  // independent. Persist identifiers only, never a prompt or credentials.
  const language = (zh, en) => globalThis.document?.documentElement?.lang?.startsWith("en") ? en : zh;
  const unconfirmed = () => Object.assign(new Error(language(
    "上次提交待确认，请先查询原任务。", "Check your previous submission before starting another.")), {pendingReceipt:true});
  const slotFor = (p, parent) => "alchemy.original." + account + "." + p + (p === "v3" ? "." + parent : "");
  const fallback = new Map();
  function original(product, parent) {
    if (!account || readToken() !== token) return null;
    const slot = slotFor(product, parent);
    if (fallback.has(slot)) return fallback.get(slot);
    try {
      const saved = globalThis.localStorage?.getItem(slot);
      if (saved) return JSON.parse(saved);
      if (globalThis.localStorage) return null;
    } catch { /* Storage is unavailable in some WebViews. */ }
    return fallback.get(slot) || null;
  }
  function save(slot, value) {
    try {
      if (value) globalThis.localStorage.setItem(slot, JSON.stringify(value));
      else globalThis.localStorage.removeItem(slot);
      fallback.delete(slot);
    } catch { fallback.set(slot, value); }
  }
  function terminal(product, job) {
    if (product === "v1") return ["ready","failed","provider_not_configured","rejected","canceled"].includes(job?.status);
    if (typeof mobileV3JobHasTerminalOutcome === "function") return mobileV3JobHasTerminalOutcome(job);
    if (typeof v3JobHasTerminalOutcome === "function") return v3JobHasTerminalOutcome(job);
    return ["generated","selected","failed","blocked"].includes(job?.status);
  }
  function observe(product, parent, job, operation) {
    const saved = original(product, parent);
    if (!saved) return;
    const id = product === "v1" ? job?.id : job?.job_id;
    if (saved.job ? saved.job !== id : !saved.op || saved.op !== operation) return;
    const slot = slotFor(product, parent);
    if ((id && terminal(product, job)) || (operation && job?.state === "planning_failed")) save(slot, null);
    else if (id) save(slot, {...saved, job:id});
    renderOriginals();
  }
  async function checkOriginal(product, parent, send) {
    const saved = original(product, parent);
    if (!saved) throw changed();
    const ctx = current(product, readToken);
    const slot = slotFor(product, parent);
    const ensure = () => {
      if (!same(ctx) || original(product, parent)?.key !== saved.key) throw changed();
    };
    const read = async url => {
      ensure();
      const result = typeof withRequestDeadline === "function"
        ? await withRequestDeadline(signal => send(url, {method:"GET", signal}))
        : await send(url, {method:"GET"});
      ensure();
      return result;
    };
    const v3 = product === "v3";
    const root = v3 ? "/api/v3/creative-agent" : "/v1";
    const base = root + (v3 ? "/projects/" : "/sessions/") + encodeURIComponent(saved.parent);
    const receipt = await read(base + (v3 ? "/job-submissions/" : "/image-submissions/") + encodeURIComponent(saved.key));
    if ((v3 ? receipt?.project_id : receipt?.session_id) !== saved.parent ||
        (saved.job && receipt.job_id !== saved.job) || (saved.op && receipt.operation_id !== saved.op)) throw unconfirmed();
    let jobId = receipt.job_id;
    if (v3 && !receipt.operation_id) throw unconfirmed();
    if (v3 && !jobId) {
      const op = await read(base + "/planning-operations/" + encodeURIComponent(receipt.operation_id));
      if (op?.operation_id !== receipt.operation_id || (op.project_id && op.project_id !== saved.parent)) throw unconfirmed();
      if (op.state !== "completed") {
        if (op.job_id) throw unconfirmed();
        save(slot, op.state === "planning_failed" ? null : {...saved, op:receipt.operation_id});
        return op;
      }
      // Planning can finish after the receipt read. Follow only this
      // operation's bound job, never the current project or its latest job.
      jobId = op.job_id;
    }
    if (!jobId) throw unconfirmed();
    const job = await read(root + (v3 ? "/jobs/" : "/image/jobs/") + encodeURIComponent(jobId) + "?read_only=true");
    if ((v3 ? job?.job_id : job?.id) !== jobId || !job?.status) throw unconfirmed();
    if (v3) {
      for (const field of [job, job.metadata]) {
        if ((field?.project_id && field.project_id !== saved.parent) ||
            (field?.operation_id && field.operation_id !== receipt.operation_id)) throw unconfirmed();
      }
    } else if (job.session_id && job.session_id !== saved.parent) throw unconfirmed();
    save(slot, terminal(product, job) ? null : {...saved, job:jobId, op:receipt.operation_id});
    return job;
  }

  function renderOriginals() {
    if (!globalThis.document?.createElement || !readToken) return;
    const project = typeof receiptProjectId === "function" ? receiptProjectId() : "";
    for (const name of ["generateBtn", "v1SimpleRunBtn", "v3CreateJobBtn", "mobileV3GenerateBtn"]) {
      const button = document.getElementById(name);
      if (!button?.parentElement) continue;
      const product = name.toLowerCase().includes("v3") ? "v3" : "v1";
      const saved = original(product, project);
      const id = name + "Original";
      document.getElementById(id)?.remove();
      if (!saved || (typeof receiptBusy === "function" && receiptBusy(product))) continue;
      const slot = slotFor(product, project);
      const ctx = current(product, readToken);
      const valid = () => same(ctx) && (product !== "v3" || receiptProjectId() === project);
      const panel = document.createElement("div");
      panel.id = id;
      panel.className = "composer-actions receipt-actions";
      panel.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;align-items:center;min-width:0";
      const label = document.createElement("span");
      label.className = "micro-copy";
      label.style.cssText = "flex:1 1 100%;overflow-wrap:anywhere";
      label.textContent = language("原任务待确认，查询不会重新扣费。", "Check your previous task without a new charge.") + " " + saved.key;
      const check = document.createElement("button");
      const another = document.createElement("button");
      check.type = another.type = "button";
      check.className = "button primary";
      another.className = "button ghost";
      check.textContent = language("查询原任务", "Check original");
      another.textContent = language("新建另一张", "Start another");
      const ready = () => valid() && original(product, project)?.key === saved.key && !active.has(slot);
      check.onclick = async () => {
        if (!ready()) return;
        check.disabled = another.disabled = true;
        try {
          const job = await checkOriginal(product, project, request);
          if (!valid()) return;
          showOriginalTask(product, job);
          renderOriginals();
        } catch {
          if (valid()) label.textContent = language("暂时无法确认，请保留原编号稍后查询。", "Keep this ID and check again later.") + " " + saved.key;
        } finally {
          check.disabled = another.disabled = false;
        }
      };
      another.onclick = () => {
        if (!ready() || !globalThis.confirm(language("原任务可能仍在执行。另建任务可能再次收费，确定继续？",
          "Your previous task may still run. A new submission may incur another charge. Continue?")) || !ready()) return;
        save(slot, null);
        renderOriginals();
      };
      panel.append(label, check, another);
      button.parentElement.before(panel);
    }
  }

  async function postOriginal(product, send, path, options, getToken) {
    const {submissionParent, ...args} = options;
    const snapshot = JSON.stringify(args.body);
    const parent = product === "v1" ? submissionParent || args.body.session_id :
      decodeURIComponent(path.match(/\/projects\/([^/]+)\/jobs$/)?.[1] || "");
    const owner = getToken();
    if (readToken && !account && owner) {
      await refreshVeyraAccount();
      if (!account || getToken() !== owner) throw changed();
    }
    const ctx = current(product, getToken);
    if (account && !parent) throw changed();
    const slot = slotFor(product, parent);
    const run = async () => {
      if (!same(ctx)) throw changed();
      if (active.has(slot) || original(product, parent)) throw unconfirmed();
      const key = alchemyTaskId();
      const record = {key, parent};
      active.set(slot, record);
      if (account) save(slot, record);
      const stillOurs = () => same(ctx) && (!ctx.account || original(product, parent)?.key === key);
      try {
        for (let attempt = 0; ; attempt++) {
          try {
            if (!stillOurs()) throw changed();
            const body = JSON.parse(snapshot);
            const headers = {...args.headers};
            if (product === "v1") body.idempotency_key = key;
            else headers["Idempotency-Key"] = key;
            const submit = signal => send(path, {...args, headers, body, signal});
            const result = typeof withRequestDeadline === "function"
              ? await withRequestDeadline(submit, 60000, args.signal) : await submit(args.signal);
            if (!stillOurs()) throw changed();
            if (account) {
              const job = product === "v1" ? result?.id : result?.job_id;
              const op = product === "v3" && result?.metadata?.current_operation?.operation_id;
              if (!job && !op) throw unconfirmed();
              save(slot, job && terminal(product, result) ? null : {...record, job, op});
            }
            return result;
          } catch (error) {
            if (!stillOurs()) throw error;
            if (!attempt && !args.signal?.aborted &&
                (error?.name === "TypeError" || [502,503,504].includes(error?.status))) continue;
            if (!attempt && error?.status >= 400 && error.status < 500 && ![408,425].includes(error.status)) {
              if (account) save(slot, null);
              throw error;
            }
            if (!account) throw error;
            throw unconfirmed();
          }
        }
      } finally {
        active.delete(slot);
        if (same(ctx)) renderOriginals();
      }
    };
    if (!account || !globalThis.navigator?.locks) return run();
    return navigator.locks.request(slot, {ifAvailable:true}, lock => {
      if (!lock) throw unconfirmed();
      return run();
    });
  }
  // Both clients render the same safe copy on polling, reopen and receipt recovery.
  function sourcePlanningMessage(code) {
    switch (code) {
      case "source_image_required": return "这次编辑需要原图。请上传原图或选择项目中的原图后再试。如需从零创作，请在需求里说明。尚未发送生图请求。";
      case "source_analysis_request_rejected": return "参考图分析服务拒绝了请求，请联系管理员检查模型和参数配置。尚未发送生图请求。";
      case "source_analysis_unauthorized": return "参考图分析服务认证失败，请联系管理员检查访问权限。尚未发送生图请求。";
      case "source_analysis_rate_limited": return "参考图分析服务当前限流，请稍后重试。尚未发送生图请求。";
      case "source_analysis_timeout": return "参考图分析超时，请稍后重试。尚未发送生图请求。";
      case "source_analysis_invalid_response": return "参考图分析服务返回了无法读取的结果，请稍后重试。尚未发送生图请求。";
      case "source_analysis_unavailable": return "参考图分析服务暂时不可用，请稍后重试。尚未发送生图请求。";
      case "source_input_required": return "当前参考图无法满足这次要求，请检查所选原图与需求是否一致。尚未发送生图请求。";
      default: return "";
    }
  }
  return { bind, pending, submit, followV2, postOriginal, original, checkOriginal, observe, renderOriginals, sourcePlanningMessage };
})();

// One user action owns one immutable request. Only recover a lost transport receipt.
globalThis.postAlchemyTask = async function postAlchemyTask(send, path, options, getToken) {
  const { taskSubmission, ...args } = options;
  if (taskSubmission === "v2" || taskSubmission === "lab") {
    return globalThis.AlchemyReceipts.submit(taskSubmission, send, path, args, getToken);
  }
  return globalThis.AlchemyReceipts.postOriginal(taskSubmission, send, path, args, getToken);
};
