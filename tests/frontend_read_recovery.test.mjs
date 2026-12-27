import assert from "node:assert/strict";
import { originalResponse } from "./original_fixture.mjs";
import { existsSync, mkdtempSync, readFileSync, rmdirSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import vm from "node:vm";
import { apiGenerationExample, loadGuideExample } from "../scripts/developer_api_examples.mjs";

function extract(source, name) {
  const start = source.search(new RegExp("^(?:async )?function " + name + "\\(", "m"));
  assert.notEqual(start, -1, name);
  return source.slice(start, source.indexOf("\n}", start) + 2);
}

function install(source, globals, names) {
  return vm.runInNewContext(names.map((name) => extract(source, name)).join("\n") +
    "\n({" + names.join(",") + "})", globals);
}

function clock() {
  const callbacks = new Map();
  let next = 0;
  return {
    setTimeout(run, milliseconds) {
      callbacks.set(++next, { run, milliseconds });
      return next;
    },
    clearTimeout(id) { callbacks.delete(id); },
    expire(milliseconds) {
      const due = [...callbacks].filter(([, item]) => item.milliseconds === milliseconds);
      assert.ok(due.length);
      for (const [id, item] of due) {
        callbacks.delete(id);
        item.run();
      }
    },
  };
}

function desktopStartupFixture({ search = "?module=v3", token = "existing-session" } = {}) {
  const html = readFileSync(new URL("../src_skeleton/app/static/index.html", import.meta.url), "utf8");
  const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];
  const origin = "https://alchemy.example";
  const requests = [];
  const window = { location: new URL(origin + "/" + search), setTimeout() {} };
  const document = { head: { appendChild() {} }, createElement: () => ({ setAttribute() {} }) };
  const fetch = (path, options) => new Promise((resolve) => requests.push({ path, options, resolve }));
  vm.runInNewContext(source, {
    window, document, fetch, URL, URLSearchParams, AbortController, DOMException,
    navigator: { userAgent: "Desktop" }, localStorage: { getItem: () => token },
  });
  return { requests, window, origin, changeToken: (value) => { token = value; } };
}

test("V3 desktop startup overlaps policy and session, then hands off the catalog and first cover request", async () => {
  const { requests, window, origin } = desktopStartupFixture();
  const take = window.takeAlchemyV3StartupResponse;
  const bearer = "Bearer existing-session";
  const policy = "/api/v2/veyra/auth-policy";
  const cookie = "/api/v2/veyra/session-cookie";
  const catalog = "/api/v3/creative-agent/projects?limit=9&view=summary";
  const covers = "/api/v3/creative-agent/project-outputs?limit=2&compact=true&surface=home_preview&project_ids=first%2Csecond&cover_only=true";
  assert.deepEqual(requests.map(({ path }) => path), [policy, cookie]);
  assert.equal(requests[0].options.headers, undefined);
  assert.equal(requests[1].options.headers.Authorization, bearer);

  requests[0].resolve(Response.json({ enabled: true }));
  assert.deepEqual(await (await take(origin + policy, "GET", "")).json(), { enabled: true });
  assert.equal(requests.length, 2);
  assert.equal(take(origin + catalog, "GET", "Bearer other-session"), null);
  const pendingCatalog = take(origin + catalog, "GET", bearer);
  requests[1].resolve(Response.json({ ok: true, user_id: 12 }));
  await new Promise(setImmediate);
  assert.equal(requests[2].path, catalog);
  const projects = [{ project_id: "first" }, { project_id: "second" }, { project_id: "third" }];
  requests[2].resolve(Response.json({ projects }));
  assert.deepEqual(await (await pendingCatalog).json(), { projects });
  assert.equal(take(origin + catalog, "GET", bearer), null);
  assert.equal(requests[3].path, covers);
  const pendingCover = take(origin + covers + "&t=123", "GET", bearer);
  requests[3].resolve(Response.json({ items: [] }));
  assert.deepEqual(await (await pendingCover).json(), { items: [] });
  assert.equal(requests.length, 4);
});

