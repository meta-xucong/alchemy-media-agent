import { caseThumbnail, countLimits, formats, initialDraft, intensities, isCatalog, labFamilies, labFreshness, labIntent, labModes, labPath, labQualities, products, qualities, ratios, selectionParameters, supportsRatio, transformModes, updateDraft, v3ProjectsPath, v3ProjectSettings, variationModes } from "./codex-workbench-state.mjs?v=7";

const el = (id) => document.getElementById(id);
const workbenchPanel = globalThis.alchemyWorkbenchPanel;
const modeButtons = [...document.querySelectorAll("[data-product]")];
const settingFields = [...document.querySelectorAll("[data-setting]")];
const v2TransformHints = {
  auto: "系统按 V2 场景自动选择：手选模板走原样保框架；智能增强、修图和批量走增强保约束；不会自动进入探索。",
  stable: "弱介入：保留 AI 输出的最终提示词，不额外包增强规则，适合做基准对比或看自然稳定效果。",
  enhanced: "中介入：让 AI 优化创意提示词，并在生成前加保真守护，适合文字、Logo、尺寸或素材用途必须稳住的任务。",
  exploration: "强创意介入：让 AI 主动换一种创意路径，例如角度、姿态、光影、背景层次或色彩氛围；适合找灵感和更大胆的备选方向。",
};
const themeButtons = [...document.querySelectorAll("[data-workbench-theme-choice]")];
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
const themeKey = "alchemy-workbench-theme";
let themeChoice;
try {
  const savedTheme = localStorage.getItem(themeKey);
  if (savedTheme === "light" || savedTheme === "dark") themeChoice = savedTheme;
} catch {}

function renderTheme() {
  const theme = themeChoice ?? (systemTheme.matches ? "dark" : "light");
  document.documentElement.dataset.workbenchTheme = theme;
  for (const button of themeButtons) {
    button.setAttribute("aria-pressed", String(button.dataset.workbenchThemeChoice === theme));
  }
}

for (const button of themeButtons) {
  button.addEventListener("click", () => {
    themeChoice = button.dataset.workbenchThemeChoice;
    try { localStorage.setItem(themeKey, themeChoice); } catch {}
    renderTheme();
  });
}
systemTheme.addEventListener("change", renderTheme);
renderTheme();

const labSamples = new Map([["M001", "chrome"], ["M002", "copper"], ["M003", "lacquer"]]);
const labSamplePath = /^\/static\/lab-style-samples\/[A-Z][0-9]{3}-[0-9a-f]{12}\.webp$/;
const labPanelImages = new Map();
const caseNames = new Map();
const drafts = new Map(products.map((product) => [product, initialDraft(product)]));
let projects = new Map();
let projectCatalog;
let styles = new Map();
let limits = { maxSelectedStyles: 8, maxImagesPerStyle: 4, maxTotalImages: 12 };
let draft = initialDraft();
let catalog = [];
let catalogProduct;
let v2CatalogQuery = "";
let labCatalog = null;
let catalogSequence = 0;
let nextCursor = null;
let nextLocalPage = [];
let access = null;
let surfaces = [];
let selection = null;
let readableSelection = null;
let stagedSelectionId = null;
let staging = false;
let previewedStyleIds = null;
const pageSize = 12;

function workbenchSignal(parent) {
  const ms = 18000;
  if (AbortSignal.timeout && (!parent || AbortSignal.any)) {
    const deadline = AbortSignal.timeout(ms);
    return parent ? AbortSignal.any([parent, deadline]) : deadline;
  }
  // The browser workbench can run on WebViews older than timeout() and any().
  // Keep the same deadline through response body consumption.
  if (parent?.aborted) return parent;
  const controller = new AbortController();
  const cancel = () => {
    clearTimeout(timer);
    parent?.removeEventListener("abort", cancel);
    controller.abort();
  };
  const timer = setTimeout(cancel, ms);
  parent?.addEventListener("abort", cancel, { once: true });
  return controller.signal;
}

