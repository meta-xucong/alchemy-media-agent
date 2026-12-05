import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source = readFileSync(
  new URL("../src_skeleton/app/static/app.js", import.meta.url),
  "utf8",
);
const mobileSource = readFileSync(
  new URL("../src_skeleton/app/mobile_static/mobile.js", import.meta.url),
  "utf8",
);
const apiAccessSource = readFileSync(
  new URL("../src_skeleton/app/static/api-access.js", import.meta.url),
  "utf8",
);
const accountAccessSource = readFileSync(
  new URL("../src_skeleton/app/static/account-access.js", import.meta.url),
  "utf8",
);

function extractFunction(name, nextMarker) {
  const start = source.indexOf(`function ${name}(`);
  const asyncStart = source.indexOf(`async function ${name}(`);
  const functionStart = asyncStart >= 0 ? asyncStart : start;
  const end = source.indexOf(nextMarker, functionStart);
  assert.ok(functionStart >= 0 && end > functionStart, `${name} function must be present`);
  return source.slice(functionStart, end);
}

function extractV3RecoveryUnit() {
  return [
    extractFunction("recoverV3GeneratedJob", "\nfunction v3JobAwaitingFinalDelivery"),
    extractFunction("v3RecoveryDelayMs", "\nfunction v3RecoveryProgressPresentation"),
    extractFunction("v3RecoveryProgressPresentation", "\nfunction v3RecoveryAttemptLimitForServerWatchdog"),
  ].join("\n");
}

test("API/MCP account requests are explicitly prioritized over media fetches", () => {
  assert.match(apiAccessSource, /priority:\s*"high"/);
  assert.match(accountAccessSource, /priority:\s*"high"/);
  assert.match(source, /priority:\s*"low"/);
  assert.match(mobileSource, /priority:\s*"low"/);
});

test("job output projection signature ignores progress-only changes", () => {
  const context = {};
  vm.runInNewContext(
    extractFunction("v3JobOutputProjectionSignature", "\nfunction withV3SoftTimeout"),
    context,
  );
  const before = context.v3JobOutputProjectionSignature({
    status: "generating",
    progress: 20,
    metadata: {},
    candidates: [],
    asset_series: [],
  });
  const after = context.v3JobOutputProjectionSignature({
    status: "generating",
    progress: 80,
    metadata: {},
    candidates: [],
    asset_series: [],
  });
  const withOutput = context.v3JobOutputProjectionSignature({
    status: "generating",
    metadata: {},
    candidates: [{ output_id: "out_1" }],
  });
  assert.equal(before, "");
  assert.equal(after, "");
  assert.notEqual(withOutput, "");
});

test("recovery does not refresh project projections on unchanged poll ticks", async () => {
  const recoverySource = extractV3RecoveryUnit();
  let jobReads = 0;
  let projectRefreshes = 0;
  let timelineReads = 0;
  let outputReads = 0;
  const running = {
    status: "generating",
    metadata: {},
    candidates: [],
    asset_series: [],
  };
  const terminal = { ...running, status: "generated" };
  const context = {
    v3RecoveryMaxAttempts: 4,
    v3State: {},
    v3ApiBase: "/api/v3",
    v3Delay: async () => {},
    readWithTimeout: (read, path, { signal } = {}) => read(path, { signal }),
    request: async () => {
      jobReads += 1;
      return jobReads <= 2 ? running : terminal;
    },
    v3JobOutputProjectionSignature: (job) => {
      const outputs = (job.candidates || []).map((item) => item.output_id).filter(Boolean);
      return outputs.length ? JSON.stringify(outputs) : "";
    },
    v3JobHasTerminalOutcome: (job) => job.status === "generated",
    v3JobHasExpectedVisibleImages: () => false,
    v3JobHasRecoverablePartialDelivery: () => false,
    v3GenerationSessionOwns: () => true,
    v3SettleEcommerceTerminalReceipt: () => {},
    renderV3Job: () => {},
    refreshV3CurrentProject: async () => { projectRefreshes += 1; },
    loadV3ProjectTimeline: async () => { timelineReads += 1; },
    loadV3ProjectOutputs: async () => { outputReads += 1; },
    setV3Progress: () => {},
    v3JobProviderRetryActive: () => false,
    v3JobAwaitingFinalDelivery: () => false,
    v3RecoveryAttemptLimitForServerWatchdog: () => 0,
    v3RecoveredJobFromProjectOutputs: () => null,
    v3ProviderFailureUserMessage: () => "failed",
    clearV3RecoverPolling: () => {},
    renderV3ProjectDetail: () => {},
  };
  vm.runInNewContext(recoverySource, context);
  const result = await context.recoverV3GeneratedJob(
    "project_1",
    "job_1",
    new Error("pending"),
    { expectedCount: 1 },
  );
  assert.equal(result.status, "generated");
  assert.equal(jobReads, 3);
  assert.equal(projectRefreshes, 0);
  assert.equal(timelineReads, 0);
  assert.equal(outputReads, 0);
});

