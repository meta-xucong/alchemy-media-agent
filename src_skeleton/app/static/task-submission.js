// A batch can be alternatives on one canvas. Only infer separate frames
// when the user asks for them. The server validates the final output list.
function alchemyGeneralVariationMode(prompt, {requestedCount, hasReference, selectedSize}) {
  const text = String(prompt || "").toLowerCase().replace(/“[^”]*”|"[^"]*"|「[^」]*」|\x60[^\x60]*\x60/g, "");
  const count = Number.parseInt(requestedCount, 10);
  const sizes = text.match(/\d+(?:\.\d+)?\s*[:：x×]\s*\d+(?:\.\d+)?/g) || [];
  const orientations = [/竖版|竖图|竖屏|竖向|\b(?:vertical|portrait)\b/, /方图|方形|方版|\bsquare\b/,
    /横版|横图|横屏|横向|\b(?:landscape|horizontal)\b/].filter(pattern => pattern.test(text));
  const hasCanvas = sizes.length || (selectedSize && selectedSize !== "auto") ||
    /横版|横向|方图|正方形|\b(?:square|landscape|horizontal)\b/.test(text);
  if (count === 1) {
    if (!hasCanvas && /适配|改版|裁[切剪](?:成|为|到)|\b(?:adapt(?:ation|ing)?|crop\s+(?:to|into))\b/.test(text)) {
      return "format_layout_adaptation";
    }
  } else {
    const distinct = new Set(sizes.map(size => size.replace(/\s/g, "").replace("：", ":").replace("×", "x")));
    const uniform = /每张|全部同|统一画幅|\b(?:each|all in|same format)\b/.test(text);
    const adapt = /适配|(?:多(?:个|种)?|不同的?)(?:尺寸|画幅|比例|版式)|\b(?:adapt(?:ation|ations|ed|ing)?|(?:different|multiple|various)\s+(?:formats|sizes|ratios|layouts))\b/.test(text);
    if ((sizes.length === count && distinct.size > 1) || (!sizes.length && (orientations.length > 1 || (!uniform && adapt)))) {
      return "format_layout_adaptation";
    }
  }
  if (/探索|不同方向|不同概念|尝试新风格|不同风格|多种风格|explore|different directions|different concepts|try new styles|different styles|new concepts/.test(text)) return "creative_exploration";
  if (/沿.{0,12}方向.{0,12}(一组|系列|套图)|套图|一组|系列|组图|延展|扩展|\b(series|suite|set|extend|campaign)\b/.test(text)) return "delivery_suite";
  if (/相似|备选|多给|挑选|同一|同款|不同姿势|不同角度|similar|alternative|same person|same product|different pose|different angle/.test(text)) return "selection_candidates";
  if (count > 1 || hasReference) return "selection_candidates";
  return "delivery_suite";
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

  return { bind, pending, submit, followV2 };
})();

// One user action owns one immutable request. Only recover a lost transport receipt.
globalThis.postAlchemyTask = async function postAlchemyTask(send, path, options, getToken) {
  const { taskSubmission, ...args } = options;
  if (taskSubmission === "v2" || taskSubmission === "lab") {
    return globalThis.AlchemyReceipts.submit(taskSubmission, send, path, args, getToken);
  }
  const owner = getToken();
  const key = alchemyTaskId();
  if (taskSubmission === "v1") args.body = { ...args.body, idempotency_key: key };
  else args.headers = { ...args.headers, "Idempotency-Key": key };
  const snapshot = JSON.stringify(args.body);
  for (let attempt = 0; ; attempt++) {
    try {
      return await send(path, { ...args, body: JSON.parse(snapshot) });
    } catch (error) {
      const lostReceipt = error?.name === "TypeError" || [502, 503, 504].includes(error?.status);
      if (attempt || !lostReceipt || args.signal?.aborted || getToken() !== owner) throw error;
    }
  }
};