async function request(path, { body, authorize = true, signal, grid } = {}) {
  if (workbenchPanel) return workbenchPanel.request(path, body, { signal, grid });
  if (!body) path = globalThis.v2ThumbnailTransportUrl?.(path) ?? path;
  const headers = body ? { "Content-Type": "application/json" } : {};
  if (!body && globalThis.isV2CardGrid?.(path)) headers["X-Alchemy-Grid"] = "card-v1";
  if (authorize) {
    if (!access) throw new Error("请从 Codex 重新连接工作台。");
    headers.Authorization = "Bearer " + access;
  }
  const token = access;
  const response = await (globalThis.fetchV2CatalogRead || fetch)(path, {
    credentials: "omit",
    method: body ? "POST" : "GET",
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal: workbenchSignal(signal),
  }, () => access === token);
  if (!response.ok) {
    if (response.status === 401) {
      access = null;
      selection = null;
      readableSelection = null;
      el("workspace").hidden = true;
      el("connect").hidden = false;
      throw new Error("工作台连接已失效，请从 Codex 重新打开。");
    }
    const error = new Error(response.status === 403 ? "当前 API Key 没有此目录权限。" : "Alchemy 请求失败（" + response.status + "）。");
    error.status = response.status;
    throw error;
  }
  return response;
}

async function api(path, options) {
  return (await request(path, options)).json();
}

const structuredLibrary = globalThis.mountV2StructuredLibrary?.(el("library"), {
  mediaEpoch: () => Boolean(workbenchPanel || access),
  thumbnailConcurrency: workbenchPanel ? 1 : 2,
  searchPage: (body, signal) => api("/api/v2/prompt-cases/search", { body, signal }),
  load: () => api("/api/v2/structured-templates"),
  loadReferences: () => api("/api/v2/structured-templates/references"),
  async resolveMedia(path, { signal, preview, searchLead }) {
    if (workbenchPanel) {
      const grid = preview ? undefined : (searchLead ? "lead" : "tile");
      return { url: await readPanelImage(path, { signal, grid }), objectUrl: false };
    }
    const response = await request(path, { signal });
    const blob = await response.blob();
    if (!["image/webp", "image/jpeg", "image/png"].includes(blob.type)) throw new Error("Unexpected case gallery media type");
    return { url: URL.createObjectURL(blob), objectUrl: true, blob };
  },
  select: (item) => {
    caseNames.set(item.case_id, item.title);
    handleDraft({ case_id: item.case_id });
  },
  getSelected: () => draft.case_id,
  onLegacy: () => { if (catalogProduct !== "v2") reload(); },
  openSource: workbenchPanel?.openSource,
});

async function connect() {
  const ticket = new URLSearchParams(location.hash.slice(1)).get("ticket");
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  if (!ticket && !workbenchPanel) {
    el("connect").hidden = false;
    return;
  }
  try {
    const result = workbenchPanel
      ? await api("/api/access/capabilities")
      : await api("/api/access/workbench/exchange", { body: { ticket }, authorize: false });
    access = workbenchPanel ? true : result.access;
    surfaces = result.surfaces;
    if (!surfaces.length) throw new Error("当前 API Key 没有工作台权限。");
    draft = drafts.get(surfaces.includes("v2") ? "v2" : surfaces[0]);
    for (const button of modeButtons) button.hidden = !surfaces.includes(button.dataset.product);
    el("connect").hidden = true;
    el("workspace").hidden = false;
    renderDraft();
    reloadMode();
  } catch (error) {
    if (workbenchPanel) el("connect").querySelector("p").textContent = error.message;
    el("connect").hidden = false;
  }
}

function setDraft(patch) {
  const input = {};
  for (const key of Object.keys(initialDraft())) if (Object.prototype.hasOwnProperty.call(patch, key)) input[key] = patch[key];
  if (!access || !surfaces.includes(input.product || draft.product)) throw new Error("当前 API Key 没有此目录权限。");
  const changedProduct = input.product && input.product !== draft.product;
  const base = changedProduct ? drafts.get(input.product) : draft;
  const restored = (input.product || base.product) === "v3" && Object.prototype.hasOwnProperty.call(input, "project_id") && base.project_id !== input.project_id
    ? v3ProjectSettings(projects.get(input.project_id)) : {};
  draft = updateDraft(base, { ...restored, ...input }, styles, limits, projects);
  drafts.set(draft.product, draft);
  if (changedProduct || Object.keys(input).some((key) => base[key] !== draft[key])) {
    readableSelection = null;
    el("run-notice").textContent = "";
    el("copy-label").hidden = true;
    el("copy-text").value = "";
  }
  renderDraft();
  if (changedProduct) {
    el("query").value = "";
    el("advanced").open = false;
    reloadMode();
  } else if (draft.product === "lab" && draft.style_family !== base.style_family) {
    reload();
  }
  return snapshot();
}