test("V3 protected media queue deduplicates URLs and caps active fetches at two", async () => {
  const start = source.indexOf("const v3ProtectedMediaQueue = [];");
  const end = source.indexOf("async function resolveAuthenticatedMediaSource", start);
  assert.ok(start >= 0 && end > start, "V3 protected media scheduler must be present");
  const schedulerSource = source.slice(start, end);
  let active = 0;
  let peak = 0;
  const fetches = new Map();
  const context = {
    AbortController,
    Map,
    setTimeout, clearTimeout, Promise,
    Error,
    getVeyraToken: () => "test-token",
    fetch: async (url) => {
      fetches.set(url, Number(fetches.get(url) || 0) + 1);
      active += 1;
      peak = Math.max(peak, active);
      await new Promise((resolve) => setTimeout(resolve, 10));
      active -= 1;
      return { ok: true, blob: async () => ({ size: 1, type: "image/png" }) };
    },
  };
  vm.runInNewContext(schedulerSource, context);
  const blobs = await Promise.all([
    context.fetchV3ProtectedMediaBlob("/api/v3/media/a", null),
    context.fetchV3ProtectedMediaBlob("/api/v3/media/a", null),
    context.fetchV3ProtectedMediaBlob("/api/v3/media/b", null),
    context.fetchV3ProtectedMediaBlob("/api/v3/media/c", null),
  ]);
  assert.equal(blobs.length, 4);
  assert.equal(fetches.get("/api/v3/media/a"), 1);
  assert.equal(peak, 2);
});

test("cancelled protected media is removed before an immediate same-URL retry", async () => {
  const start = source.indexOf("const v3ProtectedMediaQueue = [];");
  const end = source.indexOf("async function resolveAuthenticatedMediaSource", start);
  const schedulerSource = source.slice(start, end);
  const requests = [];
  const context = {
    AbortController,
    Map,
    setTimeout, clearTimeout, Promise,
    Error,
    getVeyraToken: () => "test-token",
    fetch: (url, options) => new Promise((resolve, reject) => {
      requests.push({ url, options, resolve, reject });
    }),
  };
  vm.runInNewContext(schedulerSource, context);
  const firstWaiter = new AbortController();
  const first = context.fetchV3ProtectedMediaBlob("/api/v3/media/retry", firstWaiter.signal)
    .catch((error) => error);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.length, 1);

  firstWaiter.abort();
  assert.equal((await first).name, "AbortError");

  const retry = context.fetchV3ProtectedMediaBlob("/api/v3/media/retry", null);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.length, 2);
  requests[0].reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
  requests[1].resolve({ ok: true, blob: async () => ({ size: 1, type: "image/png" }) });
  assert.deepEqual(await retry, { size: 1, type: "image/png" });
});

test("protected media in-flight deduplication is isolated by authentication token", async () => {
  const start = source.indexOf("const v3ProtectedMediaQueue = [];");
  const end = source.indexOf("async function resolveAuthenticatedMediaSource", start);
  const schedulerSource = source.slice(start, end);
  const requests = [];
  let token = "account-a-token";
  const context = {
    AbortController,
    Map,
    setTimeout, clearTimeout, Promise,
    Error,
    getVeyraToken: () => token,
    fetch: (url, options) => new Promise((resolve, reject) => {
      requests.push({ url, options, resolve, reject });
    }),
  };
  vm.runInNewContext(schedulerSource, context);
  const accountA = context.fetchV3ProtectedMediaBlob("/api/v3/media/shared", null);
  await new Promise((resolve) => setImmediate(resolve));
  token = "account-b-token";
  const accountB = context.fetchV3ProtectedMediaBlob("/api/v3/media/shared", null);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests.length, 2);
  assert.equal(requests[0].options.headers.Authorization, "Bearer account-a-token");
  assert.equal(requests[1].options.headers.Authorization, "Bearer account-b-token");
  for (const request of requests) {
    request.resolve({ ok: true, blob: async () => ({ size: 1, type: "image/png" }) });
  }
  assert.deepEqual(await accountA, { size: 1, type: "image/png" });
  assert.deepEqual(await accountB, { size: 1, type: "image/png" });
});

test("V3 authenticated image fetch waits for intersection and cancels offscreen work", async () => {
  const start = source.indexOf("const v3DeferredImageLoads = new Map();");
  const end = source.indexOf("function bindProgressiveLightboxImage", start);
  assert.ok(start >= 0 && end > start, "V3 deferred image binder must be present");
  const imageSource = source.slice(start, end);
  const observers = [];
  class MockIntersectionObserver {
    constructor(callback) {
      this.callback = callback;
      this.observed = new Set();
      observers.push(this);
    }
    observe(image) { this.observed.add(image); }
    unobserve(image) { this.observed.delete(image); }
    intersect(image) {
      this.callback([{ target: image, isIntersecting: true, intersectionRatio: 1 }]);
    }
  }
  let fetchCount = 0;
  const context = {
    Map,
    WeakMap,
    AbortController,
    IntersectionObserver: MockIntersectionObserver,
    Date,
    Math,
    URL,
    uniqueNonEmpty: (values) => [...new Set(values.filter(Boolean))],
    mediaUrlNeedsAuthenticatedFetch: () => true,
    releaseImageObjectUrl: () => {},
    resolveAuthenticatedMediaSource: async (url) => {
      fetchCount += 1;
      return { url: `blob:${url}`, objectUrl: false };
    },
    v3State: { projectDetailProjectId: "project_1", projectDetailEpoch: 1 },
    v3ProjectDetailSignal: () => undefined,
  };
  vm.runInNewContext(imageSource, context);
  const makeImage = () => ({
    dataset: {},
    loading: "lazy",
    isConnected: true,
    classList: { add() {}, remove() {} },
    removeAttribute() { this.src = ""; },
  });

  const offscreen = makeImage();
  context.bindImageWithFallback(offscreen, ["/api/v3/media/offscreen"], {
    deferAuthenticated: true,
    v3Queued: true,
  });
  assert.equal(fetchCount, 0);
  observers[0].intersect(offscreen);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchCount, 1);

  const controller = new AbortController();
  const cancelled = makeImage();
  context.bindImageWithFallback(cancelled, ["/api/v3/media/cancelled"], {
    deferAuthenticated: true,
    v3Queued: true,
    signal: controller.signal,
  });
  controller.abort();
  observers[0].intersect(cancelled);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(fetchCount, 1);
});