test("V3 desktop startup skips ticket login and discards prefetched results after an account change", async () => {
  assert.deepEqual(desktopStartupFixture({ search: "?module=v3&ticket=fixture" }).requests, []);
  assert.deepEqual(desktopStartupFixture({ token: "" }).requests, []);
  const { requests, window, origin, changeToken } = desktopStartupFixture();
  const catalog = "/api/v3/creative-agent/projects?limit=9&view=summary";
  const catalogRead = window.takeAlchemyV3StartupResponse(origin + catalog, "GET", "Bearer existing-session");
  requests[0].resolve(Response.json({ enabled: true }));
  changeToken("other-session");
  requests[1].resolve(Response.json({ ok: true }));
  await assert.rejects(catalogRead, { name: "AbortError" });
  assert.equal(requests.length, 2);
});

test("V3 desktop startup leaves the catalog to the normal login flow when cookie sync fails", async () => {
  const { requests, window, origin } = desktopStartupFixture();
  const pending = window.takeAlchemyV3StartupResponse(
    origin + "/api/v3/creative-agent/projects?limit=9&view=summary", "GET", "Bearer existing-session",
  );
  requests[0].resolve(Response.json({ enabled: true }));
  requests[1].resolve(new Response(null, { status: 401 }));
  assert.equal(await pending, null);
  assert.equal(requests.length, 2);
});