function snapshot() {
  return { ...draft, style_ids: [...draft.style_ids], case_title: caseNames.get(draft.case_id) || null,
    project_title: projects.get(draft.project_id)?.title || null,
    style_names: draft.style_ids.map((id) => styles.get(id)?.display_name),
    quantity: draft.product === "lab" ? draft.target_count : draft.count };
}

function renderDraft() {
  const { product } = draft;
  const lab = product === "lab";
  const v3 = product === "v3";
  for (const button of modeButtons) button.setAttribute("aria-pressed", String(button.dataset.product === draft.product));
  el("library-title").textContent = lab ? "风格库" : "选模板";
  structuredLibrary?.setAvailable(product === "v2");
  structuredLibrary?.refreshSelection();
  el("search").querySelector("button").textContent = lab ? "智能匹配" : "匹配案例";
  el("workspace").dataset.workbenchProduct = product;
  el("library").hidden = !isCatalog(product);
  el("draft-title").textContent = "生成设置";
  el("auto-case").hidden = product !== "v2" || !draft.case_id;
  el("project-field").hidden = !v3;
  el("advanced").hidden = false;
  el("advanced-label").textContent = product === "v2" ? "模板微调" : "高级";
  for (const name of products) el(name + "-settings").hidden = product !== name;
  el("v2-template-settings").hidden = product !== "v2";
  el("v3-reference-settings").hidden = product !== "v3";
  el("lab-per-style").hidden = !lab;
  const selectedNames = lab ? snapshot().style_names : [caseNames.get(draft.case_id)].filter(Boolean);
  el("selected").textContent = selectedNames.length ? "已选 · " + selectedNames.join("、")
    : ({ v2: "无需手选案例，生成时自动选择视觉参考。", lab: "输入想法后可自动抽样，也可手选风格生成对比图。" })[product] || "";
  el("selected").hidden = !isCatalog(product);
  renderLabSelection(lab ? draft.style_ids : []);
  for (const option of el("ratio").options) option.hidden = !supportsRatio(product, option.value);
  el("ratio").options[0].textContent = product === "v1" ? "默认" : "自动";
  el("ratio-label").textContent = product === "v3" ? "画幅比例" : "画幅";
  el("ratio").value = draft.ratio;
  el("count").max = lab ? limits.maxTotalImages : countLimits[product];
  el("count").value = lab ? draft.target_count : draft.count;
  el("count-label").textContent = lab ? "总张数" : product === "v1" ? "数量" : "生成数量";
  el("images-per-style").max = limits.maxImagesPerStyle;
  el("project").value = draft.project_id || "";
  for (const field of settingFields) {
    const value = draft[field.dataset.setting];
    if (field.type === "checkbox") field.checked = value;
    else if (field.value !== String(value ?? "")) field.value = value ?? "";
  }
  el("v2-transform-hint").textContent = v2TransformHints[draft.prompt_transform_mode];
  el("v3-mode-hint").textContent = el("variation-mode").selectedOptions[0]?.dataset.hint || "";
  const sampledStyles = Math.min(limits.maxSelectedStyles, Math.ceil(draft.target_count / draft.per_style));
  el("total").textContent = lab
    ? `预计 ${draft.target_count} 张 · ${draft.style_ids.length
      ? `已选 ${draft.style_ids.length} 个风格 · 每种最多 ${draft.per_style} 张`
      : `自动抽样约 ${sampledStyles} 个风格`}`
    : "共 " + draft.count + " 张";
  const insufficient = lab && draft.style_ids.length > draft.target_count;
  if (insufficient) el("total").textContent = "总张数少于已选风格数，请减少风格或增加张数。";
  el("import").hidden = v3;
  el("import").disabled = v3 || staging || insufficient;
  el("v3-import-actions").hidden = !v3;
  el("v3-continue").disabled = !v3 || staging || !projects.has(draft.project_id);
  el("v3-create").disabled = !v3 || staging;
  if (!workbenchPanel) {
    el("import").textContent = "复制 Codex 草稿";
    el("v3-continue").textContent = "继续所选项目 · 复制草稿";
    el("v3-create").textContent = "新建项目 · 复制草稿";
  }
  for (const button of el("catalog").querySelectorAll("[data-id]")) {
    const selected = lab ? draft.style_ids.includes(button.dataset.id) : button.dataset.id === draft.case_id;
    if (button.classList.contains("v2-gallery-select")) {
      globalThis.syncV2GalleryChoice(button, caseNames.get(button.dataset.id), selected, true);
      button.closest(".card").classList.toggle("case-selected", selected);
    } else {
      button.setAttribute("aria-pressed", String(selected));
    }
  }
}