test("desktop lazy protected history images wait for visibility and abort when the list is cleared", async () => {
  const start = source.indexOf("const v3DeferredImageLoads = new Map();");
  const end = source.indexOf("function bindProgressiveLightboxImage", start);
  const cleanupStart = source.indexOf("function clearHistoryMedia(");
  const cleanupEnd = source.indexOf("\nfunction historyWindowLabel", cleanupStart);
  assert.ok(start >= 0 && end > start && cleanupEnd > cleanupStart);
  const imageSource = `${source.slice(start, end)}\n${source.slice(cleanupStart, cleanupEnd)}`;
  let observer;
  class MockIntersectionObserver {
    constructor(callback) { this.callback = callback; observer = this; }
    observe(image) { this.image = image; }
    unobserve() { this.image = null; }
    intersect(image) { this.callback([{ target: image, isIntersecting: true, intersectionRatio: 1 }]); }
  }
  let fetchSignal = null;
  const context = {
    Map, WeakMap, AbortController, IntersectionObserver: MockIntersectionObserver,
    Date, Math, URL, uniqueNonEmpty: (values) => [...new Set(values.filter(Boolean))],
    mediaUrlNeedsAuthenticatedFetch: () => true,
    releaseImageObjectUrl: () => {},
    resolveAuthenticatedMediaSource: (_url, options) => {
      fetchSignal = options.signal;
      return new Promise(() => {});
    },
    v3State: {}, v3ProjectDetailSignal: () => undefined,
  };
  vm.runInNewContext(imageSource, context);
  const image = {
    dataset: {}, loading: "lazy", isConnected: true,
    classList: { add() {}, remove() {} },
    removeAttribute() { this.src = ""; },
  };
  context.bindImageWithFallback(image, ["/api/v2/image/history/out_1/thumbnail"]);
  assert.equal(fetchSignal, null, "lazy protected media must not fetch before intersection");
  observer.intersect(image);
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(fetchSignal);
  const root = { querySelectorAll: () => [image], innerHTML: "" };
  context.clearHistoryMedia(root);
  assert.equal(fetchSignal.aborted, true, "clearing a history window must cancel its active image request");
});

test("mobile protected media queue deduplicates requests and caps active fetches at two", async () => {
  const start = mobileSource.indexOf("const protectedMediaQueue = [];");
  const end = mobileSource.indexOf("function cancelDeferredAuthenticatedImage", start);
  assert.ok(start >= 0 && end > start, "mobile protected media scheduler must be present");
  let active = 0;
  let peak = 0;
  const fetches = new Map();
  const context = {
    Map, WeakMap, AbortController, Promise, Error, setTimeout, clearTimeout, getVeyraToken: () => "test-token",
    fetch: async (url) => {
      fetches.set(url, Number(fetches.get(url) || 0) + 1);
      active += 1;
      peak = Math.max(peak, active);
      await new Promise((resolve) => setTimeout(resolve, 10));
      active -= 1;
      return { ok: true, blob: async () => ({ size: 1, type: "image/png" }) };
    },
  };
  vm.runInNewContext(mobileSource.slice(start, end), context);
  const blobs = await Promise.all([
    context.fetchProtectedMediaBlob("/api/v2/media/a", null),
    context.fetchProtectedMediaBlob("/api/v2/media/a", null),
    context.fetchProtectedMediaBlob("/api/v2/media/b", null),
    context.fetchProtectedMediaBlob("/api/v2/media/c", null),
  ]);
  assert.equal(blobs.length, 4);
  assert.equal(fetches.get("/api/v2/media/a"), 1);
  assert.equal(peak, 2);
});