test("official V2 API example recovers a lost response by UUID without replaying the saved POST", async () => {
  const { prepareV2Task, submitV2Task } = await loadGuideExample("v2-api-submit-example");
  const task = prepareV2Task("case_example", "Example prompt");
  assert.match(task.key, /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/);
  assert.notEqual(prepareV2Task("case_example", "Example prompt").key, task.key);

  const originalFetch = globalThis.fetch;
  const requests = [];
  globalThis.fetch = async (url, options) => {
    requests.push({ url: String(url), options: { ...options, signal: undefined } });
    if (requests.length === 1) throw new Error("response lost");
    return Response.json({ run_id: "original-run" });
  };
  try {
    const saved = JSON.parse(JSON.stringify(task));
    assert.equal(await submitV2Task("https://alchemy.example", "test-key", task), "original-run");
    assert.deepEqual(task, saved);
    assert.equal(requests.length, 2);
    assert.equal(requests[0].options.method, "POST");
    assert.equal(requests[1].options.method, "GET");
    assert.equal(requests[1].url, "https://alchemy.example/api/v2/creative/submissions/" + saved.key);
    assert.equal(requests[1].options.body, undefined);
    assert.equal(requests[0].url, "https://alchemy.example/api/v2/creative/runs/async");
    assert.equal(requests[0].options.headers["Idempotency-Key"], task.key);
    assert.equal(requests[0].options.body, task.body);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("official V1 and LAB examples submit saved tasks using the correct idempotency key locations", async () => {
  const { prepareV1Session, prepareV1Image, prepareLabSession, submitSavedTask } =
    await loadGuideExample("v1-lab-api-submit-example");
  const savedSession = prepareV1Session("project");
  const savedImage = prepareV1Image("ses_original", "Example");
  const savedLab = prepareLabSession("Example", "M001");
  const uuid = /^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/;
  assert.match(savedSession.headers["Idempotency-Key"], uuid);
  assert.match(savedLab.headers["Idempotency-Key"], uuid);
  assert.match(JSON.parse(savedImage.body).idempotency_key, uuid);
  assert.equal(JSON.parse(savedImage.body).session_id, "ses_original");

  const originalFetch = globalThis.fetch;
  const requests = [];
  globalThis.fetch = async (url, options) => {
    requests.push({ path: url.pathname, options: { ...options, signal: undefined } });
    return Response.json(url.pathname.includes("/lab/") ? { session: { id: "original" } } : { id: "original" });
  };
  try {
    for (const saved of [savedSession, savedImage, savedLab]) {
      const restored = JSON.parse(JSON.stringify(saved));
      await submitSavedTask("https://alchemy.example", "test-key", saved);
      await submitSavedTask("https://alchemy.example", "test-key", restored);
      assert.deepEqual(requests.at(-1), requests.at(-2));
    }
    assert.deepEqual(requests.filter((_, index) => index % 2 === 0).map(item => item.path), [
      "/v1/sessions", "/v1/image/jobs", "/api/lab/rare-style-explorer/sessions",
    ]);
    assert.equal(requests[2].options.headers["Idempotency-Key"], undefined);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("copied V3 script restarts with the saved project and job keys after losing the job receipt", async () => {
  const directory = mkdtempSync(join(tmpdir(), "alchemy-v3-api-"));
  const script = join(directory, "example.mjs");
  const taskFile = join(directory, "alchemy-v3-task.json");
  const moduleUrl = pathToFileURL(script).href;
  const originalFetch = globalThis.fetch;
  const originalLog = console.log;
  const requests = [];
  const projects = new Set();
  const jobs = new Set();
  const lookups = [];
  let loseReceipt = true;
  try {
    writeFileSync(script, apiGenerationExample("https://alchemy.example"));
    console.log = () => {};
    globalThis.fetch = async (url, options) => {
      const path = new URL(url).pathname;
      const json = content => Response.json(content);
      if (path === "/api/access/capabilities") return json({ user_id: 101, surfaces: ["v3"] });
      if (options.method === "POST") {
        const key = options.headers["Idempotency-Key"];
        requests.push({ path, key, body: options.body });
        if (path.endsWith("/projects")) {
          projects.add(key);
          return json({ project: { project_id: "original_project" } });
        }
        jobs.add(key);
        if (loseReceipt) {
          loseReceipt = false;
          throw new Error("lost job receipt");
        }
        return json({ job_id: "original_job" });
      }
      if (path.includes("/job-submissions/")) {
        assert.equal(options.method, "GET");
        lookups.push(path.split("/").at(-1));
        assert.ok(jobs.has(path.split("/").at(-1)));
        return json({ project_id: "original_project", operation_id: "original_op", job_id: "original_job" });
      }
      if (path.endsWith("/export")) {
        return json({ manifest: { generated_assets: [{ download_url: "/api/v3/creative-agent/outputs/original/download" }] } });
      }
      if (path.endsWith("/original/download")) {
        assert.equal(options.method, "GET");
        assert.equal(url.search, "");
        return originalResponse();
      }
      return json({ job_id: "original_job", status: "generated" });
    };
    const run = async (name, mode) => {
      const { runV3 } = await import(moduleUrl + "?" + name);
      return runV3({ mode, taskFile, apiKey: "test-key" });
    };
    assert.deepEqual(await run("first", "--generate"), [taskFile + ".image-1.png"]);
    assert.deepEqual(lookups, [requests[1].key]);
    assert.equal(requests.length, 2);
    const saved = readFileSync(taskFile, "utf8");
    assert.equal(saved.includes("test-key"), false);
    assert.deepEqual(await run("lookup", "--resume"), [taskFile + ".image-1.png"]);
    assert.equal(requests.length, 2);
    assert.deepEqual(await run("retry", "--generate"), [taskFile + ".image-1.png"]);
    assert.deepEqual(await run("download", "--resume"), [taskFile + ".image-1.png"]);
    assert.equal(readFileSync(taskFile, "utf8"), saved);
    assert.equal(requests.length, 2);
    assert.equal(requests.filter(x => x.path.endsWith("/projects")).length, 1);
    assert.equal(projects.size, 1);
    assert.equal(jobs.size, 1);
    assert.notEqual(requests[0].key, requests[1].key);
  } finally {
    globalThis.fetch = originalFetch;
    console.log = originalLog;
    for (const file of [script, taskFile, taskFile + ".project", taskFile + ".job", taskFile + ".image-1.png"]) {
      if (existsSync(file)) unlinkSync(file);
    }
    rmdirSync(directory);
  }
});

const never = () => new Promise(() => {});
for (const [surface, file] of [
  ["desktop", "../src_skeleton/app/static/app.js"],
  ["H5", "../src_skeleton/app/mobile_static/mobile.js"],
]) {
  const source = readFileSync(new URL(file, import.meta.url), "utf8").replaceAll("\r\n", "\n");

  test(surface + " V3 home cover always uses the output thumbnail route", () => {
    const coverName = surface === "desktop" ? "v3OutputStrictThumbImageUrl" : "mobileV3HomeThumbUrl";
    const urlName = surface === "desktop" ? "v3HomeThumbnailUrl" : "mobileV3HomeThumbnailUrl";
    const { [coverName]: cover } = install(source, {
      v3MediaUrl: (url) => url,
      mobileV3MediaUrl: (url) => url,
      uniqueNonEmpty: (values) => [...new Set(values.filter(Boolean))],
    }, [coverName, urlName]);
    const base = "/api/v3/creative-agent/outputs/saved";
    assert.equal(cover({ preview_url: base + "/preview.webp" }), base + "/thumbnail");
    assert.equal(cover({ thumbnail_url: base + "/download" }), base + "/thumbnail");
    assert.equal(cover({ thumbnail_url: "https://media.example/saved.png", download_url: base + "/download" }), "");
    assert.equal(cover({ metadata: { thumbnail_url: base + "/thumbnail" } }), base + "/thumbnail");
  });

  test(surface + " retries a stalled read with the same URL", async () => {
    const window = clock();
    const { readWithTimeout } = install(source, { window, DOMException, AbortController }, [
      "withRequestDeadline", "readWithTimeout",
    ]);
    const requests = [];
    const load = (path, { signal }) => {
      requests.push({ path, signal });
      return requests.length === 1 ? never() : "original result";
    };
    const read = readWithTimeout(load, "/projects/original", { retry: true });
    window.expire(8000);
    assert.equal(await read, "original result");
    assert.equal(requests[0].signal.aborted, true);
    assert.deepEqual(requests.map(({ path }) => path), ["/projects/original", "/projects/original"]);
  });

  test(surface + " recovers a lost V2 receipt with the same key and payload", async () => {
    const requests = [];
    const notices = [];
    const window = clock();
    const context = vm.createContext({
      window, DOMException, AbortController,
      crypto: { randomUUID: () => "operation-id" },
      getVeyraToken: () => "current-session",
      v2Delay: async () => {},
      updateV2Notice: (notice) => notices.push(notice),
      v2Request: (path, options) => {
        requests.push({ path, options });
        return requests.length === 1 ? never() : { run_id: "original-run" };
      },
    });
    const library = readFileSync(new URL("../src_skeleton/app/static/task-submission.js", import.meta.url), "utf8");
    vm.runInContext([library, extract(source, "withRequestDeadline"), extract(source, "submitV2Run")].join("\n"), context);
    const {submitV2Run} = context;
    const body = { user_prompt: "offline fixture" };
    const receipt = submitV2Run(body);
    window.expire(8000);
    assert.equal((await receipt).run_id, "original-run");
    assert.equal(notices.length, 1);
    assert.equal(requests.length, 2);
    assert.equal(requests[0].path, "/creative/runs/async");
    assert.equal(requests[0].options.headers["Idempotency-Key"], "operation-id");
    assert.equal(JSON.stringify(requests[0].options.body), JSON.stringify(body));
    assert.equal(requests[0].options.signal.aborted, true);
    assert.equal(requests[1].path, "/creative/submissions/operation-id");
    assert.equal(requests[1].options.method, "GET");
    assert.equal(requests[1].options.body, undefined);
  });

  test(surface + " V2 gallery uses only small variants and leaves original for the lightbox", () => {
    const { v2HistoryImageCandidates, v2OutputImageCandidates } = install(source, {
      uniqueNonEmpty: (items) => [...new Set(items.filter(Boolean))],
      v2ExplicitDownloadUrl: (item) => item.url,
      v2OutputThumbnailUrl: (id) => "/outputs/" + id + "/thumbnail",
      v2OutputPreviewUrl: (id) => "/outputs/" + id + "/preview",
      v2DisplayMediaUrl: (url) => url,
      v2MediaUrl: (url) => url,
    }, ["v2HistoryImageCandidates", "v2OutputImageCandidates"]);
    const url = "/outputs/image/download";
    const item = { output_id: "image", url, thumbnail_url: url };
    for (const candidates of [v2HistoryImageCandidates, v2OutputImageCandidates]) {
      assert.deepEqual([...new Set(candidates(item))], [
        "/outputs/image/thumbnail", "/outputs/image/preview",
      ]);
      assert.equal(candidates(item, { thumbnail: false })[0], url);
    }
  });

  test(surface + " V2 lightbox opens the existing preview and keeps the original download", () => {
    const preview = "/api/v2/image/history/out_saved/preview";
    const thumb = "/api/v2/image/history/out_saved/thumbnail";
    const original = "/api/v2/outputs/out_saved/download";
    let loadOptions;
    let download;
    const els = {
      lightboxTitle: {}, lightboxImage: { dataset: {} }, lightboxMeta: {}, lightboxInfo: {}, lightboxPromptText: {},
      lightboxV2Review: {}, lightboxV2ReviewStatus: {}, lightboxV2ReviewDetails: {}, lightboxV2ReviewReason: {},
      lightboxPromptBtn: { classList: { toggle() {} } }, copyPromptBtn: {}, imageLightbox: {},
      closeImageLightboxBtn: { focus() {} },
    };
    const { openImageLightbox } = install(source, {
      els, document: { body: { classList: { add() {} } } },
      bindProgressiveLightboxImage: (_image, options) => { loadOptions = options; },
      bindDownloadLink: (_button, url) => { download = url; },
      normalizeOriginalDownloadUrl: (url) => url,
      shareDescriptionFromPrompt: () => "", shareCurrentLightboxImage() {},
      setPromptCopyState() {}, closeLightboxPrompt() {}, resetLightboxZoom() {}, renderLightboxActions() {},
    }, ["v2ReviewText", "v2ReviewExplanation", "openImageLightbox"]);
    openImageLightbox({ url: original, thumbnailUrl: thumb, previewUrl: preview, v2Preview: true });
    assert.equal(loadOptions.displayUrl, preview);
    assert.equal(loadOptions.thumbnailUrl, thumb);
    assert.equal(loadOptions.recoverPreview, true);
    assert.equal(loadOptions.originalUrl, original);
    assert.equal(download, original);
    assert.equal(els.lightboxImage.dataset.fullUrl, original);
    openImageLightbox({ url: original, thumbnailUrl: thumb, previewUrl: preview });
    assert.equal(loadOptions.displayUrl, original);
    assert.equal(loadOptions.recoverPreview, false);
    assert.equal(els.lightboxV2Review.hidden, true);
  });

  test(surface + " V2 lightbox retries only the stalled preview and cancels when closed", async () => {
    const window = clock();
    const preview = "/api/v2/image/history/out_saved/preview";
    const requests = [];
    const { loadV2LightboxSource } = install(source, {
      window, DOMException, AbortController,
      resolveAuthenticatedMediaSource: (url, { signal }) => {
        requests.push({ url, signal });
        return requests.length === 2 ? { url: "blob:preview", objectUrl: true } : never();
      },
    }, ["withRequestDeadline", "loadV2LightboxSource"]);
    const first = new AbortController();
    const reading = loadV2LightboxSource(preview, "/original", first.signal);
    window.expire(8000);
    assert.equal((await reading).url, "blob:preview");
    assert.deepEqual(requests.map(({ url }) => url), [preview, preview]);
    assert.equal(requests[0].signal.aborted, true);
    const closing = new AbortController();
    const closed = loadV2LightboxSource(preview, "/original", closing.signal);
    closing.abort();
    await assert.rejects(closed, { name: "AbortError" });
    assert.equal(requests.length, 3);
    assert.equal(requests[2].signal.aborted, true);
  });

  test(surface + " V2 legacy preview falls back on 404 and respects access errors", async () => {
    const requests = [];
    const window = clock();
    let status = 404;
    const { loadV2LightboxSource } = install(source, {
      window, DOMException, AbortController,
      resolveAuthenticatedMediaSource: async (url) => {
        requests.push(url);
        if (url === "/preview") throw Object.assign(new Error("preview unavailable"), { status });
        return { url: "blob:original" };
      },
    }, ["withRequestDeadline", "loadV2LightboxSource"]);
    assert.equal((await loadV2LightboxSource("/preview", "/original", new AbortController().signal)).url, "blob:original");
    assert.deepEqual(requests, ["/preview", "/original"]);
    requests.length = 0;
    status = 403;
    await assert.rejects(loadV2LightboxSource("/preview", "/original", new AbortController().signal), { status: 403 });
    assert.deepEqual(requests, ["/preview"]);
  });

  test(surface + " gives a search cover the next free slot without cancelling history or duplicating reads", async () => {
    const desktop = surface === "desktop";
    const queue = desktop ? "v3ProtectedMediaQueue" : "protectedMediaQueue";
    const start = source.indexOf("const " + queue + " =");
    const end = source.indexOf(extract(source, "resolveAuthenticatedMediaSource"), start)
      + extract(source, "resolveAuthenticatedMediaSource").length;
    const reads = [];
    const resolve = vm.runInNewContext(source.slice(start, end) + "\nresolveAuthenticatedMediaSource", {
      ...clock(), AbortController, getVeyraToken: () => "scope",
      mediaUrlNeedsAuthenticatedFetch: () => true, URL: { createObjectURL: () => "blob:image" },
      fetch: (url, { priority, signal }) => new Promise((done) => {
        reads.push({ url, priority, signal, finish: () => done({
          ok: true, blob: async () => ({ type: "image/webp", size: 1 }),
        }) });
      }),
    });
    const hold = Array.from({ length: 8 }, (_, i) => resolve("/history/" + i));
    const queued = resolve("/withdrawn");
    const cancel = new AbortController();
    const joined = resolve("/withdrawn", { searchLead: true, signal: cancel.signal });
    cancel.abort();
    await assert.rejects(joined, { name: "AbortError" });
    const tile = resolve("/cover");
    const lead = resolve("/cover", { searchLead: true });
    assert.equal(reads.length, 2);
    reads[0].finish();
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(reads[2].url, "/cover");
    assert.equal(reads[2].priority, "high");
    assert.equal(reads[1].signal.aborted, false);
    reads[2].finish();
    await Promise.all([tile, lead]);
    for (let i = 1; i < reads.length; i++) {
      if (i !== 2) reads[i].finish();
      await new Promise(resolve => setImmediate(resolve));
    }
    await Promise.all([...hold, queued]);
    assert.equal(reads.length, 10);
    assert.equal(reads.at(-1).url, "/withdrawn");
    assert.equal(reads.at(-1).priority, "low");
    assert.equal(reads[3].url, "/history/2");
  });

  test(surface + " hands the search slot to the next query and returns it when search goes idle", async () => {
    const desktop = surface === "desktop";
    const enqueue = desktop ? "fetchV3ProtectedMediaBlob" : "fetchProtectedMediaBlob";
    const start = source.indexOf("const " + (desktop ? "v3ProtectedMediaQueue" : "protectedMediaQueue"));
    const end = source.indexOf(extract(source, enqueue), start) + extract(source, enqueue).length;
    const reads = [];
    const { add, demand } = vm.runInNewContext(source.slice(start, end)
      + "\n({add:" + enqueue + ", demand:reserveV2SearchSlot})", {
      ...clock(), AbortController, getVeyraToken: () => "scope",
      fetch: (url) => new Promise(done => reads.push({ url,
        finish: () => done({ ok: true, blob: async () => ({ size: 1, type: "image/webp" }) }),
      })),
    });
    const history = [add("h1"), add("h2"), add("h3"), add("h4")];
    demand(true, true);
    reads[0].finish();
    await history[0];
    assert.equal(reads.length, 2);
    // A regular card has a URL before the first structured result does.
    const next = add("tile", null, { searchTile: true });
    assert.equal(reads.length, 2, "only the lead may take the last free slot");
    const lead = add("first", null, { searchLead: true });
    assert.equal(reads[2].url, "first");
    demand(true, false);
    reads[2].finish();
    await lead;
    assert.equal(reads[3].url, "tile");
    reads[3].finish();
    await next;
    assert.equal(reads.length, 4);
    const like = add("similar", null, { searchLead: true });
    assert.equal(reads[4].url, "similar");
    reads[4].finish();
    await like;
    demand(false);
    assert.equal(reads[5].url, "h3");
    reads[1].finish();
    reads[5].finish();
    await history[2];
    reads[6].finish();
    await Promise.all(history);
  });

  test(surface + " keeps a download slot for thumbnails and releases a stalled original", async () => {
    const desktop = surface === "desktop";
    const queue = desktop ? "v3ProtectedMediaQueue" : "protectedMediaQueue";
    const enqueue = desktop ? "fetchV3ProtectedMediaBlob" : "fetchProtectedMediaBlob";
    const start = source.indexOf("const " + queue + " =");
    const end = source.indexOf(extract(source, enqueue), start) + extract(source, enqueue).length;
    const requests = [];
    const timers = clock();
    const add = vm.runInNewContext(source.slice(start, end) + "\n" + enqueue, {
      ...timers, AbortController, getVeyraToken: () => "",
      fetch: async (url, { signal }) => {
        requests.push(url);
        return {
          ok: true,
          blob: () => url.endsWith("/thumbnail") ? { size: 1, type: "image/webp" } :
            new Promise((_, reject) => signal.addEventListener("abort", () => reject(signal.reason), { once: true })),
        };
      },
    });
    const first = add("/api/first/download", null, { preview: true });
    const second = add("/api/second/download", null, { preview: true });
    await add("/api/third/thumbnail");
    assert.deepEqual(requests.slice(0, 2), ["/api/first/download", "/api/third/thumbnail"]);
    timers.expire(30000);
    await assert.rejects(first, { name: "AbortError" });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(requests.at(-1), "/api/second/download");
    timers.expire(30000);
    await assert.rejects(second, { name: "AbortError" });
  });
}