function loadProjects() {
  if (!projectCatalog) {
    el("project-retry").hidden = true;
    el("project-notice").textContent = "正在读取最近项目…";
    projectCatalog = api(v3ProjectsPath).then((payload) => {
      projects = new Map((payload.projects || []).map((project) => [project.id, project]));
      const options = [new Option("选择要继续的项目", ""),
        ...[...projects.values()].map(({ id, title }) => new Option(title, id))];
      el("project").replaceChildren(...options);
      el("project-notice").textContent = projects.size ? "" : "暂无可继续的项目。";
      renderDraft();
      return projects;
    }).catch((error) => {
      projectCatalog = null;
      el("project-notice").textContent = "暂时无法读取已有项目。";
      el("project-retry").hidden = false;
      throw error;
    });
  }
  return projectCatalog;
}

async function loadLabCatalog() {
  if (!labCatalog) labCatalog = api(labPath + "/styles").then((payload) => {
    styles = new Map((payload.styles || []).map((style) => [style.id, style]));
    limits = { ...limits, ...payload.limits };
    return [...styles.values()];
  }).catch((error) => { labCatalog = null; throw error; });
  return labCatalog;
}

function labCatalogItem(style) {
  const bundledSample = labSamples.get(style.id);
  const asset = `codex-lab-${bundledSample}-v1.jpg`;
  const published = labSamplePath.test(style.sample_preview_url) ? style.sample_preview_url : "";
  const bundled = bundledSample ? (workbenchPanel ? workbenchPanel.sample(asset) : "/static/" + asset) : "";
  return { id: style.id, title: style.display_name, description: style.short_description || "",
    sample: Boolean(published || bundled), panelThumbnail: Boolean(published && workbenchPanel),
    image: published || bundled };
}

async function loadCatalog({ append = false, semantic = false } = {}) {
  const sequence = ++catalogSequence;
  const product = draft.product;
  if (!isCatalog(product)) return [];
  const query = product === "v2" && append ? v2CatalogQuery : el("query").value.trim();
  if (!append && typeof structuredLibrary !== "undefined") structuredLibrary?.showRelated([]);
  if (!append) {
    catalogProduct = null;
    catalog = [];
    nextCursor = null;
    nextLocalPage = [];
    renderCatalog();
  }
  el("more").disabled = true;
  el("catalog-notice").textContent = "正在读取目录…";
  try {
    let items, cursor = null, remaining = [], catalogMessage = "";
    if (product === "lab") {
      const all = await loadLabCatalog();
      const family = draft.style_family;
      const selected = new Set(draft.style_ids);
      const term = query.toLowerCase();
      let filtered = append ? nextLocalPage : all.filter((item) => selected.has(item.id)
        || ((!family || item.family === family)
          && [item.id, item.display_name, item.short_description, item.category, item.family, ...(item.tags || [])]
            .join(" ").toLowerCase().includes(term)));
      if (!append && semantic && query) {
        try {
          const result = await api(labPath + "/styles/search", { body: { query_text: query, family_filter: family || null,
            limit: 620, diversity_level: "medium" } });
          filtered = (result.styles || []).map((item) => ({ ...styles.get(item.id), ...item }));
        } catch {
          catalogMessage = "智能匹配失败，已保留本地关键词过滤。";
        }
      }
      items = filtered.slice(0, pageSize);
      remaining = filtered.slice(pageSize);
    } else if (query) {
      const body = { query_text: query, limit: 24, related_limit: 6 };
      if (append && nextCursor) body.cursor = nextCursor;
      let result;
      try {
        result = await api("/api/v2/prompt-cases/search", { body });
      } catch (error) {
        if (!body.cursor || (error.status !== 409 && !String(error.message).includes("case_search_index_changed"))) throw error;
        delete body.cursor;
        result = await api("/api/v2/prompt-cases/search", { body });
        if (sequence !== catalogSequence) return [];
        catalog = [];
      }
      if (!body.cursor && sequence === catalogSequence && typeof structuredLibrary !== "undefined") {
        structuredLibrary?.showRelated(result.related_cases, !result.cases?.length);
      }
      items = result.cases || [];
      cursor = result.next_cursor ?? null;
    } else {
      const params = new URLSearchParams({ limit: String(pageSize) });
      if (append && nextCursor != null) params.set("cursor", nextCursor);
      const result = await api("/api/v2/templates/page?" + params);
      items = result.items || [];
      cursor = result.next_cursor ?? null;
    }
    if (sequence !== catalogSequence) return [];
    catalog = [...catalog, ...items.map((item) => {
      if (product === "lab") return labCatalogItem(item);
      caseNames.set(item.case_id, item.title);
      return { id: item.case_id, title: item.title, matchReason: query && item.why_selected,
        image: caseThumbnail(item.preview_url), preview: caseThumbnail(item.preview_url, "preview") };
    })];
    catalogProduct = product;
    if (product === "v2") v2CatalogQuery = query;
    nextCursor = cursor;
    nextLocalPage = remaining;
    el("catalog-notice").textContent = catalogMessage || (catalog.length ? "" : "未找到匹配结果。");
    renderCatalog();
    return catalog.slice(0, 24);
  } catch (error) {
    if (sequence !== catalogSequence) return [];
    el("catalog-notice").textContent = "目录读取失败。 " + error.message;
    throw error;
  } finally {
    if (sequence === catalogSequence) el("more").disabled = false;
  }
}

