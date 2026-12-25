import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { runInNewContext } from "node:vm";
import "../src_skeleton/app/static/lab-quantity.js";
import { caseThumbnail, initialDraft, ratios, selectionParameters, updateDraft, v3ProjectSettings } from "../src_skeleton/app/static/codex-workbench-state.mjs";

const styles = new Map([["M001", {}], ["M002", {}]]);
const limits = { maxSelectedStyles: 8, maxImagesPerStyle: 4, maxTotalImages: 12 };
const hostCode = await readFile(new URL("../services/alchemy_codex_local_adapter/workbench_panel_host.js", import.meta.url), "utf8");

function panelHost(capabilities, messageError, catalog) {
  const requests = [];
  let receive;
  const parent = { postMessage(request) {
    requests.push(JSON.parse(JSON.stringify(request)));
    if (request.id == null) return;
    const result = request.method === "ui/initialize" ? { hostCapabilities: capabilities }
      : request.method === "tools/call" ? catalog(request.params.arguments) : {};
    const reply = request.method === "ui/message" && messageError
      ? { error: { code: -32603, message: messageError } } : { result };
    queueMicrotask(() => receive({ source: parent, data: { jsonrpc: "2.0", id: request.id, ...reply } }));
  } };
  const panel = runInNewContext(hostCode + "\nconnectWorkbenchPanel({})", {
    window: { parent, addEventListener(_event, listener) { receive = listener; } },
    setTimeout, clearTimeout, Response, AbortSignal,
  });
  return { panel, requests };
}

test("an abandoned tile never holds a new panel search or continues collecting", async () => {
  const sent = [];
  const { panel } = panelHost({ message: { text: {} }, experimental: { "openai/message": {} } }, null, args => {
    sent.push(JSON.parse(JSON.stringify(args)));
    const reply = args.grid === "tile" ? { pending: true } : { ok: true };
    return { content: [{ type: "text", text: JSON.stringify(reply) }] };
  });
  const tile = "/api/v2/case-thumbnails/grid/images/poster/file.jpg";
  const controller = new AbortController();
  const pending = panel.request(tile, undefined, { grid: "tile", signal: controller.signal });
  await new Promise(resolve => setImmediate(resolve));
  controller.abort();
  await assert.rejects(pending, { name: "AbortError" });
  const path = "/api/v2/prompt-cases/search";
  const body = { query_text: "", similar_case_id: "test" };
  await panel.request(path, body);
  await panel.request(tile, undefined, { grid: "lead" });
  await new Promise(resolve => setTimeout(resolve, 80));
  assert.deepEqual(sent, [{ path: tile, grid: "tile" }, { path, body }, { path: tile, grid: "lead" }]);
});

test("the desktop bridge stages editable text in the active draft", async () => {
  const { panel, requests } = panelHost({ message: { text: {} }, experimental: { "openai/message": {} } });
  await panel.stageDraft("selected case, 4:5, 2");
  assert.deepEqual(requests.map(({ method }) => method), ["ui/initialize", "ui/notifications/initialized", "ui/message"]);
  assert.deepEqual(requests[2].params, {
    role: "user",
    content: [{ type: "text", text: "selected case, 4:5, 2" }],
    _meta: { "openai/message": { target: "active", send: false } },
  });
});

test("a host without draft capability never receives a message request", async () => {
  const { panel, requests } = panelHost({ message: { text: {} } });
  await assert.rejects(panel.stageDraft("unsent text"));
  assert.equal(requests.some(({ method }) => method === "ui/message"), false);
});

test("an unavailable composer prompts the user to exit fullscreen without sending", async () => {
  const { panel, requests } = panelHost(
    { message: { text: {} }, experimental: { "openai/message": {} } },
    "The composer is unavailable",
  );
  await assert.rejects(panel.stageDraft("unsent text"), /退出全屏视图.*并排.*带到 Codex/);
  const attempts = requests.filter(({ method }) => method === "ui/message");
  assert.equal(attempts.length, 1);
  assert.equal(attempts[0].params._meta["openai/message"].send, false);
});

