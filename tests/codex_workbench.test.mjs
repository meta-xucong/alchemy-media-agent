import assert from "node:assert/strict";
import test from "node:test";
import { caseThumbnail, initialDraft, selectionParameters, updateDraft } from "../src_skeleton/app/static/codex-workbench-state.mjs";

const styles = new Map([["M001", {}], ["M002", {}]]);
const limits = { maxSelectedStyles: 8, maxImagesPerStyle: 4, maxTotalImages: 3 };

test("V2 preserves the chosen case, count and ratio", () => {
  assert.throws(() => selectionParameters(initialDraft()));
  const draft = updateDraft(initialDraft(), { case_id: "case_selected", ratio: "4:5", count: 2 }, styles, limits);
  assert.deepEqual(selectionParameters(draft), { product: "v2", template_case_id: "case_selected", count: 2, aspect_ratio: "4:5" });
});

test("LAB preserves selected style IDs, ratio and count per style", () => {
  const draft = updateDraft(initialDraft(), { product: "lab", style_ids: ["M001", "M002"], ratio: "1:1" }, styles, limits);
  assert.deepEqual(selectionParameters(draft), { product: "lab", selected_style_ids: ["M001", "M002"], images_per_style: 1, aspect_ratio: "1:1" });
  assert.throws(() => updateDraft(draft, { per_style: 2 }, styles, limits));
  assert.throws(() => updateDraft(draft, { style_ids: ["missing"] }, styles, limits));
});

test("case cards use only the known thumbnail route", () => {
  const image = "images/ad-creative_case177/output.jpg";
  assert.equal(caseThumbnail("https://raw.githubusercontent.com/EvoLinkAI/awesome-gpt-image-2-API-and-Prompts/main/" + image),
    "/api/v2/case-thumbnails/grid/" + image);
  assert.equal(caseThumbnail("https://unrelated.example/" + image), "");
});

for (const product of ["v2", "lab"]) {
  test(product + " uses a catalog grant and click imports without submission", async (t) => {
    class Node {
      constructor() { this.listeners = {}; this.children = []; this.dataset = {}; this.value = ""; this.hidden = false; this.classList = { add() {} }; }
      addEventListener(name, callback) { this.listeners[name] = callback; }
      setAttribute() {}
      append(...children) { this.children.push(...children); }
      replaceChildren(...children) { this.children = children; }
      querySelectorAll(selector) {
        if (selector === "[data-id]") return this.children.filter((node) => node.dataset.id);
        const images = this.children.flatMap((node) => node.children);
        return images.filter((node) => selector === "img[data-thumbnail]" ? node.dataset.thumbnail : node.dataset.objectUrl);
      }
      click() { this.listeners.click?.({ preventDefault() {} }); }
    }
    const buttons = ["v2", "lab"].map((tag) => Object.assign(new Node(), { dataset: { product: tag } }));
    const elements = new Map(), tools = new Map(), requests = [];
    const element = (id) => {
      if (!elements.has(id)) elements.set(id, new Node());
      return elements.get(id);
    };
    const document = { getElementById: element, createElement: () => new Node(), querySelectorAll: () => buttons,
      modelContext: { registerTool: (tool) => tools.set(tool.name, tool.execute) } };
    let scrubbed = false;
    const original = Object.fromEntries(["document", "location", "history"].map((field) => [field, globalThis[field]]));
    Object.assign(globalThis, { document, location: { hash: "#ticket=one", pathname: "/codex-workbench", search: "" },
      history: { replaceState: (_, __, path) => { assert.equal(path, "/codex-workbench"); scrubbed = true; } } });
    t.mock.method(globalThis, "fetch", async (url, options) => {
      requests.push([options.method, url]);
      assert.equal(options.credentials, "omit");
      assert.ok(scrubbed);
      const json = (value) => Response.json(value);
      if (url === "/api/access/workbench/exchange") {
        assert.equal(options.headers.Authorization, undefined);
        assert.deepEqual(JSON.parse(options.body), { ticket: "one" });
        return json({ access: "short-catalog-access", surfaces: [product] });
      }
      assert.equal(options.headers.Authorization, "Bearer short-catalog-access");
      if (url.startsWith("/api/v2/templates/page?")) {
        return json({ items: [{ case_id: "case_selected", title: "Poster", preview_url: "/api/v2/case-thumbnails/grid/images/a/B.jpg" }] });
      }
      if (url === "/api/v2/case-thumbnails/grid/images/a/B.jpg") {
        return new Response(new Uint8Array([1]), { headers: { "Content-Type": "image/webp" } });
      }
      if (url.endsWith("/styles")) return json({ styles: [{ id: "M002", display_name: "Copper" }] });
      throw new Error("Unexpected browser request " + url);
    });
    try {
      await import("../src_skeleton/app/static/codex-workbench.mjs?test=" + product);
      await new Promise(setImmediate);
      assert.ok(!element("workspace").hidden);
      assert.ok(buttons.find((button) => button.dataset.product !== product).hidden);
      assert.equal(await tools.get("alchemy_read_selection")(), null);
      element("catalog").children[0].click();
      await tools.get("alchemy_update_draft")({ ratio: "4:5", [product === "lab" ? "per_style" : "count"]: 2 });
      const click = () => element("generation").listeners.submit({ preventDefault() {} });
      click();
      const imported = await tools.get("alchemy_read_selection")();
      click();
      assert.deepEqual(await tools.get("alchemy_read_selection")(), imported);
      element("new-selection").click();
      assert.notEqual((await tools.get("alchemy_read_selection")()).selection_id, imported.selection_id);
      if (product === "v2") assert.ok(requests.some(([, url]) => url.endsWith("/images/a/B.jpg")));
      assert.match(imported.selection_id, /^[a-f0-9-]{36}$/);
      assert.deepEqual(imported.parameters, product === "v2" ?
        { product, template_case_id: "case_selected", count: 2, aspect_ratio: "4:5" } :
        { product, selected_style_ids: ["M002"], images_per_style: 2, aspect_ratio: "4:5" });
      assert.deepEqual(requests.filter(([method]) => method === "POST"), [["POST", "/api/access/workbench/exchange"]]);
    } finally {
      for (const [field, value] of Object.entries(original)) {
        if (value === undefined) delete globalThis[field]; else globalThis[field] = value;
      }
    }
  });
}