function make(tag, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

async function readPanelImage(path, options) {
  const { mime_type, image_base64 } = await api(path, options);
  return `data:${mime_type};base64,${image_base64}`;
}

function labPanelImage(path) {
  if (!labPanelImages.has(path)) {
    if (labPanelImages.size >= pageSize * 4) labPanelImages.delete(labPanelImages.keys().next().value);
    const pending = readPanelImage(path);
    labPanelImages.set(path, pending);
    pending.catch(() => {
      if (labPanelImages.get(path) === pending) labPanelImages.delete(path);
    });
  }
  return labPanelImages.get(path);
}

async function loadCatalogThumbnail(image) {
  try {
    if (workbenchPanel) {
      const path = image.dataset.thumbnail;
      const source = await (image.dataset.labSample ? labPanelImage(path) : readPanelImage(path));
      if (image.isConnected) image.src = source;
      return;
    }
    const response = await request(image.dataset.thumbnail);
    const blob = await response.blob();
    if (!blob.type.startsWith("image/")) throw new Error("Unexpected thumbnail type");
    if (image.isConnected) {
      image.dataset.objectUrl = URL.createObjectURL(blob);
      image.src = image.dataset.objectUrl;
    }
  } catch {
    if (image.isConnected) image.replaceWith(makePlaceholder());
  }
}

const thumbnailObserver = typeof IntersectionObserver === "function" ? new IntersectionObserver((entries, observer) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue;
    observer.unobserve(target);
    void loadCatalogThumbnail(target);
  }
}, { rootMargin: "200px" }) : null;

function makePlaceholder() {
  const placeholder = make("span", "暂无样张");
  placeholder.className = "placeholder";
  return placeholder;
}

function addImageOrPlaceholder(parent, item) {
  const placeholder = makePlaceholder();
  if (!item.image) { parent.append(placeholder); return; }
  const img = make("img");
  img.alt = item.title;
  img.loading = "lazy";
  img.decoding = "async";
  if (item.sample) img.classList.add("lab-sample");
  img.addEventListener("error", () => img.replaceWith(placeholder), { once: true });
  parent.append(img);
  if (item.sample && !item.panelThumbnail) {
    img.src = item.image;
  } else {
    img.dataset.thumbnail = item.image;
    if (item.panelThumbnail) img.dataset.labSample = "true";
  }
  return img;
}

