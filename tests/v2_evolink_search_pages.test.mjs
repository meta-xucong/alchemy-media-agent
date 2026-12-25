import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function section(source, first, next) {
  const start = source.indexOf(first);
  const end = source.indexOf(next, start + first.length);
  assert.ok(start >= 0 && end > start);
  return source.slice(start, end);
}

for (const file of ["static/app.js", "mobile_static/mobile.js"]) {
  test(file + " only the latest catalog request can resume thumbnails, including on failure", async () => {
    const source = readFileSync(new URL("../src_skeleton/app/" + file, import.meta.url), "utf8");
    const paused = [], requests = [];
    const ctx = vm.createContext({
      AbortController,
      v2State: { templatePageSequence: 0, caseSearchQuery: "coffee" },
      v2StructuredLibrary: { setLegacyLoading: (value, search) => paused.push([value, Boolean(search)]) },
      v2Request: (path, { signal }) => new Promise((resolve, reject) => requests.push({ resolve, reject, signal })),
      updateV2Notice() {}, friendlyError: String,
    });
    vm.runInContext(section(source, "async function loadV2TemplatePage(", "async function loadV2TemplatePageData("), ctx);
    const first = ctx.loadV2TemplatePage({ reset: true });
    const last = ctx.loadV2TemplatePage({ reset: true });
    assert.equal(requests[0].signal.aborted, true);
    assert.equal(requests[1].signal.aborted, false);
    requests[0].resolve({ cases: [] });
    assert.equal(await first, false);
    assert.deepEqual(paused, [[true,true], [true,true]]);
    requests[1].reject(new Error("offline"));
    assert.equal(await last, false);
    assert.deepEqual(paused, [[true,true], [true,true], [false,false]]);
  });

  test(file + " reads the next search page with the same query, and restarts a stale cursor", async () => {
    const source = readFileSync(new URL("../src_skeleton/app/" + file, import.meta.url), "utf8");
    const v2State = {
      templatePageSequence: 0, activeCaseFacet: "poster", caseSearchQuery: "抹茶海报",
      templateLoadingMore: false, templateHasMore: false, templates: [],
    };
    const requests = [];
    let attempt = 0;
    const ctx = vm.createContext({
      AbortController,
      v2State, v2TemplatePageSize: 12, renderV2Templates() {}, renderV2CaseFacets() {},
      scheduleV2TemplatePrefetch() {}, updateV2Notice() {},
      v2Request: async (path, { body }) => {
        requests.push({ path, ...body });
        attempt++;
        if (attempt === 3) throw Object.assign(new Error("catalogue changed"), { status: 409 });
        if (attempt === 4) return { cases: [{ case_id: "refreshed" }], total: 1, has_more: false };
        return {
          cases: [{ case_id: "case-" + attempt }], total: 3, has_more: true,
          next_cursor: "cursor-" + attempt, facets: [{ value: "poster", count: 3 }],
        };
      },
    });
    vm.runInContext(section(source, "function applyV2TemplatePage(", "function v2TemplatePageEndpoint(")
      + section(source, "async function loadV2TemplatePage(", "async function loadV2TemplatePageData("), ctx);
    assert.equal(await ctx.loadV2TemplatePage({ reset: true }), true);
    assert.equal(await ctx.loadV2TemplatePage(), true);
    assert.deepEqual(Array.from(v2State.templates, ({ case_id }) => case_id), ["case-1", "case-2"]);
    assert.equal(v2State.templateTotal, 3);
    assert.equal(await ctx.loadV2TemplatePage(), true);
    assert.deepEqual(Array.from(v2State.templates, ({ case_id }) => case_id), ["refreshed"]);
    assert.deepEqual(requests.map((entry) => [entry.path, entry.query_text, entry.facet, entry.limit, entry.cursor]),
      [null, "cursor-1", "cursor-2", null].map((cursor) => ["/prompt-cases/search", "抹茶海报", "poster", 24, cursor]));
  });
}

test("Codex uses the same search endpoint, page size and active submitted query", async () => {
  const source = readFileSync(new URL("../src_skeleton/app/static/codex-workbench.mjs", import.meta.url), "utf8");
  const query = { value: "谷物粉 多区块" };
  const requests = [];
  const ctx = vm.createContext({
    catalogSequence: 0, catalog: [], catalogProduct: null, v2CatalogQuery: "",
    draft: { product: "v2" }, isCatalog: () => true, el: (id) => id === "query" ? query : {},
    nextCursor: null, nextLocalPage: [], renderCatalog() {}, caseNames: new Map(), caseThumbnail: (url) => url,
    api: async (path, { body }) => {
      requests.push({ path, ...body });
      return { cases: [{ case_id: "case-" + requests.length, title: "grain" }],
        next_cursor: requests.length === 1 ? "next" : null };
    },
  });
  vm.runInContext(section(source, "async function loadCatalog(", "function make("), ctx);
  await ctx.loadCatalog();
  query.value = "输入框中未提交";
  await ctx.loadCatalog({ append: true });
  assert.deepEqual(Array.from(ctx.catalog, ({ id }) => id), ["case-1", "case-2"]);
  assert.deepEqual(requests.map((r) => [r.path, r.query_text, r.limit, r.cursor]),
    [["/api/v2/prompt-cases/search", "谷物粉 多区块", 24, undefined],
      ["/api/v2/prompt-cases/search", "谷物粉 多区块", 24, "next"]]);
});