test("V2 preserves the chosen case, count and ratio", () => {
  assert.deepEqual(selectionParameters(initialDraft()), { product: "v2", count: 1, prompt_transform_mode: "auto" });
  const draft = updateDraft(initialDraft(), { case_id: "case_selected", ratio: "2:3", count: 2,
    prompt_transform_mode: "enhanced", subject: " tea " }, styles, limits);
  assert.deepEqual(selectionParameters(draft), { product: "v2", template_case_id: "case_selected", count: 2,
    aspect_ratio: "2:3", prompt_transform_mode: "enhanced", subject: "tea" });
  assert.throws(() => updateDraft(draft, { ratio: "5:0" }, styles, limits));
  assert.throws(() => updateDraft(draft, { count: 5 }, styles, limits));
});

test("native panel and web retain supported presets and saved V3 canvas settings", async () => {
  const html = await readFile(new URL("../src_skeleton/app/static/codex-workbench.html", import.meta.url), "utf8");
  const options = [...html.match(/<select id="ratio">(.+?)<\/select>/s)[1].matchAll(/<option value="([^"]*)"/g)].map(m => m[1]);
  assert.deepEqual(options, ratios);
  for (const ratio of ["1:1", "2:3", "3:2", "4:5", "5:4", "3:4", "4:3", "9:16", "16:9"]) {
    for (const product of ["v1", "v2", "v3", "lab"]) {
      const draft = updateDraft(initialDraft(product), { ratio }, styles, limits);
      assert.equal(selectionParameters(draft).aspect_ratio, ratio);
    }
    const size = ratio.split(":").map(part => Number(part) * 128).join("x");
    assert.equal(v3ProjectSettings({ generation_preferences: { requested_image_size: size } }).ratio, ratio);
  }
  assert.equal(v3ProjectSettings({ generation_preferences: { requested_image_size: "1152x2048" } }).ratio, "9:16");
  assert.equal(v3ProjectSettings({ generation_preferences: { requested_image_size: "2048x1152" } }).ratio, "16:9");
  assert.equal(v3ProjectSettings({ generation_preferences: { requested_image_size: "1024x1535" } }).ratio, "");
});

test("LAB defaults to automatic sampling and normalizes incompatible quantities", () => {
  const defaults = initialDraft("lab");
  const common = { product: "lab", images_per_style: 1, aspect_ratio: "1:1",
    mode: "minimal", freshness: "high", generation_interval_seconds: 8, intent_director: "auto", quality_enhancement: "auto" };
  assert.deepEqual(selectionParameters(defaults), { ...common, selected_style_ids: [], target_count: 4 });
  const draft = updateDraft(defaults, { style_ids: ["M001", "M002"], target_count: 3, per_style: 2 }, styles, limits);
  assert.deepEqual(selectionParameters(draft), { ...common, selected_style_ids: ["M001", "M002"], target_count: 3, images_per_style: 2 });
  assert.equal(selectionParameters(updateDraft(draft, { per_style: 1 }, styles, limits)).target_count, 2);
  const firstStyle = updateDraft(defaults, { style_ids: ["M001"] }, styles, limits);
  assert.deepEqual([firstStyle.target_count, firstStyle.per_style], [4, 4]);
  const twoStyles = updateDraft(firstStyle, { style_ids: ["M001", "M002"] }, styles, limits);
  assert.throws(() => selectionParameters(updateDraft(twoStyles, { target_count: 1 }, styles, limits)), /总张数/);
  assert.deepEqual([twoStyles.target_count, twoStyles.per_style], [4, 2]);
  const limited = updateDraft(firstStyle, { target_count: 12 }, styles, limits);
  assert.deepEqual([limited.target_count, limited.per_style], [4, 4]);
  const automatic = updateDraft(defaults, { target_count: 12 }, styles, limits);
  assert.deepEqual([automatic.target_count, automatic.per_style], [12, 2]);
  assert.throws(() => updateDraft(draft, { style_ids: ["missing"] }, styles, limits));
});