function renderLabSelection(ids) {
  const key = ids.join(",");
  if (key === previewedStyleIds) return;
  previewedStyleIds = key;
  const strip = el("lab-selection-previews");
  strip.hidden = !ids.length;
  strip.replaceChildren(...ids.map((id) => {
    const item = labCatalogItem(styles.get(id));
    const tile = make(item.image ? "button" : "span");
    tile.className = "lab-selection-preview";
    const image = addImageOrPlaceholder(tile, item);
    if (image) {
      tile.type = "button";
      tile.title = item.title;
      tile.setAttribute("aria-label", "查看" + item.title + "样张");
      if (image.dataset.thumbnail) void loadCatalogThumbnail(image);
      tile.addEventListener("click", () => {
        if (!image.src) return;
        const dialog = el("lab-preview-dialog");
        el("lab-preview-title").textContent = item.title;
        el("lab-preview-image").src = image.src;
        el("lab-preview-image").alt = item.title;
        dialog.showModal();
      });
    }
    return tile;
  }));
}

async function openWorkbenchCasePreview(item, thumbnail) {
  const visual = make("figure");
  visual.className = "sv2-preview-photo";
  const image = make("img");
  const status = make("figcaption", "正在加载大图…");
  status.setAttribute("role", "status");
  image.alt = item.title;
  image.hidden = !thumbnail;
  if (thumbnail) image.src = thumbnail;
  visual.append(image, status);
  const dialog = globalThis.openV2LibraryPreview({ title: item.title, visual });
  let objectUrl;
  dialog.addEventListener("close", () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }, { once: true });
  try {
    if (workbenchPanel) {
      const source = await readPanelImage(item.preview);
      if (!dialog.open) return;
      image.src = source;
    } else {
      const response = await request(item.preview);
      const blob = await response.blob();
      if (!dialog.open) return;
      if (!blob.type.startsWith("image/")) throw new Error("Unexpected preview type");
      objectUrl = URL.createObjectURL(blob);
      image.src = objectUrl;
    }
    await image.decode();
    image.hidden = false;
    status.textContent = "";
  } catch {
    if (thumbnail) image.src = thumbnail;
    status.textContent = "大图暂时无法加载。";
  }
}

function renderCaseCard(item) {
  const preview = make(item.preview ? "button" : "div");
  if (item.preview) {
    preview.type = "button";
    globalThis.markV2CasePreview(preview, item.title);
    const thumbnail = addImageOrPlaceholder(preview, item);
    preview.addEventListener("click", () => void openWorkbenchCasePreview(item, thumbnail?.getAttribute("src")));
  } else {
    preview.append(makePlaceholder());
  }
  const choose = make("button");
  choose.type = "button";
  choose.dataset.id = item.id;
  globalThis.syncV2GalleryChoice(choose, item.title, draft.case_id === item.id, true);
  choose.addEventListener("click", () => handleDraft({ case_id: draft.case_id === item.id ? null : item.id }));
  const card = globalThis.makeV2GalleryCard(preview, item.title, choose);
  structuredLibrary?.addSimilar(card, item.id);
  card.classList.add("card");
  if (item.matchReason) {
    const reason = make("small", item.matchReason);
    reason.className = "v2-case-match";
    card.append(reason);
  }
  return card;
}

function renderCatalog() {
  thumbnailObserver?.disconnect();
  structuredLibrary?.clearThumbnails(el("catalog"));
  for (const image of el("catalog").querySelectorAll("img[data-object-url]")) {
    URL.revokeObjectURL(image.dataset.objectUrl);
  }
  el("catalog").classList.toggle("v2-gallery-grid", draft.product === "v2");
  el("catalog").replaceChildren(...catalog.map((item) => {
    if (draft.product === "v2") return renderCaseCard(item);
    const card = make("button");
    card.type = "button";
    card.className = "card";
    card.dataset.id = item.id;
    if (workbenchPanel) card.title = [item.title, item.description].filter(Boolean).join("\n");
    addImageOrPlaceholder(card, item);
    const description = [!workbenchPanel && item.sample ? "固定风格示意" : "", item.description].filter(Boolean).join(" · ");
    card.append(make("strong", item.title), make("small", description));
    card.addEventListener("click", () => {
      try {
        setDraft({ style_ids: draft.style_ids.includes(item.id) ? draft.style_ids.filter((id) => id !== item.id) : [...draft.style_ids, item.id] });
      } catch (error) { el("run-notice").textContent = error.message; }
    });
    return card;
  }));
  for (const [index, image] of el("catalog").querySelectorAll("img[data-thumbnail]").entries()) {
    if (draft.product === "v2" && structuredLibrary) {
      image.loading = "eager";
      structuredLibrary.observeThumbnail(image.parentElement, image, image.dataset.thumbnail, {
        searchLead: Boolean(v2CatalogQuery) && index === 0,
        onResult: loaded => { if (!loaded) image.replaceWith(makePlaceholder()); },
      });
    } else if (thumbnailObserver) thumbnailObserver.observe(image);
    else void loadCatalogThumbnail(image);
  }
  el("more").hidden = nextCursor == null && !nextLocalPage.length;
  renderDraft();
}

