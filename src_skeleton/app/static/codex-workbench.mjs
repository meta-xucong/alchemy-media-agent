import { caseThumbnail, countLimits, formats, initialDraft, isCatalog, labPath, labQualities, products, qualities, ratios, selectionParameters, supportsRatio, updateDraft, v3ProjectsPath, variationModes } from "./codex-workbench-state.mjs?v=2";

const el = (id) => document.getElementById(id);
const workbenchPanel = globalThis.alchemyWorkbenchPanel;
const modeButtons = [...document.querySelectorAll("[data-product]")];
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
let limits = { maxSelectedStyles: 8, maxImagesPerStyle: 4, maxTotalImages: 24 };
let draft = initialDraft();
let catalog = [];
let labCatalog = null;
let catalogSequence = 0;
let nextCursor = null;
let nextLocalPage = [];
let access = null;
let surfaces = [];
let selection = null;
let stagedSelectionId = null;
let staging = false;
let previewedStyleIds = null;
const pageSize = 12;

async function request(path, { body, authorize = true } = {}) {
  if (workbenchPanel) return workbenchPanel.request(path, body);
  const headers = body ? { "Content-Type": "application/json" } : {};
  if (authorize) {
    if (!access) throw new Error("请从 Codex 重新连接工作台。");
    headers.Authorization = "Bearer " + access;
  }
  const response = await fetch(path, {
    credentials: "omit",
    method: body ? "POST" : "GET",
    headers,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(18000),
  });
  if (!response.ok) {
    if (response.status === 401) {
      access = null;
      selection = null;
      el("workspace").hidden = true;
      el("connect").hidden = false;
      throw new Error("工作台连接已失效，请从 Codex 重新打开。");
    }
    throw new Error(response.status === 403 ? "当前 API Key 没有此目录权限。" : "Alchemy 请求失败（" + response.status + "）。");
  }
  return response;
}

async function api(path, options) {
  return (await request(path, options)).json();
}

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
  for (const key of Object.keys(initialDraft())) if (Object.hasOwn(patch, key)) input[key] = patch[key];
  if (!access || !surfaces.includes(input.product || draft.product)) throw new Error("当前 API Key 没有此目录权限。");
  const changedProduct = input.product && input.product !== draft.product;
  const base = changedProduct ? drafts.get(input.product) : draft;
  draft = updateDraft(base, input, styles, limits, projects);
  drafts.set(draft.product, draft);
  renderDraft();
  if (changedProduct) {
    el("query").value = "";
    el("advanced").open = false;
    el("run-notice").textContent = "";
    reloadMode();
  }
  return snapshot();
}

function snapshot() {
  return { ...draft, style_ids: [...draft.style_ids], case_title: caseNames.get(draft.case_id) || null,
    project_title: projects.get(draft.project_id) || null,
    style_names: draft.style_ids.map((id) => styles.get(id)?.display_name),
    quantity: draft.product === "lab" ? draft.style_ids.length * draft.per_style : draft.count };
}

function renderDraft() {
  const { product } = draft;
  const lab = draft.product === "lab";
  for (const button of modeButtons) button.setAttribute("aria-pressed", String(button.dataset.product === draft.product));
  el("library-title").textContent = lab ? "风格目录" : "案例库";
  el("workspace").dataset.workbenchProduct = product;
  el("library").hidden = !isCatalog(product);
  el("draft-title").textContent = isCatalog(product) ? "本次选型" : "本次设置";
  el("auto-case").hidden = product !== "v2" || !draft.case_id;
  el("project-field").hidden = product !== "v3";
  el("advanced").hidden = product === "v2";
  for (const name of ["v1", "v3", "lab"]) el(name + "-settings").hidden = product !== name;
  const selectedNames = lab ? snapshot().style_names : [caseNames.get(draft.case_id)].filter(Boolean);
  el("selected").textContent = selectedNames.length ? "已选 · " + selectedNames.join("、")
    : ({ v2: "自动选案例，可从目录手选。", lab: "请从风格目录点选。" })[product] || "";
  el("selected").hidden = !isCatalog(product);
  renderLabSelection(lab ? draft.style_ids : []);
  for (const option of el("ratio").options) option.hidden = !supportsRatio(product, option.value);
  el("ratio").value = draft.ratio;
  el("count").max = lab ? limits.maxImagesPerStyle : countLimits[product];
  el("count").value = lab ? draft.per_style : draft.count;
  el("count-label").textContent = lab ? "每种张数" : "张数";
  el("project").value = draft.project_id || "";
  el("quality").value = draft.quality;
  el("output-format").value = draft.output_format;
  el("variation-mode").value = draft.variation_mode;
  el("quality-enhancement").value = draft.quality_enhancement;
  el("total").textContent = lab && draft.style_ids.length
    ? `${draft.style_ids.length} 种风格 × ${draft.per_style} 张，共 ${snapshot().quantity} 张`
    : "共 " + snapshot().quantity + " 张";
  el("import").disabled = staging || (lab && !draft.style_ids.length);
  for (const button of el("catalog").querySelectorAll("[data-id]")) {
    button.setAttribute("aria-pressed", String(lab ? draft.style_ids.includes(button.dataset.id) : button.dataset.id === draft.case_id));
  }
}