test("LAB preview evenly covers every selected style when the budget permits", () => {
  let covered = 0;
  for (let n = 1; n <= 8; n++) {
    for (let t = n; t <= Math.min(12, 4 * n); t++) {
      const { total, allocation, canCover } = globalThis.fitAlchemyLabQuantities(t, 1, n, limits, "styles");
      assert.equal(total, t);
      assert.equal(canCover, true);
      assert.deepEqual(allocation, Array.from({ length: n }, (_, i) => Math.floor(t / n) + Number(i < t % n)));
      covered++;
    }
  }
  assert.equal(covered, 56);
});

test("case cards use only the known thumbnail route", () => {
  const image = "images/ad-creative_case177/output.jpg";
  assert.equal(caseThumbnail("https://raw.githubusercontent.com/EvoLinkAI/awesome-gpt-image-2-API-and-Prompts/main/" + image),
    "/api/v2/case-thumbnails/grid/" + image);
  assert.equal(caseThumbnail("https://unrelated.example/" + image), "");
  assert.equal(caseThumbnail("/api/v2/case-thumbnails/grid/" + image, "preview"),
    "/api/v2/case-thumbnails/preview/" + image);
});

for (const [surface, script] of [
  ["desktop", "static/app.js"],
  ["mobile", "mobile_static/mobile.js"],
]) {
  test(surface + " LAB submits the quantities displayed after a conflict", async () => {
    const source = await readFile(new URL("../src_skeleton/app/" + script, import.meta.url), "utf8");
    const start = source.indexOf("function updateLabCountLabel(");
    const end = source.indexOf("function scheduleLabPolling(", start);
    assert.ok(start >= 0 && end > start);
    const elements = {
      labIdeaInput: { value: "A product study" }, labTargetCountInput: {}, labImagesPerStyleInput: {},
      labTargetCountValue: {}, labImagesPerStyleValue: {}, labImageCountLabel: {}, labGenerateBtn: {},
    };
    const labState = {
      targetCount: 4, imagesPerStyle: 1, selectedStyleIds: ["M001"], limits: { ...limits },
      loaded: true, referenceAssets: [], mode: "minimal", seed: "",
    };
    const posted = [];
    const { updateLabCountLabel, runLabExploration } = runInNewContext(
      source.slice(start, end) + "\n({ updateLabCountLabel, runLabExploration })",
      {
        labState, els: elements, state: {},
        fitAlchemyLabQuantities: globalThis.fitAlchemyLabQuantities,
        getVeyraToken: () => "fixture", ensureSharedProviderSettings: async () => true,
        setLabBusy() {}, stopLabPolling() {}, updateLabNotice() {}, updateLabSessionState() {},
        labProviderPreference() {}, labReferencePayload: () => [], friendlyError: (error) => error.message,
        request: async (path, options) => {
          posted.push({ path, ...options });
          throw new Error("Synthetic request completed");
        },
      },
    );
    updateLabCountLabel("styles");
    assert.equal(elements.labGenerateBtn.disabled, false);
    assert.deepEqual([elements.labTargetCountInput.value, elements.labImagesPerStyleInput.value], ["4", "4"]);
    assert.match(elements.labImageCountLabel.textContent, /预计 4 张/);
    labState.selectedStyleIds = ["M001", "M002", "M003"];
    updateLabCountLabel("styles");
    assert.match(elements.labImageCountLabel.textContent, /M001 ×2.*M002 ×1.*M003 ×1/);
    labState.targetCount = 2;
    updateLabCountLabel("total");
    assert.equal(elements.labGenerateBtn.disabled, true);
    assert.equal(labState.targetCount, 2);
    await runLabExploration();
    assert.equal(posted.length, 0);
    labState.targetCount = 4;
    labState.selectedStyleIds = ["M001"];
    updateLabCountLabel("styles");
    await runLabExploration();
    assert.equal(posted.length, 1);
    assert.equal(posted[0].method, "POST");
    assert.equal(posted[0].path, "/api/lab/rare-style-explorer/sessions");
    assert.deepEqual([posted[0].body.target_count, posted[0].body.images_per_style], [4, 4]);
    assert.deepEqual([...posted[0].body.selected_style_ids], ["M001"]);
    labState.imagesPerStyle = 1;
    updateLabCountLabel("perStyle");
    assert.deepEqual([elements.labTargetCountInput.value, elements.labImagesPerStyleInput.value], ["1", "1"]);
    assert.equal(elements.labGenerateBtn.disabled, false);
  });
}