async function importSelection(v3Action) {
  if (!access || staging) return;
  const v3 = draft.product === "v3";
  if (v3) {
    if (v3Action !== "continue" && v3Action !== "create") return;
    if (v3Action === "continue" && !projects.has(draft.project_id)) throw new Error("请先选择要继续的项目。");
  }
  const countField = Number(el("count").value);
  setDraft({ [draft.product === "lab" ? "target_count" : "count"]: countField });
  const importedDraft = draft;
  const params = selectionParameters(v3Action === "create" ? { ...draft, project_id: null } : draft);
  if (!selection || JSON.stringify(selection.parameters) !== JSON.stringify(params)) {
    selection = { selection_id: crypto.randomUUID(), settings_version: 2, parameters: params };
  }
  const imported = selection;
  const title = v3
    ? (params.project_id ? `继续项目「${projects.get(params.project_id).title}」` : "新建项目")
    : caseNames.get(draft.case_id);
  const count = snapshot().quantity;
  const label = [draft.product.toUpperCase(), title, el("ratio").selectedOptions[0]?.textContent, count + " 张"]
    .filter(Boolean).join(" · ").replace(/[{}\r\n]/g, " ");
  const summary = "Alchemy 选型（未提交）";
  const ui = value => globalThis.AlchemyLocale?.translate(value) ?? value;
  const text = ui(summary) + " " + ui(label) + "\n" + JSON.stringify(imported);
  staging = true;
  renderDraft();
  try {
    if (workbenchPanel) {
      if (imported.selection_id === stagedSelectionId) {
        readableSelection = imported;
        el("run-notice").textContent = "这份选型已带到当前会话草稿。";
        return;
      }
      readableSelection = null;
      await workbenchPanel.stageDraft(text);
      stagedSelectionId = imported.selection_id;
      if (draft === importedDraft) {
        readableSelection = imported;
        el("run-notice").textContent = "已带到当前会话草稿，等待你编辑或发送。";
      }
      return;
    }
    let copied = false;
    try {
      await navigator.clipboard.writeText(text);
      copied = true;
    } catch {}
    if (draft === importedDraft) {
      readableSelection = imported;
      el("copy-text").value = text;
      el("copy-label").hidden = copied;
      el("run-notice").textContent = copied
        ? "草稿已复制。粘贴到 Codex 会话后可继续编辑。"
        : "请复制下方草稿到 Codex 会话。";
    }
  } catch (error) {
    if (draft === importedDraft) el("run-notice").textContent = error.message;
  } finally {
    staging = false;
    renderDraft();
  }
}