test("mobile lazy protected history images defer until visible and cancel when cleared", async () => {
  const start = mobileSource.indexOf("const protectedMediaQueue = [];");
  const end = mobileSource.indexOf("function bindProgressiveLightboxImage", start);
  const cleanupStart = mobileSource.indexOf("function clearHistoryMedia(");
  const cleanupEnd = mobileSource.indexOf("\nfunction historyWindowLabel", cleanupStart);
  assert.ok(start >= 0 && end > start && cleanupEnd > cleanupStart);
  const imageSource = `${mobileSource.slice(start, end)}\n${mobileSource.slice(cleanupStart, cleanupEnd)}`;
  let observer;
  class MockIntersectionObserver {
    constructor(callback) { this.callback = callback; observer = this; }
    observe(image) { this.image = image; }
    unobserve() { this.image = null; }
    intersect(image) { this.callback([{ target: image, isIntersecting: true, intersectionRatio: 1 }]); }
  }
  let fetchSignal = null;
  const context = {
    Map, WeakMap, AbortController, IntersectionObserver: MockIntersectionObserver,
    setTimeout: () => 0, clearTimeout() {},
    Date, Math, URL, uniqueNonEmpty: (values) => [...new Set(values.filter(Boolean))],
    mediaUrlNeedsAuthenticatedFetch: () => true,
    releaseImageObjectUrl: () => {},
    fetch: (_url, options) => { fetchSignal = options.signal; return new Promise(() => {}); },
    getVeyraToken: () => "test-token",
  };
  vm.runInNewContext(imageSource, context);
  const image = {
    dataset: {}, loading: "lazy", isConnected: true,
    classList: { add() {}, remove() {} },
    removeAttribute() { this.src = ""; },
  };
  context.bindImageWithFallback(image, ["/api/v2/image/history/out_1/thumbnail"]);
  assert.equal(fetchSignal, null, "lazy protected media must not fetch before intersection");
  observer.intersect(image);
  await new Promise((resolve) => setImmediate(resolve));
  assert.ok(fetchSignal);
  context.clearHistoryMedia({ querySelectorAll: () => [image], innerHTML: "" });
  assert.equal(fetchSignal.aborted, true);
});

test("V3 deferred image teardown releases disconnected image references and subscriptions", () => {
  const start = source.indexOf("const v3DeferredImageLoads = new Map();");
  const end = source.indexOf("function bindProgressiveLightboxImage", start);
  const imageSource = `${source.slice(start, end)}\nthis.deferredCount = () => v3DeferredImageLoads.size;`;
  const observers = [];
  class MockIntersectionObserver {
    constructor(callback) { this.callback = callback; this.observed = new Set(); observers.push(this); }
    observe(image) { this.observed.add(image); }
    unobserve(image) { this.observed.delete(image); }
  }
  const context = {
    Map,
    WeakMap,
    AbortController,
    IntersectionObserver: MockIntersectionObserver,
    Date,
    Math,
    URL,
    uniqueNonEmpty: (values) => [...new Set(values.filter(Boolean))],
    mediaUrlNeedsAuthenticatedFetch: () => true,
    releaseImageObjectUrl: () => {},
    resolveAuthenticatedMediaSource: async () => ({ url: "blob:test", objectUrl: false }),
    v3State: { projectDetailProjectId: "project_1", projectDetailEpoch: 1 },
    v3ProjectDetailSignal: () => undefined,
  };
  vm.runInNewContext(imageSource, context);
  const container = {
    images: [],
    querySelectorAll(selector) { assert.equal(selector, "img"); return this.images; },
    matches() { return false; },
  };
  const makeImage = () => ({
    dataset: {},
    loading: "lazy",
    isConnected: true,
    classList: { add() {}, remove() {} },
    removeAttribute() { this.src = ""; },
  });
  for (let render = 0; render < 100; render += 1) {
    container.images = Array.from({ length: 24 }, () => makeImage());
    for (const image of container.images) {
      context.bindV3ImageWithFallback(image, ["/api/v3/media/deferred"], { detailBound: true });
    }
    assert.equal(context.deferredCount(), 24);
    context.releaseV3ImageBindingsWithin(container);
    container.images = [];
    assert.equal(context.deferredCount(), 0);
  }
  assert.equal(observers[0].observed.size, 0);
});

