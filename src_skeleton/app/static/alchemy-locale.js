(() => {
  "use strict";

  const storageKey = "alchemy.ui.locale";
  const picker = "[data-alchemy-language]";
  const verbatim = "[translate=no], [data-alchemy-preserve], [contenteditable]:not([contenteditable=false])";
  const literalText = "code, pre, script, style, noscript, textarea, option, svg, kbd, samp";
  const textAttributes = ["aria-label", "aria-description", "aria-valuetext", "alt", "placeholder", "title", "data-tooltip", "data-label"];
  const catalog = window.AlchemyUiEnglish || {};
  const caseTitles = window.AlchemyV2CaseTitles || {};
  const caseSummaries = window.AlchemyV2CaseSummaries || {};
  const hasOwn = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  // Match literal boundaries, never user-supplied regexes. More specific messages
  // take precedence over loose labels such as "Image {0}".
  const messages = new Map();
  for (const [source, english] of Object.entries(window.AlchemyUiMessages || {})) {
    const parts = source.split(/\{\d+\}/u);
    const key = parts[0][0] || "";
    if (!messages.has(key)) messages.set(key, []);
    messages.get(key).push({ parts, english, weight: parts.join("").length });
  }
  for (const group of messages.values()) group.sort((a, b) => b.weight - a.weight);

  function formatMessage(text, depth) {
    for (const key of [text[0], ""]) {
      nextMessage: for (const { parts, english } of messages.get(key) || []) {
        if (!text.startsWith(parts[0]) || !text.endsWith(parts[parts.length - 1])) continue;
        let start = parts[0].length;
        const values = [];
        for (let i = 1; i < parts.length; i++) {
          const end = i === parts.length - 1 ? text.length - parts[i].length : text.indexOf(parts[i], start);
          if (end < start) continue nextMessage;
          values.push(text.slice(start, end));
          start = end + parts[i].length;
        }
        return english.replace(/\{(\d+)\}/gu, (_, index) => translate(values[index], depth + 1)).trim();
      }
    }
    return null;
  }
  const patterns = [
    [/^(\d+)\s*张$/u, (_, count) => `${count} ${count === "1" ? "image" : "images"}`],
    [/^(\d+)\s*个$/u, (_, count) => `${count} ${count === "1" ? "item" : "items"}`],
    [/^(\d+)\s*个项目$/u, (_, count) => `${count} ${count === "1" ? "project" : "projects"}`],
    [/^(\d+)\s*张图片$/u, (_, count) => `${count} ${count === "1" ? "image" : "images"}`],
    [/^(\d+)\s*条事件$/u, (_, count) => `${count} ${count === "1" ? "event" : "events"}`],
    [/^共\s*(\d+)\s*张$/u, (_, count) => `${count} ${count === "1" ? "image" : "images"} total`],
    [/^项目正在规划，本次需求尚未提交。草稿和参考图已保留，请稍后重试。$/u, () => "This project is still planning. Your new request was not submitted. Your draft and references are intact. Try again later."],
    [/^请重新选择需要授权的素材。$/u, () => "Select the reference images again to confirm permissions."],
    [/^未确认素材授权，已保留当前素材。$/u, () => "Permissions were not confirmed. Your references are still selected."],
    [/^请填写修改意见。$/u, () => "Describe the changes you want to make."],
    [/^总张数少于已选风格数，请减少风格或增加张数。$/u, () => "Choose fewer styles or increase the total to cover every style."],
    [/^预计 (\d+) 张 · ([\w-]+ ×\d+(?: \/ [\w-]+ ×\d+)*)$/u,
      (_, count, distribution) => `${count} ${count === "1" ? "image" : "images"} · ${distribution}`],
    [/^预计\s*(\d+)\s*张 · 自动抽样约\s*(\d+)\s*个风格$/u,
      (_, count, styles) => `About ${count} ${count === "1" ? "image" : "images"} · ${styles} automatically sampled ${styles === "1" ? "style" : "styles"}`],
    [/^第\s*(\d+)\s*页 · 共\s*(\d+)\s*把$/u, (_, page, keys) => `Page ${page} · ${keys} ${keys === "1" ? "key" : "keys"} total`],
    [/^账户\s*(#\S+)$/u, (_, account) => `Account ${account}`],
    [/^用户\s*(\d+)$/u, (_, id) => `User ${id}`],
    [/^创建\s+([\d/:-]+\s+[\d:]+)$/u, (_, date) => `Created ${date}`],
    [/^最近使用[：:]\s*(.+)$/u, (_, date) => `Last used: ${translate(date)}`],
    [/^已认证请求\s+(.+)$/u, (_, count) => `Authenticated requests: ${/^\d[\d,]*$/u.test(count) ? count : "—"}`],
    [/^停用\s+(.+)$/u, (_, name) => `Revoke ${name}`],
    [/^(生成结果|生成记录|模板|2\.0 星标图片)\s+(\d+)$/u, (_, label, count) => `${catalog[label] || label} ${count}`],
    [/^(全部|已启用|已完成|可用)\s+(\d+)$/u, (_, name, count) => `${catalog[name]} ${count}`],
    [/^(\d+)\s*张 · (自动画幅|竖版|横版|方图)(?: · (PNG|JPEG|WEBP) · (低|中|高|自动))?$/u,
      (_, count, aspect, format, quality) => `${count} ${count === "1" ? "image" : "images"} · ${catalog[aspect]}${format ? ` · ${format} · ${catalog[quality]}` : ""}`],
    [/^已选择\s*(\d+)\s*张$/u, (_, count) => `${count} selected`],
    [/^已添加\s*(\d+)\s*张参考图$/u, (_, count) => `${count} ${count === "1" ? "reference" : "references"} added`],
    [/^剩余\s*(\d+)\s*张$/u, (_, count) => `${count} remaining`],
    [/^加载更多[（(](\d+)[）)]$/u, (_, count) => `Load more (${count})`],
    [/^加载更多[（(](\d+)\s*\/\s*(\d+)[）)]$/u, (_, count, total) => `Load more (${count}/${total})`],
    [/^模板[：:]\s*(.+)$/u, (_, name) => `Template: ${translate(name)}`],
    [/^当前项目[：:]\s*(.+)$/u, (_, name) => `Current project: ${name}`],
    [/^余额[：:]\s*(.+)$/u, (_, amount) => `Balance: ${amount}`],
    [/^提示词[：:]\s*(.+)$/u, (_, prompt) => `Prompt: ${prompt}`],
    [/^已选\s*(\d+)\s*\/\s*(\d+)\s*张$/u, (_, count, max) => `${count} of ${max} selected`],
    [/^(星标|历史)记录 ([\d–]+)\s*\/\s*(\d+) · 本窗口显示 (\d+) 张$/u,
      (_, name, range, total, count) => `${name === "星标" ? "Starred images" : "History"} ${range} / ${total} · ${count} shown`],
    [/^已选 · (.+)$/u, (_, names) => `Selected · ${translate(names)}`],
    [/^生成方式[：:]\s*(.+)$/u, (_, method) => `Generation method: ${translate(method)}`],
    [/^(自动|原样|增强|探索|竖版|方图|横版)[：:]\s*(.+)$/u, (_, kind, detail) => `${catalog[kind]}: ${translate(detail)}`],
    [/^(审核中|待人工确认|审核失败|需确认|视觉审核通过|未做视觉审核|审核状态未记录)，查看审核原因$/u,
      (_, status) => `${catalog[status]}: ${catalog["查看审核原因"]}`],
    [/^上传\s*(\d+)\s*\/\s*(\d+)$/u, (_, done, total) => `Upload ${done}/${total}`],
    [/^已用 (.+)$/u, (_, elapsed) => `Elapsed: ${elapsed}`],
    [/^强度[：:]\s*(.+)$/u, (_, intensity) => `Effort: ${translate(intensity)}`],
    [/^(查看项目图片|打开项目主页)[：:]\s*([\s\S]+)$/u, (_, label, title) => `${catalog[label]}: ${translate(title)}`],
    [/^(Prompt Transform|Aspect|Conflict Policy): (.+)$/u, (_, label, detail) => `${label}: ${translate(detail)}`],
    [/^(初始化失败|2\.0 历史加载失败|历史加载失败|项目加载失败|V3 项目加载失败|Lab 历史加载失败|更多项目加载失败|生成失败|V1 未完成|V2\.0 Agent 失败|登录失败|图片加载失败|删除失败|修改失败)[：:]\s*([\s\S]+)$/u,
      (_, label, detail) => `${catalog[label]}: ${translate(detail)}`],
    [/^确定删除「(.+)」吗？\s+这个项目(?:和项目里的 V3 图片会被删除|、项目记录和项目里的图片会从 V3 删除)，用来释放服务器空间。此操作不可恢复。$/u,
      (_, name) => `Delete “${name}”?\n\nThis permanently deletes the project and its V3 images.`],
    [/^归档(?:「(.+)」|这个项目)？归档后它不会出现在最近项目里。$/u,
      (_, name) => `Archive ${name ? `“${name}”` : "this project"}? It will be removed from recent projects.`],
    [/^节点 (.+) 将从账号 (.+) 转到账号 (.+)。截至 Bridge 当前已确认 (\d+) 张可计奖图片，历史累计保留给原账号，新账号从该计数之后开始。继续吗？$/u,
      (_, node, from, to, count) => `Transfer node ${node} from ${from} to ${to}? The original account keeps its rewards for the ${count} confirmed images. The new account earns rewards on later images.`],
  ];

  const originalText = new WeakMap();
  const previewCases = new WeakMap();
  const originalAttributes = new WeakMap();
  let locale = "zh-CN";
  try {
    if (localStorage.getItem(storageKey) === "en") locale = "en";
  } catch {
    // The page still supports switching when storage is unavailable.
  }

  function translate(value, depth = 0) {
    if (locale !== "en" || !value || depth > 10 || !/[\p{Script=Han}\p{Script=Hangul}\p{Script=Katakana}\p{Script=Hiragana}。；、]/u.test(value)) return value;
    const core = value.trim().replace(/\s+/gu, " ");
    if (hasOwn(caseTitles, core)) return value.replace(value.trim(), () => caseTitles[core]);
    const direct = hasOwn(catalog, core) ? catalog[core] : null;
    if (direct) return value.replace(value.trim(), () => direct);
    const trimmed = value.trim();
    if (trimmed.includes("\n")) return value.split("\n").map(line => translate(line, depth + 1)).join("\n");
    for (const [pattern, render] of patterns) {
      const match = trimmed.match(pattern);
      if (match) return value.replace(trimmed, () => render(...match));
    }
    const message = formatMessage(trimmed, depth);
    if (message) return value.replace(trimmed, () => message);
    for (const [separator, joiner] of [[" · ", " · "], ["、", ", "], ["；", ". "], [" / ", " / "]]) {
      if (trimmed.includes(separator)) return value.split(separator).map(part => translate(part, depth + 1)).join(joiner);
    }
    if (trimmed.startsWith("- ")) return value.replace(trimmed, () => "- " + translate(trimmed.slice(2), depth + 1));
    return value;
  }

  function sourceText(node) {
    if (node?.nodeType === Node.TEXT_NODE) {
      const saved = originalText.get(node);
      return saved && node.data === saved.shown ? saved.source : node.data;
    }
    return node ? Array.from(node.childNodes, sourceText).join("") : "";
  }

  // Free-form names and review notes have no finite list of translations.
  // Use an already-installed browser model only. Never send content to a
  // translation service or make the user download a language pack.
  const dynamicCopy = [
    "#lightboxV2ReviewReason", ".v2-card-review p", ".v3-review-reasons",
    ".v3-mobile-review-reason", ".v3-review-hold-card", "#labIntentSummaryText",
    ".lab-style-score", "#lightboxTitle", "#lightboxImage", "#project option",
    "#v3ProjectTitle", "#mobileV3GalleryTitle", "#mobileV3ProjectTitle",
    ".v3-history-body > strong", ".v3-history-project-preview",
    ".v3-mobile-project-copy", ".v3-mobile-project-preview", "#v3ProjectStyleChips",
  ].join(", ");
  const localResults = new WeakMap();
  let localTranslator;

  async function getLocalTranslator() {
    const pair = { sourceLanguage: "zh", targetLanguage: "en" };
    if (await globalThis.Translator.availability(pair) !== "available") return null;
    return globalThis.Translator.create(pair);
  }

  function displayCopy(node, element, name, text) {
    if (element.closest(verbatim)) return text;
    if (locale === "en" && !name && element.matches(".sv2-tab")) {
      if (text === "案例库") return "Cases";
      if (text === "结构化模板") return "Templates";
    }
    // Only a catalog preview owns a case ID. Already-English examples can
    // contain literal signs, packaging or brand names in another language.
    const caseId = previewCases.get(node);
    if (caseId) return locale === "en" && hasOwn(caseSummaries, caseId) ? caseSummaries[caseId] : text;
    const shown = translate(text);
    if (locale !== "en" || !/\p{Script=Han}/u.test(shown) || hasOwn(caseTitles, text.trim()) ||
        !globalThis.Translator?.availability ||
        !element.closest(dynamicCopy)) return shown;
    const fields = localResults.get(node) || new Map();
    const previous = fields.get(name);
    if (previous?.source === text) return previous.shown;
    const entry = { source: text, shown };
    fields.set(name, entry);
    localResults.set(node, fields);
    localTranslator ??= getLocalTranslator().catch(() => null);
    localTranslator.then(async translator => {
      if (!translator || !node.isConnected || locale !== "en" || fields.get(name) !== entry) return;
      const result = await translator.translate(shown);
      if (!result?.trim() || fields.get(name) !== entry) return;
      entry.shown = result;
      // Read the current source and locale again. Cards can be reused while
      // translation is pending, or the user may already be back in Chinese.
      if (node.isConnected && locale === "en") {
        if (name) updateElement(node);
        else updateText(node);
      }
    }).catch(() => { /* Keep the original note readable if the model fails. */ });
    return shown;
  }

  function updateText(node) {
    const parent = node.parentElement;
    if (!parent || (parent.closest(literalText) && !parent.closest("[data-alchemy-ui-copy]"))) return;
    const source = sourceText(node);
    const shown = displayCopy(node, parent, "", source);
    if (source === shown) originalText.delete(node);
    else originalText.set(node, { source, shown });
    if (node.data !== shown) node.data = shown;
  }

  function updateAttribute(element, name, fallback = "") {
    const current = element.getAttribute(name);
    const attributes = originalAttributes.get(element) || new Map();
    const saved = attributes.get(name);
    const source = saved && current === saved.shown ? saved.source : current;
    const text = source ?? fallback;
    const translated = element.closest(verbatim) ? text
      : locale === "en" && name === "label" && text === "关闭" && element.matches('option[value="off"]')
        ? "Off"
        : displayCopy(element, element, name, text);
    const shown = translated === text ? source : translated;
    if (shown === source) {
      attributes.delete(name);
    } else {
      attributes.set(name, { source, shown });
      originalAttributes.set(element, attributes);
    }
    if (shown === current) return;
    if (shown === null) element.removeAttribute(name);
    else element.setAttribute(name, shown);
  }

  function updateElement(element) {
    for (const name of textAttributes) {
      if (element.hasAttribute(name) || originalAttributes.get(element)?.has(name)) {
        updateAttribute(element, name);
      }
    }
    if (element.matches("option, optgroup") && !element.closest(picker)) {
      // An option without a value attribute uses its source text as the submitted value.
      updateAttribute(element, "label", element.matches("option") ? element.textContent : "");
    }
    if (element.matches(picker) && element.value !== locale) element.value = locale;
  }

  function updateTree(root) {
    if (root.nodeType === Node.TEXT_NODE) {
      updateText(root);
      return;
    }
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    updateElement(root);
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeType === Node.TEXT_NODE) updateText(node);
      else updateElement(node);
    }
  }

  function renderLocale() {
    observer.disconnect();
    document.documentElement.lang = locale;
    updateTree(document.documentElement);
    observer.observe(document.documentElement, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: [...textAttributes, "label", "data-alchemy-preserve", "translate"],
    });
  }

  document.addEventListener("change", (event) => {
    if (!event.target.matches?.(picker)) return;
    locale = event.target.value === "en" ? "en" : "zh-CN";
    try {
      localStorage.setItem(storageKey, locale);
    } catch {
      // Apply the choice for this page even when it cannot be saved.
    }
    renderLocale();
  });

  window.addEventListener("storage", (event) => {
    if (event.key !== storageKey && event.key !== null) return;
    locale = event.newValue === "en" ? "en" : "zh-CN";
    renderLocale();
  });

  function preserve(element, enabled = true) {
    element?.toggleAttribute("data-alchemy-preserve", enabled);
  }

  // Keep the prompt itself verbatim, independently of the surrounding UI labels.
  function showPlan(element, [prompt, ...details]) {
    preserve(element, false);
    const original = document.createElement("span");
    preserve(original);
    original.textContent = prompt || "";
    element.replaceChildren(original, "\n" + details.join("\n"));
  }

  // Replacing the lightbox content also drops the previous case association.
  function markCaseSummary(element, id) {
    if (element.firstChild) previewCases.set(element.firstChild, id);
  }

  window.AlchemyLocale = Object.freeze({ preserve, sourceText, translate, showPlan, markCaseSummary });
  const observer = new MutationObserver((changes) => {
    for (const change of changes) {
      if (change.type === "attributes") {
        if (change.attributeName === "data-alchemy-preserve" || change.attributeName === "translate") {
          updateTree(change.target);
        } else {
          updateElement(change.target);
        }
      } else if (change.type === "characterData") {
        if (change.target.parentElement?.matches("option")) updateElement(change.target.parentElement);
        else updateText(change.target);
      } else {
        if (change.target.matches?.("option")) updateElement(change.target);
        for (const node of change.addedNodes) updateTree(node);
      }
    }
  });
  if (locale === "en") renderLocale();
})();