const textSchema = { type: "string" };
const idSchema = { type: "string", pattern: "^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$" };
const schema = (properties = {}, required = []) => ({ type: "object", properties, required, additionalProperties: false });
const context = document.modelContext;
if (typeof context?.registerTool === "function") {
  const register = (name, description, inputSchema, execute, readOnlyHint) => {
    context.registerTool({ name, description, inputSchema, execute, annotations: { readOnlyHint } });
  };
  register("alchemy_read_draft", "Read the current product draft and its parameters. Does not submit.", schema(), async () => snapshot(), true);
  register("alchemy_find_cards", "Search the active V2 library or LAB style catalog. Structured results include a selectable template ID and the case source.", schema({ query: textSchema }, ["query"]), async ({ query }) => {
    if (draft.product === "v2" && structuredLibrary?.isActive()) {
      return { product: "v2", library: structuredLibrary.scope(), cards: await structuredLibrary.search(query),
        related_cards: structuredLibrary.relatedCards() };
    }
    el("query").value = query;
    const result = { product: draft.product, cards: await loadCatalog({ semantic: true }) };
    if (draft.product === "v2") result.related_cards = structuredLibrary?.relatedCards() || [];
    return result;
  }, false);
  register("alchemy_update_draft", "Set user-requested settings in this page only. Read the draft and find catalog IDs first. Never submits an image task.", schema({
    product: { type: "string", enum: products }, ratio: { type: "string", enum: ratios },
    count: { type: "integer", minimum: 1, maximum: 10 }, case_id: { anyOf: [idSchema, { type: "null" }] },
    style_ids: { type: "array", items: idSchema }, per_style: { type: "integer", minimum: 1, maximum: 4 },
    project_id: { anyOf: [idSchema, { type: "null" }] }, variation_mode: { type: "string", enum: variationModes },
    quality: { type: "string", enum: qualities }, output_format: { type: "string", enum: formats },
    quality_enhancement: { type: "string", enum: labQualities },
    work_intensity: { type: "string", enum: intensities }, prompt_transform_mode: { type: "string", enum: transformModes },
    subject: textSchema, style: textSchema, use_case: textSchema,
    brand_or_project_name: textSchema, visual_tone: textSchema,
    preserve_person_identity: { type: "boolean" }, preserve_product_appearance: { type: "boolean" },
    preserve_scene_consistency: { type: "boolean" },
    target_count: { type: "integer", minimum: 1, maximum: 12 },
    generation_interval_seconds: { type: "integer", minimum: 0, maximum: 60 },
    mode: { type: "string", enum: labModes }, style_family: { type: "string", enum: labFamilies },
    freshness: { type: "string", enum: labFreshness }, intent_director: { type: "string", enum: labIntent },
    seed: { anyOf: [{ type: "integer", minimum: 0 }, { type: "null" }] },
  }), async (patch) => {
    if (!access || !surfaces.includes(patch.product || draft.product)) throw new Error("当前 API Key 没有此目录权限。");
    if (patch.style_ids?.length) await loadLabCatalog();
    if (patch.project_id) await loadProjects();
    if (patch.case_id && !caseNames.has(patch.case_id)) {
      const item = await api("/api/v2/prompt-cases/" + encodeURIComponent(patch.case_id));
      if (!item.is_active || item.case_id !== patch.case_id) throw new Error("案例已下架。");
      caseNames.set(item.case_id, item.title);
    }
    return setDraft(patch);
  }, false);
  register("alchemy_read_selection", "Read the frozen selection after the user clicks Bring to Codex. Pass it unchanged to the Alchemy MCP. Never generate until the user clearly asks in chat.", schema(),
    async () => access ? readableSelection : null, true);
}

function handleDraft(patch) {
  try { setDraft(patch); } catch (error) { el("run-notice").textContent = error.message; renderDraft(); }
}
const reload = (options) => { void loadCatalog(options).catch(() => {}); };
function reloadMode() {
  if (isCatalog(draft.product) && !(draft.product === "v2" && structuredLibrary?.isActive())) reload();
  else {
    catalogSequence++;
    if (draft.product === "v3") void loadProjects().catch(() => {});
  }
}
for (const button of modeButtons) button.addEventListener("click", () => handleDraft({ product: button.dataset.product }));
// MCP Apps can disallow native form submissions, including the submit event.
const searchButton = el("search").querySelector("button");
searchButton.type = "button";
searchButton.addEventListener("click", () => reload({ semantic: true }));
el("query").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); searchButton.click(); }
});
el("search").addEventListener("submit", event => event.preventDefault());
el("more").addEventListener("click", () => reload({ append: true }));
el("ratio").addEventListener("change", () => handleDraft({ ratio: el("ratio").value }));
el("count").addEventListener("change", () => handleDraft({ [draft.product === "lab" ? "target_count" : "count"]: Number(el("count").value) }));
el("auto-case").addEventListener("click", () => handleDraft({ case_id: null }));
el("project").addEventListener("change", () => handleDraft({ project_id: el("project").value || null }));
el("project-retry").addEventListener("click", () => void loadProjects().catch(() => {}));
for (const field of settingFields) field.addEventListener(field.type === "text" ? "input" : "change", () => {
  const key = field.dataset.setting;
  const value = field.type === "checkbox" ? field.checked : field.type === "number"
    ? (key === "seed" && !field.value ? null : Number(field.value)) : field.value;
  handleDraft({ [key]: value });
});
const stageSelection = (action) => {
  void importSelection(action).catch((error) => { el("run-notice").textContent = error.message; });
};
el("import").addEventListener("click", () => stageSelection());
el("generation").addEventListener("submit", (event) => {
  event.preventDefault();
  stageSelection(event.submitter?.value);
});
void connect();