test("V3 loads all images from the current delivery without waiting for scrolling", () => {
  const start = source.indexOf("function renderV3ProjectOutputBoard()");
  const end = source.indexOf("\nfunction ", start + 1);
  const cards = [];
  const board = { classList: { toggle() {} }, appendChild: (card) => cards.push(card) };
  const context = {
    els: { v3ProjectOutputBoard: board },
    v3State: { currentProject: { project_id: "project_1" }, currentJob: { job_id: "job_now" } },
    document: { createElement: () => ({ querySelector: () => null }) },
    v3AllProjectImageItems: () => [
      { output_id: "newer", job_id: "job_now" },
      { output_id: "older", metadata: { job_id: "job_now" } },
      { output_id: "just-returned", _v3Source: "current_job" },
      { output_id: "restored", related_job_id: "job_now" },
      { output_id: "history", job_id: "job_then" },
    ],
    v3StoredProjectReviewOutputItems: () => [],
    v3OutputImageCandidates: () => [],
    v3IsOutputItemSelected: () => false,
    v3ProjectOutputReason: () => "",
    v3ProjectOutputReviewNotice: () => "",
    v3OutputDownloadUrl: () => "",
    v3OutputFullImageUrl: () => "",
    v3OutputPreviewImageUrl: () => "",
    generatedImageSourceText: () => "RenderBridge",
    releaseV3ImageBindingsWithin() {},
    escapeHtml: (value) => value,
  };
  vm.runInNewContext(source.slice(start, end), context);
  context.renderV3ProjectOutputBoard();
  assert.deepEqual(cards.map((card) => card.innerHTML.match(/loading="([^"]+)"/)[1]), ["eager", "eager", "eager", "eager", "lazy"]);
});

test("V3 does not attach a late image response after its card has been removed", async () => {
  const start = source.indexOf("const v3DeferredImageLoads = new Map();");
  const end = source.indexOf("function bindProgressiveLightboxImage", start);
  const revoked = [];
  let finishRead;
  const context = {
    AbortController,
    URL: { revokeObjectURL: (url) => revoked.push(url) },
    uniqueNonEmpty: (items) => items,
    mediaUrlNeedsAuthenticatedFetch: () => true,
    releaseImageObjectUrl() {},
    v3State: {},
    v3ProjectDetailSignal: () => undefined,
    resolveAuthenticatedMediaSource: () => new Promise((resolve) => { finishRead = resolve; }),
  };
  vm.runInNewContext(source.slice(start, end), context);
  const image = {
    dataset: {}, loading: "eager", src: "",
    classList: { add() {}, remove() {} },
    removeAttribute() { this.src = ""; },
  };
  context.bindV3ImageWithFallback(image, ["/api/v3/media/ready/thumbnail"], { detailBound: true });
  context.releaseV3ImageBindingsWithin({ querySelectorAll: () => [image] });
  finishRead({ url: "blob:old-image", objectUrl: true });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(image.src, "");
  assert.deepEqual(revoked, ["blob:old-image"]);
});

test("output projection retry commits a signature only after successful refresh", async () => {
  const recoverySource = extractV3RecoveryUnit();
  let now = 0;
  let jobReads = 0;
  let outputReads = 0;
  const running = {
    status: "generating",
    metadata: {},
    candidates: [{ output_id: "out_1" }],
    asset_series: [],
  };
  const terminal = { ...running, status: "generated" };
  const context = {
    v3RecoveryMaxAttempts: 4,
    v3State: {},
    v3ApiBase: "/api/v3",
    Date: { now: () => now },
    v3Delay: async () => { now += 3000; },
    readWithTimeout: (read, path, { signal } = {}) => read(path, { signal }),
    request: async () => {
      jobReads += 1;
      return jobReads <= 3 ? running : terminal;
    },
    v3JobOutputProjectionSignature: (job) => JSON.stringify((job.candidates || []).map((item) => item.output_id)),
    v3JobHasTerminalOutcome: (job) => job.status === "generated",
    v3JobHasExpectedVisibleImages: () => false,
    v3JobHasRecoverablePartialDelivery: () => false,
    v3GenerationSessionOwns: () => true,
    v3SettleEcommerceTerminalReceipt: () => {},
    renderV3Job: () => {},
    refreshV3CurrentProject: async () => { throw new Error("recovery must not refresh terminal projections"); },
    loadV3ProjectTimeline: async () => {},
    loadV3ProjectOutputs: async (options) => {
      assert.equal(options.throwOnError, true);
      assert.equal(options.preserveOnError, true);
      outputReads += 1;
      if (outputReads === 1) throw new Error("temporary output request failure");
      return [];
    },
    setV3Progress: () => {},
    v3JobProviderRetryActive: () => false,
    v3JobAwaitingFinalDelivery: () => false,
    v3RecoveryAttemptLimitForServerWatchdog: () => 0,
    v3RecoveredJobFromProjectOutputs: () => null,
    v3ProviderFailureUserMessage: () => "failed",
    clearV3RecoverPolling: () => {},
    renderV3ProjectDetail: () => {},
  };
  vm.runInNewContext(recoverySource, context);
  const result = await context.recoverV3GeneratedJob("project_1", "job_1", new Error("pending"));
  assert.equal(result.status, "generated");
  assert.equal(outputReads, 2);
});

test("unchanged successful output projection is read once across running polls", async () => {
  const recoverySource = extractV3RecoveryUnit();
  let now = 0;
  let jobReads = 0;
  let outputReads = 0;
  const running = {
    status: "generating",
    metadata: {},
    candidates: [{ output_id: "out_1" }],
    asset_series: [],
  };
  const context = {
    v3RecoveryMaxAttempts: 8,
    v3State: {},
    v3ApiBase: "/api/v3",
    Date: { now: () => now },
    v3Delay: async () => { now += 3000; },
    readWithTimeout: (read, path, { signal } = {}) => read(path, { signal }),
    request: async () => {
      jobReads += 1;
      return jobReads <= 7 ? running : { ...running, status: "failed" };
    },
    v3JobOutputProjectionSignature: (job) => JSON.stringify((job.candidates || []).map((item) => item.output_id)),
    v3JobHasTerminalOutcome: (job) => job.status === "failed",
    v3JobHasExpectedVisibleImages: () => false,
    v3JobHasRecoverablePartialDelivery: () => false,
    v3GenerationSessionOwns: () => true,
    v3SettleEcommerceTerminalReceipt: () => {},
    renderV3Job: () => {},
    loadV3ProjectOutputs: async () => { outputReads += 1; return []; },
    setV3Progress: () => {},
    v3JobProviderRetryActive: () => false,
    v3JobAwaitingFinalDelivery: () => false,
    v3RecoveryAttemptLimitForServerWatchdog: () => 0,
    v3RecoveredJobFromProjectOutputs: () => null,
    v3ProviderFailureUserMessage: () => "failed",
    clearV3RecoverPolling: () => {},
    renderV3ProjectDetail: () => {},
  };
  vm.runInNewContext(recoverySource, context);
  await context.recoverV3GeneratedJob("project_1", "job_1", new Error("pending"));
  assert.equal(jobReads, 8);
  assert.equal(outputReads, 1, "a changed projection is read once while the job remains active");
});

test("output projection retries once after failure then suppresses unchanged successful reads", async () => {
  const recoverySource = extractV3RecoveryUnit();
  let now = 0;
  let jobReads = 0;
  let outputReads = 0;
  const running = {
    status: "generating",
    metadata: {},
    candidates: [{ output_id: "out_1" }],
    asset_series: [],
  };
  const context = {
    v3RecoveryMaxAttempts: 8,
    v3State: {},
    v3ApiBase: "/api/v3",
    Date: { now: () => now },
    v3Delay: async () => { now += 3000; },
    readWithTimeout: (read, path, { signal } = {}) => read(path, { signal }),
    request: async () => {
      jobReads += 1;
      return jobReads <= 7 ? running : { ...running, status: "failed" };
    },
    v3JobOutputProjectionSignature: (job) => JSON.stringify((job.candidates || []).map((item) => item.output_id)),
    v3JobHasTerminalOutcome: (job) => job.status === "failed",
    v3JobHasExpectedVisibleImages: () => false,
    v3JobHasRecoverablePartialDelivery: () => false,
    v3GenerationSessionOwns: () => true,
    v3SettleEcommerceTerminalReceipt: () => {},
    renderV3Job: () => {},
    loadV3ProjectOutputs: async () => {
      outputReads += 1;
      if (outputReads === 1) throw new Error("temporary output read failure");
      return [];
    },
    setV3Progress: () => {},
    v3JobProviderRetryActive: () => false,
    v3JobAwaitingFinalDelivery: () => false,
    v3RecoveryAttemptLimitForServerWatchdog: () => 0,
    v3RecoveredJobFromProjectOutputs: () => null,
    v3ProviderFailureUserMessage: () => "failed",
    clearV3RecoverPolling: () => {},
    renderV3ProjectDetail: () => {},
  };
  vm.runInNewContext(recoverySource, context);
  await context.recoverV3GeneratedJob("project_1", "job_1", new Error("pending"));
  assert.equal(jobReads, 8);
  assert.equal(outputReads, 2, "failed read followed by one successful retry");
});

test("V3 landing opens only a project explicitly named by the route", () => {
  const startup = extractFunction("restoreInitialModuleRoute", "\nasync function initV3Shell");
  const routeProject = extractFunction("v3ProjectIdFromRoute", "\nfunction v3ProjectUsesProfessionalWorkspace");
  const tabSwitch = extractFunction("switchTab", "\nfunction updateHeroCopy");
  for (const [search, expected] of [
    ["", ["home"]],
    ["?project_id=shared", ["shared"]],
    ["?project=legacy", ["legacy"]],
    ["?home=1&project_id=stale", ["home"]],
  ]) {
    const destinations = [];
    const context = {
      URLSearchParams,
      window: { location: { search }, sessionStorage: { removeItem() {} } },
      document: { body: { classList: { toggle() {} }, dataset: {} } },
      els: { tabs: [], panels: [] },
      activeTabName: "image",
      initialModuleRoute: () => "v3",
      initialV3ScenarioFromPath: () => "",
      pendingModuleRouteStorageKey: "pending",
      v3State: { projects: [{ project_id: "recent" }] },
      v2State: {},
      initV3Shell: async () => {},
      updateHeroCopy() {},
      renderV3HeroHistory() {},
      setV3WorkspaceMode() {},
      openV3Home: () => destinations.push("home"),
      openV3Project: (id) => destinations.push(id),
    };
    vm.runInNewContext(`${startup}\n${routeProject}\n${tabSwitch}`, context);
    context.restoreInitialModuleRoute();
    assert.deepEqual(destinations, expected);
  }
  assert.match(source, /if \(tabName === "v3"\) \{\s*event\.preventDefault\(\);\s*switchTab\("v3"\);\s*openV3Home\(/);
});

test("desktop V3 project cards can be opened during preview loading", async () => {
  const bootstrap = extractFunction("initV3Shell", "\nfunction clearV3PendingUploads");
  const click = extractFunction("handleV3ProjectClick", "\nfunction handleV3HistoryClick");
  const requested = [];
  let completePreview;
  const previews = new Promise((resolve) => { completePreview = resolve; });
  const context = {
    v3State: { view: "home", projects: [], loading: false },
    v3ApiBase: "/api/v3",
    v3ProjectFetchLimit: 24,
    v3ProjectHomePageSize: 6,
    readV3LocalProjects: () => [],
    mergeV3ProjectItems: (primary) => primary,
    waitForV3Paint: async () => {},
    readWithTimeout: (read, path, { signal } = {}) => read(path, { signal }),
    request: async () => ({ projects: [{ project_id: "picked" }] }),
    loadV3HomePreviews: () => previews,
    openV3Project: (id) => {
      requested.push(id);
      context.v3State.loading = true;
      context.v3State.view = "workspace";
    },
    setV3PageLoading: (visible) => assert.equal(visible, false, "home previews cannot cover project cards"),
  };
  for (const name of [
    "writeV3LocalProjects", "updateV3Notice", "renderV3ViewState", "renderV3ScenarioState",
    "renderV3HomeTemplateChooser", "renderV3Projects", "renderV3History", "renderV3HeroHistory",
    "renderV3ProjectDetail", "renderV3Job",
  ]) context[name] = () => {};
  const mergePage = extractFunction("mergeV3HomeProjectPage", "\nfunction appendV3ProjectItems");
  vm.runInNewContext(`${bootstrap}\n${mergePage}\n${click}`, context);
  const loading = context.initV3Shell();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(context.v3State.projects[0].project_id, "picked");
  assert.equal(context.v3State.projectsLoading, false, "home cover lookup cannot keep the list locked");
  assert.equal(context.v3State.loading, false, "list bootstrap remains independent of generation");
  const card = { dataset: { v3ProjectAction: "open_project", v3ProjectId: "picked" } };
  context.handleV3ProjectClick({
    target: { closest: () => card }, preventDefault() {}, stopPropagation() {},
  });
  assert.deepEqual(requested, ["picked"]);
  completePreview([]);
  await loading;
  assert.equal(context.v3State.loading, true, "late home preview cannot unlock project actions");
  assert.equal(context.v3State.projectsLoading, false);
});

test("a V3 home preview response cannot replace the open project's results", async () => {
  const load = extractFunction("loadV3ProjectOutputs", "\nfunction mergeV3HomePreviewItems");
  for (const failure of [false, true]) {
    const result = { output_id: "project-result" };
    const review = { output_id: "project-review" };
    const context = {
      v3State: {
        currentProject: { project_id: "opened" },
        projectOutputs: [result],
        projectReviewOutputs: [review],
        projectOutputsSurface: "full",
      },
      els: {},
      v3ApiBase: "/api/v3",
      v3HomePreviewRequestTimeoutMs: 4000,
      v3RequestWithTimeout: async (url) => {
        assert.match(url, /surface=home_preview&project_ids=listed/);
        assert.doesNotMatch(url, /[?&]project_id=/);
        if (failure) throw new Error("preview unavailable");
        return { items: [], review_items: [{ output_id: "home-review" }] };
      },
      v3ProjectDetailRequestIsCurrent: () => true,
      v3HistoryModalRequestIsCurrent: () => true,
      v3ProjectDetailSignal: () => undefined,
      friendlyError: (error) => error.message,
      syncV3ProjectOutputsFromList: () => assert.fail("home preview cannot populate project detail"),
    };
    for (const name of [
      "syncV3HomeProjectProjection", "markV3HomePreviewStale", "renderV3Projects", "renderV3History",
      "renderV3HeroHistory", "renderV3ProjectOutputBoard", "renderV3ProjectSnapshot",
      "renderV3StepCards", "renderV3ProjectNextActions",
    ]) context[name] = () => {};
    vm.runInNewContext(load, context);
    await context.loadV3ProjectOutputs({
      surface: "home_preview", projectIds: ["listed"], force: true, silent: true,
      throwOnError: !failure,
    });
    assert.deepEqual(context.v3State.projectOutputs, [result]);
    assert.deepEqual(context.v3State.projectReviewOutputs, [review]);
    assert.equal(context.v3State.projectOutputsSurface, "full");
  }
});

test("returning home releases an opening project and permits a later project after stale success or abort", async () => {
  const invalidate = extractFunction("invalidateV3ProjectDetail", "\nfunction v3ProjectDetailIsCurrent");
  const isCurrent = extractFunction("v3ProjectDetailIsCurrent", "\nfunction v3ProjectDetailRequestIsCurrent");
  const requestIsCurrent = extractFunction("v3ProjectDetailRequestIsCurrent", "\nfunction v3ProjectDetailSignal");
  const home = extractFunction("openV3Home", "\nfunction openV3ScenarioWorkspace");
  const openProject = extractFunction("openV3Project", "\nasync function syncV3ProjectDetailInBackground");

  for (const oldOutcome of ["late_success", "abort_error"]) {
    const pendingA = [];
    const overlay = { hidden: true };
    const context = {
      AbortController,
      Promise,
      encodeURIComponent,
      v3ApiBase: "/api/v3",
      v3State: {
        projectDetailEpoch: 7,
        projectDetailProjectId: "",
        projectDetailAbortController: null,
        currentProject: null,
        currentJob: null,
        projectsLoaded: true,
        projectsLoading: false,
        loading: false,
        templates: [],
      },
      els: { v3WorkspaceView: { dataset: {} }, v3PromptInput: { value: "" } },
      window: { setTimeout: () => {}, scrollTo: () => {} },
      closeV3ProjectSubpage: () => {},
      syncV3WorkspaceRoute: () => {},
      renderV3ViewState: () => {},
      renderV3ScenarioState: () => {},
      renderV3HomeTemplateChooser: () => {},
      renderV3Projects: () => {},
      renderV3History: () => {},
      v3ProjectImageGroups: () => [],
      renderV3ProjectDetail: () => {},
      renderV3ProjectOpeningState: () => {},
      renderV3Job: () => {},
      clearV3PendingUploads: () => {},
      setV3PageLoading: (visible) => { overlay.hidden = !visible; },
      setV3Busy: (busy) => { context.v3State.loading = Boolean(busy); },
      releaseV3ScrollLockIfNoModal: () => {},
      updateV3Notice: () => {},
      v3GenerationSessionOwns: () => true,
      v3ProjectWithResponsePreferences: (project) => project,
      applyV3GenerationPreferences: () => {},
      setV3WorkspaceMode: () => {},
      v3ProjectUsesProfessionalWorkspace: () => false,
      closeV3VisualAssetBindingDialog: () => {},
      closeV3VisualAssetLibraryDialog: () => {},
      syncV3ProjectOutputsFromPayload: () => {},
      syncV3ProjectOutputsFromList: () => {},
      v3ProjectTemplateId: (project) => project.primary_template_id,
      saveV3ProjectSnapshot: () => {},
      openV3ScenarioWorkspace: () => {},
      v3ScenarioForTemplate: () => "general_creative",
      waitForV3FirstProjectPreviewImage: async () => true,
      syncV3ProjectDetailInBackground: () => {},
      v3RequestWithTimeout: (path, _timeoutMs, signal) => {
        if (path.includes("project_id=A") || path.includes("projects/A?")) {
          return new Promise((resolve, reject) => pendingA.push({ resolve, reject, signal }));
        }
        if (path.includes("projects/B?")) {
          return Promise.resolve({ project: { project_id: "B", primary_template_id: "general_template" } });
        }
        return Promise.resolve({ items: [] });
      },
    };
    vm.runInNewContext(`${invalidate}\n${isCurrent}\n${requestIsCurrent}\n${home}\n${openProject}`, context);

    const openingA = context.openV3Project("A");
    assert.equal(pendingA.length, 1);
    assert.equal(context.v3State.projectOpening, true);
    assert.equal(context.v3State.loading, true);
    assert.equal(overlay.hidden, false);
    const controllerA = context.v3State.projectDetailAbortController;

    context.openV3Home();
    assert.equal(controllerA.signal.aborted, true);
    assert.equal(context.v3State.projectDetailEpoch, 9);
    assert.equal(context.v3State.projectDetailProjectId, "");
    assert.equal(context.v3State.currentProject, null);

    for (const request of pendingA) {
      if (oldOutcome === "late_success") {
        request.resolve({ project: { project_id: "A", primary_template_id: "general_template" } });
      } else {
        request.reject(Object.assign(new Error("cancelled"), { name: "AbortError" }));
      }
    }
    await openingA;

    assert.equal(context.v3State.view, "home");
    assert.equal(context.v3State.projectOpening, false);
    assert.equal(context.v3State.loading, false);
    assert.equal(overlay.hidden, true);
    assert.equal(Object.hasOwn(context.els.v3WorkspaceView.dataset, "v3Opening"), false);

    await context.openV3Project("B");
    assert.equal(context.v3State.currentProject.project_id, "B");
    assert.equal(context.v3State.view, "workspace");
    assert.equal(context.v3State.projectOpening, false);
    assert.equal(overlay.hidden, true);
  }
});

test("generation completion renders before one scoped gallery read", () => {
  const completion = extractFunction("completeV3GeneratedJob", "\nasync function runV3GenerationWithRecovery");
  const recovery = extractFunction("recoverV3GeneratedJob", "\nfunction v3JobAwaitingFinalDelivery");
  assert.doesNotMatch(completion, /refreshV3CurrentProject\(/);
  assert.equal((completion.match(/loadV3ProjectOutputs\(/g) || []).length, 1);
  assert.match(completion, /renderV3Job\(generated\);\s*await loadV3ProjectOutputs\(/);
  assert.match(completion, /preserveOnError:\s*true/);
  assert.doesNotMatch(recovery, /refreshV3CurrentProject\(/);
  assert.match(recovery, /if \(!followToTerminal && outputProjectionChanged\)/);
});

test("gallery media prefers a thumbnail even when the preview is stored on the outer row", () => {
  const desktop = extractFunction("v3OutputImageCandidates", "\nfunction v3OutputDownloadUrl");
  const context = { uniqueNonEmpty: (items) => [...new Set(items.filter(Boolean))], v3MediaUrl: (value) => value };
  vm.runInNewContext(desktop, context);
  const preview = "/api/v3/creative-agent/outputs/current/preview";
  const thumbnail = "/api/v3/creative-agent/outputs/current/thumbnail";
  assert.deepEqual([...context.v3OutputImageCandidates({ preview_url: preview, metadata: { thumbnail_url: thumbnail } })], [thumbnail, preview]);
  assert.deepEqual([...context.v3OutputImageCandidates({ preview_url: preview })], [preview]);
});