function loadProjects() {
  if (!projectCatalog) {
    el("project-retry").hidden = true;
    el("project-notice").textContent = "正在读取最近项目…";
    projectCatalog = api(v3ProjectsPath).then((payload) => {
      projects = new Map((payload.projects || []).map(({ id, title }) => [id, title]));
      const options = [new Option("新建项目", ""),
        ...[...projects].map(([id, title]) => new Option(title, id))];
      el("project").replaceChildren(...options);
      el("project-notice").textContent = "";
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

async function loadCatalog({ append = false } = {}) {
  const sequence = ++catalogSequence;
  const product = draft.product;
  if (!isCatalog(product)) return [];
  const query = el("query").value.trim();
  if (!append) { catalog = []; nextCursor = null; nextLocalPage = []; renderCatalog(); }
  el("more").disabled = true;
  el("catalog-notice").textContent = "正在读取目录…";
  try {
    let items, cursor = null, remaining = [];
    if (product === "lab") {
      const all = await loadLabCatalog();
      const term = query.toLowerCase();
      const filtered = append ? nextLocalPage : all.filter((item) =>
        [item.id, item.display_name, item.short_description, item.family, ...(item.tags || [])].join(" ").toLowerCase().includes(term));
      items = filtered.slice(0, pageSize);
      remaining = filtered.slice(pageSize);
    } else if (query) {
      const result = await api("/api/v2/prompt-cases/search", { body: { query_text: query, limit: 24 } });
      items = result.cases || [];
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
      return { id: item.case_id, title: item.title, description: item.category, image: caseThumbnail(item.preview_url) };
    })];
    nextCursor = cursor;
    nextLocalPage = remaining;
    el("catalog-notice").textContent = catalog.length ? "" : "未找到匹配结果。";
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

async function readPanelImage(path) {
  const { mime_type, image_base64 } = await api(path);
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

function renderCatalog() {
  thumbnailObserver?.disconnect();
  for (const image of el("catalog").querySelectorAll("img[data-object-url]")) {
    URL.revokeObjectURL(image.dataset.objectUrl);
  }
  el("catalog").replaceChildren(...catalog.map((item) => {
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
        if (draft.product === "v2") setDraft({ case_id: draft.case_id === item.id ? null : item.id });
        else setDraft({ style_ids: draft.style_ids.includes(item.id) ? draft.style_ids.filter((id) => id !== item.id) : [...draft.style_ids, item.id] });
      } catch (error) { el("run-notice").textContent = error.message; }
    });
    return card;
  }));
  for (const image of el("catalog").querySelectorAll("img[data-thumbnail]")) {
    if (thumbnailObserver) thumbnailObserver.observe(image);
    else void loadCatalogThumbnail(image);
  }
  el("more").hidden = nextCursor == null && !nextLocalPage.length;
  renderDraft();
}

async function importSelection(newSelection = false) {
  if (!access || staging) return;
  const countField = Number(el("count").value);
  setDraft({ [draft.product === "lab" ? "per_style" : "count"]: countField });
  const params = selectionParameters(draft);
  if (newSelection || !selection || JSON.stringify(selection.parameters) !== JSON.stringify(params)) {
    selection = { selection_id: crypto.randomUUID(), parameters: params };
  }
  const title = draft.product === "v3" ? projects.get(draft.project_id) || "新建项目" : caseNames.get(draft.case_id);
  const count = snapshot().quantity;
  const label = [draft.product.toUpperCase(), title, draft.ratio || "自动画幅", count + " 张"]
    .filter(Boolean).join(" · ").replace(/[{}\r\n]/g, " ");
  const text = "Alchemy 选型（未提交） " + label + "\n" + JSON.stringify(selection);
  if (workbenchPanel) {
    if (selection.selection_id === stagedSelectionId) {
      el("run-notice").textContent = "这份选型已带到当前会话草稿。";
      return;
    }
    staging = true;
    renderDraft();
    try {
      await workbenchPanel.stageDraft(text);
      stagedSelectionId = selection.selection_id;
      el("new-selection").hidden = false;
      el("run-notice").textContent = "已带到当前会话草稿，等待你编辑或发送。";
    } finally {
      staging = false;
      renderDraft();
    }
    return;
  }
  el("new-selection").hidden = false;
  el("copy-text").value = text;
  el("copy-label").hidden = false;
  if (typeof context?.registerTool === "function") {
    el("run-notice").textContent = "选型已就绪。请回到 Codex 会话描述需求，再明确说生成。";
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    el("run-notice").textContent = "选型已复制。粘贴到 Codex 会话后即可描述需求。";
  } catch {
    el("run-notice").textContent = "请复制下方选型到 Codex 会话。";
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
  register("alchemy_find_cards", "Search the visible V2 case or LAB style catalog. Returns IDs, names and thumbnails; updates the visible search.", schema({ query: textSchema }, ["query"]), async ({ query }) => {
    el("query").value = query;
    return { product: draft.product, cards: await loadCatalog() };
  }, false);
  register("alchemy_update_draft", "Set user-requested settings in this page only. Read the draft and find catalog IDs first. Never submits an image task.", schema({
    product: { type: "string", enum: products }, ratio: { type: "string", enum: ratios },
    count: { type: "integer", minimum: 1, maximum: 10 }, case_id: { anyOf: [idSchema, { type: "null" }] },
    style_ids: { type: "array", items: idSchema }, per_style: { type: "integer", minimum: 1, maximum: 4 },
    project_id: { anyOf: [idSchema, { type: "null" }] }, variation_mode: { type: "string", enum: variationModes },
    quality: { type: "string", enum: qualities }, output_format: { type: "string", enum: formats },
    quality_enhancement: { type: "string", enum: labQualities },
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
    async () => access ? selection : null, true);
}

function handleDraft(patch) {
  try { setDraft(patch); } catch (error) { el("run-notice").textContent = error.message; renderDraft(); }
}
const reload = (options) => { void loadCatalog(options).catch(() => {}); };
function reloadMode() {
  if (isCatalog(draft.product)) reload();
  else {
    catalogSequence++;
    if (draft.product === "v3") void loadProjects().catch(() => {});
  }
}
for (const button of modeButtons) button.addEventListener("click", () => handleDraft({ product: button.dataset.product }));
el("search").addEventListener("submit", (event) => { event.preventDefault(); reload(); });
el("more").addEventListener("click", () => reload({ append: true }));
el("ratio").addEventListener("change", () => handleDraft({ ratio: el("ratio").value }));
el("count").addEventListener("change", () => handleDraft({ [draft.product === "lab" ? "per_style" : "count"]: Number(el("count").value) }));
el("auto-case").addEventListener("click", () => handleDraft({ case_id: null }));
el("project").addEventListener("change", () => handleDraft({ project_id: el("project").value || null }));
el("project-retry").addEventListener("click", () => void loadProjects().catch(() => {}));
el("quality").addEventListener("change", () => handleDraft({ quality: el("quality").value }));
el("output-format").addEventListener("change", () => handleDraft({ output_format: el("output-format").value }));
el("variation-mode").addEventListener("change", () => handleDraft({ variation_mode: el("variation-mode").value }));
el("quality-enhancement").addEventListener("change", () => handleDraft({ quality_enhancement: el("quality-enhancement").value }));
el("generation").addEventListener("submit", (event) => {
  event.preventDefault();
  void importSelection().catch((error) => { el("run-notice").textContent = error.message; });
});
el("new-selection").addEventListener("click", () => {
  void importSelection(true).catch((error) => { el("run-notice").textContent = error.message; });
});
void connect();