const workbenchHtml = await readFile(new URL("../src_skeleton/app/static/codex-workbench.html", import.meta.url), "utf8");
const galleryCode = await readFile(new URL("../src_skeleton/app/static/v2-structured-library.js", import.meta.url), "utf8");
test("only V3 has project actions, while the other products share one import button", () => {
  assert.match(workbenchHtml, /id="import"[^>]*>带到 Codex<\/button>/);
  assert.match(workbenchHtml, /id="v3-continue"/);
  assert.match(workbenchHtml, /id="v3-create"/);
  assert.doesNotMatch(workbenchHtml, /id="new-selection"|作为新任务带到 Codex/);
});

for (const [product, desktop] of [
  ["v1", false], ["v2", false], ["v3", false], ["lab", false],
  ["v1", true], ["v2", true], ["v3", true], ["lab", true],
]) {
  test(product + " imports the selected parameters " + (desktop ? "as a desktop draft" : "from the browser"), async (t) => {
    class Node {
      constructor() {
        this.listeners = {}; this.children = []; this.options = []; this.dataset = {}; this.value = "";
        this.hidden = false; this.isConnected = true; this.className = "";
        this.classList = {
          add: (name) => { this.className = (this.className + " " + name).trim(); },
          toggle() {},
          contains: (name) => this.className.split(" ").includes(name),
        };
      }
      get firstElementChild() { return this.children[0]; }
      get selectedOptions() { return this.options.filter((option) => option.value === this.value); }
      addEventListener(name, callback) { this.listeners[name] = callback; }
      setAttribute() {}
      append(...children) {
        for (const child of children) child.parentElement = this;
        this.children.push(...children);
      }
      replaceChildren(...children) { this.children = []; this.append(...children); }
      closest(selector) {
        return this.classList.contains(selector.slice(1)) ? this : this.parentElement?.closest(selector);
      }
      querySelector() { return this.children[0] ?? this; }
      querySelectorAll(selector) {
        const key = { "[data-id]": "id", "img[data-thumbnail]": "thumbnail", "img[data-object-url]": "objectUrl" }[selector];
        return this.children.flatMap((node) => [ ...(node.dataset[key] ? [node] : []), ...node.querySelectorAll(selector) ]);
      }
      click() { this.listeners.click?.({ preventDefault() {} }); }
    }
    const buttons = ["v1", "v2", "v3", "lab"].map((tag) => Object.assign(new Node(), { dataset: { product: tag } }));
    const themeButtons = ["light", "dark"].map((tag) => Object.assign(new Node(), { dataset: { workbenchThemeChoice: tag } }));
    const elements = new Map(), tools = new Map(), requests = [];
    let sampleReads = 0;
    const element = (id) => {
      if (!elements.has(id)) elements.set(id, Object.assign(new Node(), { hidden: id === "copy-label" }));
      return elements.get(id);
    };
    element("import").textContent = /id="import"[^>]*>([^<]+)</.exec(workbenchHtml)[1];
    element("ratio").options = ["", "2:3", "1:1", "3:2"].map((value) => Object.assign(new Node(), { value, textContent: value }));
    const document = { documentElement: new Node(), getElementById: element, createElement: () => new Node(),
      querySelectorAll: (selector) => selector === "[data-product]" ? buttons : selector === "[data-setting]" ? [] : themeButtons,
      modelContext: { registerTool: (tool) => tools.set(tool.name, tool.execute) } };
    const gallery = { document };
    runInNewContext(galleryCode, gallery);
    const { makeV2GalleryCard, syncV2GalleryChoice, markV2CasePreview } = gallery;
    let scrubbed = false;
    const original = Object.fromEntries(["document", "location", "history", "alchemyWorkbenchPanel", "makeV2GalleryCard", "syncV2GalleryChoice", "markV2CasePreview", "matchMedia", "Option"].map((field) => [field, globalThis[field]]));
    Object.assign(globalThis, { document, makeV2GalleryCard, syncV2GalleryChoice, markV2CasePreview, matchMedia: () => ({ matches: true, addEventListener() {} }),
      Option: class { constructor(title, value) { this.title = title; this.value = value; } },
      location: { hash: desktop ? "" : "#ticket=one", pathname: "/codex-workbench", search: "" },
      history: { replaceState: (_, __, path) => { assert.equal(path, "/codex-workbench"); scrubbed = true; } } });
    const labSample = "/static/lab-style-samples/M004-0123456789ab.webp";
    const anotherProduct = product === "v1" ? "lab" : "v1";
    const available = [product, anotherProduct];
    const catalog = async (url) => {
      const json = (value) => Response.json(value);
      if (url === "/api/access/capabilities") return json({ surfaces: available });
      if (url.endsWith("/workbench-projects")) return json({ projects: [{ id: "project_chosen", title: "Autumn collection",
        generation_preferences: { requested_image_count: 3, requested_image_size: "1024x1536", variation_mode: "delivery_suite" } }] });
      if (url.startsWith("/api/v2/templates/page?")) {
        return json({ items: [{ case_id: "case_selected", title: "Poster", preview_url: "/api/v2/case-thumbnails/grid/images/a/B.jpg" }] });
      }
      if (url === "/api/v2/case-thumbnails/grid/images/a/B.jpg") {
        if (desktop) return json({ mime_type: "image/webp", image_base64: "AQ==" });
        return new Response(new Uint8Array([1]), { headers: { "Content-Type": "image/webp" } });
      }
      if (url === labSample && desktop) {
        sampleReads += 1;
        return json({ mime_type: "image/webp", image_base64: "Ag==" });
      }
      if (url.endsWith("/styles")) return json({ styles: [
        { id: "M002", display_name: "Copper" },
        { id: "M004", display_name: "Nacre", sample_preview_url: labSample },
        { id: "M005", display_name: "Enamel" },
      ] });
      throw new Error("Unexpected browser request " + url);
    };
    const staged = [];
    const stagedText = [];
    const failedStageIds = [];
    const copied = [];
    let rejectStage = desktop && product === "v2";
    const originalNavigator = Object.getOwnPropertyDescriptor(globalThis, "navigator");
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: {
      clipboard: { async writeText(text) {
        if (product === "v1") throw new Error("Clipboard unavailable");
        copied.push(JSON.parse(text.slice(text.indexOf("{"))));
      } },
    } });
    if (desktop) {
      globalThis.alchemyWorkbenchPanel = {
        request: catalog, sample: () => "data:image/jpeg;base64,AA==",
        stageDraft: async (text) => {
          const payload = JSON.parse(text.slice(text.indexOf("{")));
          if (rejectStage) {
            rejectStage = false;
            failedStageIds.push(payload.selection_id);
            throw new Error("Composer unavailable");
          }
          stagedText.push(text);
          staged.push(payload);
        },
      };
    }
    t.mock.method(globalThis, "fetch", async (url, options) => {
      assert.equal(desktop, false);
      requests.push([options.method, url]);
      assert.equal(options.credentials, "omit");
      assert.ok(scrubbed);
      if (url === "/api/access/workbench/exchange") {
        assert.equal(options.headers.Authorization, undefined);
        assert.deepEqual(JSON.parse(options.body), { ticket: "one" });
        return Response.json({ access: "short-catalog-access", surfaces: available });
      }
      assert.equal(options.headers.Authorization, "Bearer short-catalog-access");
      return catalog(url);
    });
    try {
      await import("../src_skeleton/app/static/codex-workbench.mjs?test=" + product + desktop);
      await new Promise(setImmediate);
      assert.equal(document.documentElement.dataset.workbenchTheme, "dark");
      themeButtons[0].click();
      assert.equal(document.documentElement.dataset.workbenchTheme, "light");
      assert.ok(!element("workspace").hidden);
      assert.ok(buttons.find((button) => !available.includes(button.dataset.product)).hidden);
      if (desktop && product === "v2") {
        assert.equal(element("catalog").children[0].children[0].children[0].src, "data:image/webp;base64,AQ==");
      }
      if (product === "lab") {
        const [bundled, published, missing] = element("catalog").children.map((card) => card.children[0]);
        assert.equal(bundled.src, desktop ? "data:image/jpeg;base64,AA==" : "/static/codex-lab-copper-v1.jpg");
        assert.equal(published.src, desktop ? "data:image/webp;base64,Ag==" : labSample);
        assert.equal(published.loading, "lazy");
        assert.equal(missing.src, undefined);
        assert.ok(!requests.some(([, url]) => url === labSample));
      }
      assert.equal(await tools.get("alchemy_read_selection")(), null);
      const isCatalog = ["v2", "lab"].includes(product);
      assert.equal(element("library").hidden, !isCatalog);
      const click = (action) => element("generation").listeners.submit({
        preventDefault() {}, submitter: action ? { value: action } : undefined,
      });
      if (product === "v2") element("catalog").children[0].children[1].children[1].click();
      if (product === "lab") element("catalog").children[0].click();
      if (product === "lab") {
        assert.equal(element("import").disabled, false);
        assert.match(element("total").textContent, /预计 4 张/);
        assert.equal((await tools.get("alchemy_read_draft")()).per_style, 4);
        element("catalog").children[1].click();
        assert.equal((await tools.get("alchemy_read_draft")()).per_style, 2);
        element("catalog").children[1].click();
      }
      if (product === "v3") {
        assert.equal(element("import").hidden, true);
        assert.equal(element("v3-import-actions").hidden, false);
        assert.equal(element("v3-continue").disabled, true);
        assert.equal(element("v3-create").disabled, false);
        click("continue");
        await new Promise(setImmediate);
        assert.equal(staged.length, 0);
        assert.equal(copied.length, 0);
        const restored = await tools.get("alchemy_update_draft")({ project_id: "project_chosen" });
        assert.deepEqual([restored.count, restored.ratio, restored.variation_mode], [3, "2:3", "delivery_suite"]);
        assert.equal(element("v3-continue").disabled, false);
      } else {
        assert.equal(element("import").hidden, false);
        assert.equal(element("v3-import-actions").hidden, true);
        assert.equal(element("import").textContent, desktop ? "带到 Codex" : "复制 Codex 草稿");
      }
      const patch = {
        v1: { ratio: "2:3", output_format: "webp", quality: "medium", work_intensity: "swift" },
        v2: { ratio: "2:3", prompt_transform_mode: "exploration" },
        v3: { ratio: "3:2", project_id: "project_chosen", variation_mode: "creative_exploration", preserve_scene_consistency: true },
        lab: { ratio: "3:2", target_count: 2, per_style: 2, generation_interval_seconds: 0, seed: 0 },
      }[product];
      await tools.get("alchemy_update_draft")(patch);
      element("count").value = "2";
      click(product === "v3" ? "continue" : undefined);
      await new Promise(setImmediate);
      if (desktop && product === "v2") {
        assert.equal(await tools.get("alchemy_read_selection")(), null);
        assert.match(element("run-notice").textContent, /Composer unavailable/);
        click();
        await new Promise(setImmediate);
      }
      const imported = await tools.get("alchemy_read_selection")();
      click(product === "v3" ? "continue" : undefined);
      await new Promise(setImmediate);
      assert.deepEqual(await tools.get("alchemy_read_selection")(), imported);
      if (desktop) {
        assert.deepEqual(staged, [imported]);
        assert.equal(element("copy-label").hidden, true);
        if (product === "v2") assert.deepEqual(failedStageIds, [imported.selection_id]);
      } else {
        assert.equal(element("copy-label").hidden, product !== "v1");
        if (product === "v1") assert.match(element("copy-text").value, new RegExp(imported.selection_id));
        else assert.ok(copied.every((payload) => payload.selection_id === imported.selection_id) && copied.length > 0);
        if (product === "v2") assert.ok(requests.some(([, url]) => url.endsWith("/images/a/B.jpg")));
      }
      assert.match(imported.selection_id, /^[a-f0-9-]{36}$/);
      assert.equal(imported.settings_version, 2);
      const expected = {
        v1: { product, count: 2, quality: "medium", output_format: "webp", work_intensity: "swift", aspect_ratio: "2:3" },
        v2: { product, template_case_id: "case_selected", count: 2, aspect_ratio: "2:3", prompt_transform_mode: "exploration" },
        v3: { product, project_id: "project_chosen", variation_mode: "creative_exploration", count: 2, aspect_ratio: "3:2", preserve_scene_consistency: true },
        lab: { product, selected_style_ids: ["M002"], images_per_style: 2, aspect_ratio: "3:2", target_count: 2, mode: "minimal",
          freshness: "high", generation_interval_seconds: 0, intent_director: "auto", quality_enhancement: "auto", seed: 0 },
      };
      assert.deepEqual(imported.parameters, expected[product]);
      if (product === "v3") {
        assert.match(desktop ? stagedText[0] : element("copy-text").value, /继续项目「Autumn collection」/);
        click("create");
        await new Promise(setImmediate);
        const createdDraft = await tools.get("alchemy_read_selection")();
        const { project_id: _, ...newProjectParameters } = imported.parameters;
        assert.deepEqual(createdDraft.parameters, newProjectParameters);
        assert.notEqual(createdDraft.selection_id, imported.selection_id);
        assert.match(desktop ? stagedText[1] : element("copy-text").value, /新建项目/);
        assert.equal(element("project").value, "project_chosen");
        click("create");
        await new Promise(setImmediate);
        if (desktop) assert.deepEqual(staged, [imported, createdDraft]);
      }
      if (product === "lab") {
        element("catalog").children[1].click();
        await new Promise(setImmediate);
        const selectedPreview = element("lab-selection-previews").children[1].children[0];
        assert.equal(selectedPreview.src, desktop ? "data:image/webp;base64,Ag==" : labSample);
        assert.equal(sampleReads, desktop ? 1 : 0);
        assert.equal(await tools.get("alchemy_read_selection")(), null);
      }
      await tools.get("alchemy_update_draft")({ product: anotherProduct });
      assert.equal(await tools.get("alchemy_read_selection")(), null);
      assert.deepEqual(requests.filter(([method]) => method === "POST"), desktop ? [] : [["POST", "/api/access/workbench/exchange"]]);
    } finally {
      if (originalNavigator) Object.defineProperty(globalThis, "navigator", originalNavigator);
      else delete globalThis.navigator;
      for (const [field, value] of Object.entries(original)) {
        if (value === undefined) delete globalThis[field]; else globalThis[field] = value;
      }
    }
  });
}
