(function () {
  const PAGE_SIZE = 24;
  const SEARCH_IMAGE_EDGE = 512;

  // Browser content filters can mistake a catalog category in the path for
  // an ad request. Encode only the local thumbnail key at the transport edge.
  // The catalog, selected case, cache version and original asset URL stay intact.
  globalThis.v2ThumbnailTransportUrl = (url) => {
    const origin = globalThis.location.origin;
    const prefix = url.startsWith(origin + "/") ? origin : "";
    const match = /^(\/api\/v2\/case-thumbnails\/(?:grid|preview)\/)images\/([A-Za-z0-9_-]{1,255}\/[A-Za-z0-9_.-]{1,250}\.(?:jpe?g|png|webp))([?#].*)?$/i.exec(url.slice(prefix.length));
    if (!match) return url;
    const key = btoa(match[2]).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    return prefix + match[1] + "id/" + key + (match[3] || "");
  };

  // Only list-size derivatives opt in. The URL used to select the original
  // template (and the bytes submitted for image search) stay unchanged.
  globalThis.isV2CardGrid = (url) => {
    const path = String(url).split(/[?#]/, 1)[0];
    return /\/api\/v2\/(?:case-thumbnails\/grid\/(?:images\/[^/]+\/[^/]+|id\/[A-Za-z0-9_-]{10,682})|structured-templates\/media\/[0-9a-f]{16}\/[1-9]\d*\/(?:sample-)?grid)$/.test(path);
  };

  // Only these read-only requests are replayable. In particular, never infer
  // safety from a network error, an HTTP status, or the presence of a body.
  globalThis.isV2CatalogQuery = (url, method) => {
    const path = String(url).split(/[?#]/, 1)[0];
    return (method === "POST" && /\/api\/v2\/prompt-cases\/search$/.test(path))
      || (method === "GET" && /\/api\/v2\/(?:templates\/(?:index|page)|structured-templates(?:\/references)?)$/.test(path));
  };

  const interruptedRead = error => !error?.status &&
    ["TimeoutError", "TypeError", "NetworkError"].includes(error?.name);

  // Back off only while there is a live consumer. Going online can wake a
  // pending read early. A hidden tab or an offline browser must not poll.
  function waitForCatalogRetry(signal, round) {
    return new Promise(resolve => {
      const wake = () => {
        if (!signal.aborted && (document.hidden || navigator.onLine === false)) return;
        clearTimeout(timer);
        signal.removeEventListener("abort", wake);
        globalThis.removeEventListener("online", wake);
        document.removeEventListener("visibilitychange", wake);
        resolve();
      };
      const timer = setTimeout(wake, Math.min(60000, 1000 * 2 ** Math.min(round, 6)));
      signal.addEventListener("abort", wake, { once: true });
      globalThis.addEventListener("online", wake);
      document.addEventListener("visibilitychange", wake);
      if (signal.aborted) wake();
    });
  }

  globalThis.fetchV2CatalogRead = async (url, init = {}, current = () => true, recovering = false, mayRetry = () => true) => {
    const method = init.method || "GET";
    const grid = method === "GET" && globalThis.isV2CardGrid(url);
    if (!grid && !globalThis.isV2CatalogQuery(url, method)) return fetch(url, init);
    const request = method === "POST" ? { ...init, priority: "high" } : init;

    const started = performance.now();
    const check = () => {
      if (init.signal?.aborted || !current()) throw new DOMException("Read cancelled", "AbortError");
    };
    check();
    const fresh = { ...request, cache: "no-store" };
    // A deferred grid already used both fast attempts. Allow one slower read
    // per wakeup, still inside the media queue's 30 s deadline.
    if (grid && recovering) return catalogAttempt(url, fresh, check, true, 2);
    try {
      return await catalogAttempt(url, request, check, grid, 0);
    } catch (error) {
      check();
      if (!interruptedRead(error) || !mayRetry()) throw error;
      // Let a disconnected device regain connectivity without holding a slot
      // indefinitely. An obsolete query must release its slot immediately.
      await new Promise(resolve => {
        const wake = () => {
          clearTimeout(timer);
          init.signal?.removeEventListener("abort", wake);
          globalThis.removeEventListener("online", wake);
          resolve();
        };
        // Allow a Wi-Fi / cellular handoff, keeping both attempts together
        // inside the existing 18 s workbench / 20 s catalog deadlines.
        const budget = Math.max(0, 8000 - (performance.now() - started));
        const timer = setTimeout(wake, navigator.onLine === false ? budget : 100);
        globalThis.addEventListener("online", wake);
        init.signal?.addEventListener("abort", wake);
      });
      if (!mayRetry()) throw error;
    }
    // If a bundled response stalls, retry the very same search without the
    // optional image. Its independent grid read can then recover on its own.
    if (method === "POST" && request.headers) {
      const headers = new Headers(request.headers);
      if (headers.has("X-Alchemy-Search-Card")) {
        headers.delete("X-Alchemy-Search-Card");
        fresh.headers = headers;
      }
    }
    // A search controller owns one immutable request until the user replaces
    // it. Grids must leave the shared download slot before any longer wait.
    for (let attempt = 1; ; attempt++) {
      check();
      try {
        return await catalogAttempt(url, fresh, check, grid, attempt);
      } catch (error) {
        check();
        if (method !== "POST" || !init.signal || !interruptedRead(error) || error.invalidPayload) throw error;
        await waitForCatalogRetry(init.signal, attempt - 1);
      }
    }
  };

  async function catalogAttempt(url, init, check, grid, attempt) {
    const controller = new AbortController();
    const { signal } = controller;
    // Older WebViews abort fetch but discard AbortSignal.reason. Keep the
    // first cause here even when the underlying stream rejects with AbortError.
    let stopReason;
    const stop = reason => {
      if (signal.aborted) return;
      stopReason = reason;
      controller.abort(reason);
    };
    const cancel = () => stop(new DOMException("Read cancelled", "AbortError"));
    const timeout = () => stop(new DOMException("Catalog read timed out", "TimeoutError"));
    const offline = () => stop(new TypeError("Connection interrupted"));
    const recovering = attempt > 1;
    const deadline = setTimeout(timeout, recovering ? 24000 : attempt ? 9500 : 6500);
    const idleMs = recovering ? 10000 : 3000;
    let idle, reader, response;
    const arm = ms => {
      clearTimeout(idle);
      idle = setTimeout(timeout, ms);
    };
    init.signal?.addEventListener("abort", cancel);
    globalThis.addEventListener("offline", offline);
    const stopped = new Promise((_, reject) => signal.addEventListener("abort", () => {
      reject(stopReason);
      reader?.cancel().catch(() => {});
    }, { once: true }));
    try {
      arm(recovering ? 20000 : attempt ? 7000 : grid ? 3000 : 4000);
      response = await Promise.race([fetch(url, { ...init, signal }), stopped]);
      check();
      // Fetch resolves on headers. Keep the idle watchdog until the final
      // byte, including on HTTP 200, with a separate limit on trickle traffic.
      if (!response.body?.getReader) return response;
      reader = response.body.getReader();
      const chunks = [];
      arm(idleMs);
      while (true) {
        const { value, done } = await Promise.race([reader.read(), stopped]);
        if (done) break;
        if (value.byteLength) {
          chunks.push(value);
          arm(idleMs);
        }
      }
      check();
      const blob = new Blob(chunks, { type: response.headers.get("Content-Type") || "" });
      if (response.ok) {
        const length = Number(response.headers.get("Content-Length"));
        if (!blob.size || (length > 0 && !response.headers.has("Content-Encoding") && length !== blob.size)) {
          throw new TypeError("Incomplete catalog response");
        }
        if (!grid) {
          // A connection closed without Content-Length can leave partial JSON.
          const text = await blob.text();
          check();
          let data;
          try { data = JSON.parse(text); } catch {
            throw Object.assign(new TypeError("Incomplete catalog JSON"), { invalidPayload: true });
          }
          return { ok: true, status: response.status, headers: response.headers, json: async () => data };
        }
      }
      return new Response(blob, response);
    } catch (error) {
      const reason = signal.aborted ? stopReason : error;
      cancel();
      check();
      // Even an interrupted error body must not replay an HTTP rejection.
      if (response && !response.ok) return new Response(null, response);
      throw reason;
    } finally {
      clearTimeout(deadline);
      clearTimeout(idle);
      init.signal?.removeEventListener("abort", cancel);
      globalThis.removeEventListener("offline", offline);
    }
  }

  function searchFailure(error) {
    if (error?.status === 401 || error?.status === 403) return "没有搜索权限，请检查登录状态或密钥。";
    if (error?.status === 429) return "搜索请求过多，请稍后重试。";
    if (error?.name === "TimeoutError" || error?.readFailure === "timeout") return "搜索超时，请重试。";
    if (error?.readFailure === "incomplete_response" || error?.readFailure === "connection_interrupted"
        || error?.readFailure === "connection_failed" || error?.name === "TypeError") return "搜索连接中断，请重试。";
    return "搜索失败，请重试。";
  }

  async function plainSearchJpeg(photo) {
    if (photo.type !== "image/jpeg" || photo.size > 512 * 1024 || !photo.arrayBuffer) return null;
    const bytes = new Uint8Array(await photo.arrayBuffer());
    let raw = "";
    for (let i = 0; i < bytes.length; i += 8192) {
      raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
    }
    // The browser has already decoded the image. Only keep an ordinary JPEG
    // stream, optionally prefixed by the fixed-size, thumbnail-free JFIF header.
    // EXIF (including orientation/GPS), ICC, comments, extra images and trailers
    // must still go through the canvas so we send only the displayed pixels.
    if (!raw.startsWith("\xff\xd8") || !raw.endsWith("\xff\xd9")) return null;
    const stream = raw.slice(2, -2).replace(/^\xff\xe0\x00\x10JFIF\x00[\s\S]{7}\x00\x00/, "");
    if (/\xff(?![\x00\xc0-\xc2\xc4\xd0-\xd7\xda\xdb\xdd])/.test(stream)) return null;
    return btoa(raw);
  }

  async function searchImageBase64(photo) {
    if (photo.size > 20 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(photo.type)) throw Error();
    const bitmap = await createImageBitmap(photo);
    try {
      const scale = Math.min(1, SEARCH_IMAGE_EDGE / Math.max(bitmap.width, bitmap.height));
      if (scale === 1) {
        const jpeg = await plainSearchJpeg(photo);
        if (jpeg) return jpeg;
      }
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL("image/jpeg", .9).split(",")[1];
    } finally { bitmap.close(); }
  }

  function element(tag, className, text = "") {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = text;
    return node;
  }

  function button(label, className, action) {
    const node = element("button", className, label);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }

  function markV2CasePreview(button, title) {
    button.classList.add("sv2-preview-trigger");
    button.setAttribute("aria-label", `放大预览 ${title}`);
    button.setAttribute("aria-haspopup", "dialog");
  }

  function makeV2GalleryCard(preview, title, choice) {
    const card = element("article", "v2-gallery-card");
    preview.classList.add("v2-gallery-preview");
    const caption = element("div", "v2-gallery-caption");
    const label = element("h4", "v2-gallery-title", title);
    label.title = title;
    caption.append(label, choice);
    card.append(preview, caption);
    return card;
  }

  function syncV2GalleryChoice(choice, title, selected, canClear = false) {
    if (!choice.classList.contains("v2-gallery-select")) {
      choice.classList.add("v2-gallery-select");
      choice.replaceChildren(element("span", "v2-gallery-choice-label"));
    }
    const action = selected ? (canClear ? "取消选用" : "已选用") : "选用";
    choice.firstElementChild.textContent = selected ? "已选用" : "选用";
    choice.disabled = selected && !canClear;
    choice.setAttribute("aria-pressed", String(selected));
    choice.setAttribute("aria-label", action + " " + title);
    choice.title = action;
  }

  function openV2LibraryPreview({ title, visual, purpose, actions }) {
    const dialog = element("dialog", "sv2-dialog");
    const heading = element("h2", "", title);
    heading.id = "sv2-preview-title";
    const close = button("关闭", "sv2-control", () => dialog.close());
    close.autofocus = true;
    const header = element("header", "sv2-dialog-head");
    header.append(heading, close);
    dialog.append(header, visual);
    if (purpose) dialog.append(element("p", "sv2-dialog-note", purpose));
    if (actions) dialog.append(actions(dialog));
    dialog.setAttribute("aria-labelledby", heading.id);
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape") event.stopPropagation();
    });
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
  }

  function mountV2StructuredLibrary(root, {
    load, loadReferences, searchPage, resolveMedia, select, getSelected, onLegacy, onLeaveLegacy, openSource, onSearchDemand,
    // Web and H5 use the same versioned URLs as the ordinary catalog. The
    // local MCP reader accepts only unqualified, allowlisted asset paths.
    thumbnailEndpoint = (asset, variant) => "/api/v2/case-thumbnails/" + variant + "/" + asset,
    mediaEpoch = () => 0,
    thumbnailConcurrency = 2,
  }) {
    if (!root) return null;
    const tabs = root.querySelector("[data-v2-library-tabs]");
    const legacy = root.querySelector("[data-v2-legacy-library]");
    const structured = root.querySelector("[data-v2-structured-library]");
    const explore = element("div", "sv2-discovery");
    structured.after(explore);
    const legacyCount = root.querySelector("[data-v2-legacy-count]");
    let available = true;
    let active = "legacy";
    let limit = PAGE_SIZE;
    let catalog;
    let entries = [];
    let byId;
    let searchState = null;
    let searchTimer;
    let catalogRequest;
    let catalogFailed = false;
    let references;
    let referencesRequest;
    let gallery = new AbortController();
    // One viewport and dispatch budget across the catalog, structured templates and search.
    // Keep a slot occupied until the transport settles: a panel read cannot be recalled.
    const thumbnails = new Map();
    // Only a new, authorized result can request a cached tile. Keep decoded
    // bytes local to this library, never a DOM node or a revocable object URL.
    const recentTiles = new Map();
    const tileLifetime = 60_000;
    const hintLimit = 32;
    const tileMaxBytes = 128 * 1024;
    const tileBudget = 32 * tileMaxBytes;

    function liveTile(path, epoch) {
      const hit = recentTiles.get(path);
      if (hit && (hit.epoch !== epoch || performance.now() >= hit.expires)) {
        recentTiles.delete(path);
        return null;
      }
      return hit;
    }

    function reuseTile(path, epoch) {
      const hit = liveTile(path, epoch);
      if (!hit) return null;
      recentTiles.delete(path);
      recentTiles.set(path, hit);
      return hit.blob
        ? { url: URL.createObjectURL(hit.blob), objectUrl: true }
        : { url: hit.data, objectUrl: false };
    }

    function rememberTile(path, epoch, source, caseId) {
      const value = { epoch, caseId, expires: performance.now() + tileLifetime };
      if (source.blob instanceof Blob && source.blob.size <= tileMaxBytes) {
        value.blob = source.blob;
      } else if (!source.objectUrl && source.url.length <= tileMaxBytes * 4 / 3 &&
                 /^data:image\/(?:webp|jpeg|png);base64,/.test(source.url)) {
        value.data = source.url;
      } else return;
      // Preserve the 4 MiB payload budget, but don't evict small adjacent
      // cards just because the wire hint list is full. Bound tiny entries too.
      value.bytes = value.blob ? value.blob.size : value.data.length;
      recentTiles.delete(path);
      let remaining = tileBudget - value.bytes;
      for (const tile of recentTiles.values()) remaining -= tile.bytes;
      while (recentTiles.size >= 128 || remaining < 0) {
        const oldest = recentTiles.keys().next().value;
        remaining += recentTiles.get(oldest).bytes;
        recentTiles.delete(oldest);
      }
      recentTiles.set(path, value);
    }

    function cardHeaders() {
      const epoch = mediaEpoch();
      const ids = new Set();
      const include = id => {
        if (!/^case_[A-Za-z0-9_-]{1,123}$/.test(id)) return;
        ids.delete(id);
        ids.add(id);
      };
      for (const path of recentTiles.keys()) include(liveTile(path, epoch)?.caseId);
      // An adjacent card can become the new lead. Don't send its bytes a
      // second time inside the search response while its grid GET is live.
      for (const task of finishing.values()) {
        if (task.gridRead.epoch === epoch && !task.controller.signal.aborted) include(task.caseId);
      }
      return { "X-Alchemy-Search-Card": ["card-v1", ...[...ids].slice(-hintLimit)].join(",") };
    }

    let loadingThumbnails = 0;
    // Measure the opportunity to choose "similar" from the visible lead.
    // Only user browsing, not scrollIntoView or layout shifts, ends it early.
    const leadGraceMs = 220;
    let settlingLead = null;
    let refillTimer;
    let refillFrame;
    const finishing = new Map();

    function cancelLeadWindow() {
      cancelAnimationFrame(refillFrame);
      clearTimeout(refillTimer);
      document.removeEventListener("wheel", finishLeadWindow, true);
      document.removeEventListener("touchmove", finishLeadWindow, true);
      settlingLead = null;
    }

    function finishLeadWindow() {
      cancelLeadWindow();
      pumpThumbnails();
    }

    function allowFollowUp(target) {
      cancelLeadWindow();
      settlingLead = target;
      // On slow visual searches give the next user action up to one observed
      // round trip before starting speculative reads. Scrolling always wins.
      const delay = active === "all" && current?.reference
        ? Math.min(600, Math.max(leadGraceMs, current.elapsed)) : leadGraceMs;
      document.addEventListener("wheel", finishLeadWindow, { capture: true, passive: true });
      document.addEventListener("touchmove", finishLeadWindow, { capture: true, passive: true });
      refillFrame = requestAnimationFrame(() => {
        refillTimer = setTimeout(finishLeadWindow, delay);
      });
    }

    function stopFinishing() {
      for (const task of finishing.values()) task.controller.abort();
    }

    let waitingForIndex = false;
    let legacyLoading = null;
    const thumbnailObserver = typeof IntersectionObserver === "function" ? new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        const task = thumbnails.get(target);
        if (task) task.visible = isIntersecting;
      }
      pumpThumbnails();
    }) : null;

    function observeThumbnail(target, image, path, options = {}) {
      // Until the first observation, don't hand the search slot back to history.
      thumbnails.set(target, { image, path, ...options, visible: thumbnailObserver ? undefined : true });
      if (thumbnailObserver) thumbnailObserver.observe(target);
      else queueMicrotask(pumpThumbnails);
    }

    function clearThumbnails(container, replacing = false) {
      if (settlingLead && container.contains(settlingLead)) cancelLeadWindow();
      const decoding = new Set();
      for (const [target, task] of thumbnails) {
        if (!container.contains(target)) continue;
        thumbnails.delete(target);
        thumbnailObserver?.unobserve(target);
        // Let an already dispatched adjacent grid finish while the new search
        // travels. It still occupies its original slot and cannot start retries.
        const read = task.gridRead;
        if (replacing && read?.started() && read.epoch === mediaEpoch() &&
            !task.controller.signal.aborted && !finishing.has(read.path)) {
          read.detached = true;
          finishing.set(read.path, task);
          // The object URL must survive until decode() settles. The task's
          // finally block releases it even if the old card has been removed.
          decoding.add(task.image);
        } else task.controller?.abort();
        task.backoff?.abort();
      }
      for (const image of container.querySelectorAll("[data-gallery-object]")) {
        if (!decoding.has(image)) releasePhoto(image);
      }
    }

    function requestThumbnailIndex() {
      if (waitingForIndex) return;
      waitingForIndex = true;
      void ensureReferences().catch(() => {
        // Fail just this visible batch. A later search or scroll can retry the index.
        for (const task of thumbnails.values()) {
          if (task.visible && typeof task.path === "function") task.indexFailed = true;
        }
      }).finally(() => {
        waitingForIndex = false;
        pumpThumbnails();
      });
    }

    function pumpThumbnails() {
      const visible = [];
      let demand = (active === "all" && (current?.reading || current?.loading))
        || (active === "structured" && searchState?.loading)
        || (active === "legacy" && legacyLoading === "search");
      let waitingForLead = Boolean(demand);
      let loadingLead = false;
      for (const [target, task] of thumbnails) {
        if (task.backoff) continue;
        const eligible = available && target.isConnected && !target.closest("[hidden]")
          && !(legacyLoading && legacy.contains(target));
        if (eligible && task.visible !== false && task.searchTile) {
          demand = true;
          if (task.searchLead && !task.controller) waitingForLead = true;
          if (task.searchLead && !task.round && task.controller && !task.controller.signal.aborted) loadingLead = true;
        }
        if (!eligible || !task.visible) {
          task.controller?.abort();
        } else if (!task.controller) visible.push(target);
      }
      const reserve = available && Boolean(demand) && !root.closest("[hidden]");
      onSearchDemand?.(reserve, reserve && waitingForLead);
      visible.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);
      for (const target of visible) {
        const task = thumbnails.get(target);
        const path = typeof task.path === "function" ? references && task.path(references) : task.path;
        if (finishing.has(path) && !task.inline) continue;
        if (loadingThumbnails >= thumbnailConcurrency) {
          if (!task.searchLead || !finishing.size) continue;
          // An attached or cached lead can decode without a network slot.
          if (!task.inline && !liveTile(path, mediaEpoch())) continue;
        }
        // Don't split the first image's bandwidth with later results. Decode,
        // failure, scrolling out, or cancellation all repump the queue.
        if (task.searchTile && !task.searchLead && (loadingLead ||
            (settlingLead?.isConnected && !settlingLead.closest("[hidden]") &&
             !liveTile(path, mediaEpoch())))) continue;
        // Visibility notifications and legacy directory reads can settle out of order.
        // Reserve locally too, so a queued tile cannot prevent the lead from dispatching.
        if (waitingForLead && !task.searchLead && loadingThumbnails === thumbnailConcurrency - 1) continue;
        if (typeof task.path === "function" && !references && !task.indexFailed) {
          requestThumbnailIndex();
          continue;
        }
        void fetchThumbnail(target, task);
        // resolveMedia has now enqueued the lead with its own priority.
        if (task.searchLead) {
          if (!task.round) loadingLead = true;
          waitingForLead = false;
          if (reserve) onSearchDemand?.(true, false);
        }
      }
    }

    async function fetchThumbnail(target, task) {
      task.controller = new AbortController();
      const { signal } = task.controller;
      const started = performance.now();
      loadingThumbnails += 1;
      try {
        let interrupted = task.indexFailed;
        let recoverable = false;
        const epoch = mediaEpoch();
        const path = typeof task.path === "function" ? references && task.path(references) : task.path;
        if (onSearchDemand && task.searchTile && task.caseId && !task.searchLead && !task.round &&
            globalThis.isV2CardGrid(path) && !liveTile(path, epoch)) {
          // Direct adapters dispatch immediately. Queued adapters report when
          // the transfer really starts, so abandoned queue entries can leave.
          task.gridRead = { path, epoch, started: () => true, detached: false };
        }
        const options = {
          signal, shouldContinue: task.shouldContinue, searchLead: task.searchLead, searchTile: task.searchTile,
          recovering: Boolean(task.round), caseId: task.caseId, gridRead: task.gridRead,
          onFailure: error => {
            interrupted = globalThis.isV2CardGrid(path) && ![404, 410].includes(error.status);
            recoverable = interrupted && interruptedRead(error);
          },
        };
        // Decode only after the normal viewport and owner checks. A corrupt
        // attachment is a cache miss, not a failed search or a different card.
        const inline = task.inline;
        task.inline = null;
        let loaded = inline && inline.epoch === epoch && globalThis.isV2CardGrid(path) &&
          await loadPhoto(task.image, path, { ...options, onFailure: null }, inline);
        if (!loaded) loaded = await loadPhoto(task.image, path, options);
        if (!loaded && !interrupted && task.fallback && task.fallback !== path) {
          loaded = await loadPhoto(task.image, task.fallback, options);
        }
        if (signal.aborted || !target.isConnected || epoch !== mediaEpoch() || task.shouldContinue?.() === false) return;
        if (loaded && task.searchLead && onSearchDemand && (task.caseId || inline || performance.now() - started >= leadGraceMs)) {
          allowFollowUp(target);
        }
        const card = target.closest(".v2-gallery-card");
        if (!loaded && interrupted && card) {
          const resume = () => {
            task.backoff?.abort();
            // A target kept under observation while sleeping will not get
            // another first intersection event unless it is detached first.
            if (thumbnails.get(target) === task) {
              thumbnails.delete(target);
              thumbnailObserver?.unobserve(target);
            }
            retry.remove();
            if (!target.isConnected || epoch !== mediaEpoch() || task.shouldContinue?.() === false) return;
            observeThumbnail(target, task.image, task.path, { ...task, backoff: null, indexFailed: false });
          };
          const retry = button("重新加载", "sv2-control sv2-reload-grid", resume);
          card.append(retry);
          if (recoverable) {
            const backoff = task.backoff = new AbortController();
            const round = task.round || 0;
            task.round = round + 1;
            void waitForCatalogRetry(backoff.signal, round).then(() => {
              if (backoff.signal.aborted || thumbnails.get(target) !== task) return;
              resume();
            });
          }
        }
        task.onResult?.(Boolean(loaded));
      } finally {
        loadingThumbnails -= 1;
        if (finishing.get(task.gridRead?.path) === task) {
          finishing.delete(task.gridRead.path);
          releasePhoto(task.image);
        }
        task.gridRead = null;
        task.controller = null;
        if (!signal.aborted && !task.backoff && thumbnails.get(target) === task) {
          thumbnails.delete(target);
          thumbnailObserver?.unobserve(target);
        }
        pumpThumbnails();
      }
    }

    async function loadPhoto(image, path, { signal, preview = false, shouldContinue, searchLead = false, searchTile = false, recovering = false, caseId, gridRead, onFailure }, inline = null) {
      const epoch = mediaEpoch();
      const expired = () => signal.aborted || epoch !== mediaEpoch() || shouldContinue?.() === false ||
        (!image.isConnected && finishing.get(path)?.controller.signal !== signal);
      if (!path || expired()) return false;
      const cacheable = !preview && searchTile && globalThis.isV2CardGrid(path);
      let cached;
      try {
        cached = cacheable && reuseTile(path, epoch);
        const source = cached || inline || await resolveMedia(path, {
          signal, preview, searchLead, searchTile, recovering, gridRead: gridRead?.path === path ? gridRead : undefined,
        });
        if (expired()) {
          if (source.objectUrl) URL.revokeObjectURL(source.url);
          return false;
        }
        if (source.objectUrl) image.dataset.galleryObject = source.url;
        image.src = source.url;
        await image.decode();
        if (expired()) {
          releasePhoto(image);
          image.removeAttribute("src");
          return false;
        }
        if (cacheable && !cached) rememberTile(path, epoch, source, caseId);
        if (image.isConnected) image.hidden = false;
        return true;
      } catch (error) {
        onFailure?.(error);
        if (cached && !expired()) recentTiles.delete(path);
        releasePhoto(image);
        image.removeAttribute("src");
        return false;
      }
    }

    function releasePhoto(image) {
      if (!image.dataset.galleryObject) return;
      URL.revokeObjectURL(image.dataset.galleryObject);
      delete image.dataset.galleryObject;
    }

    const filters = element("div", "sv2-filters");
    const facet = element("select", "sv2-category");
    facet.setAttribute("aria-label", "按模板用途筛选");
    const query = element("input", "sv2-search");
    query.type = "search";
    query.placeholder = "搜索结构化模板";
    query.setAttribute("aria-label", query.placeholder);
    query.addEventListener("input", event => {
      if (!event.isComposing) startSearch(true);
    });
    query.addEventListener("compositionend", () => startSearch(true));
    query.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.isComposing) {
        event.preventDefault();
        startSearch();
      }
    });
    facet.addEventListener("change", () => startSearch());
    filters.append(facet, query);

    const status = element("p", "sv2-status");
    status.setAttribute("role", "status");
    const content = element("div", "sv2-content");
    const more = button("加载更多", "sv2-control sv2-more", () => {
      if (searchState) return void fetchPage(searchState);
      limit += PAGE_SIZE;
      render(true);
    });
    structured.append(filters, status, content, more);
    const structuredSuggestions = element("section", "sv2-related");
    const legacySuggestions = element("section", "sv2-related");
    structured.append(structuredSuggestions);
    legacy.append(legacySuggestions);

    const legacyTab = button("案例库", "sv2-tab", () => changeTab("legacy"));
    const structuredTab = button("结构化模板", "sv2-tab", () => changeTab("structured"));
    for (const [tab, source] of [[legacyTab, "EvoLinkAI"], [structuredTab, "freestylefly"]]) {
      const caption = element("small", "sv2-tab-source", source);
      caption.setAttribute("aria-hidden", "true");
      tab.setAttribute("aria-description", `来源 ${source}`);
      tab.append(caption);
    }
    const exploreTab = button("综合搜索", "sv2-tab", () => changeTab("all"));
    const tabItems = [[legacyTab, legacy, "legacy"], [structuredTab, structured, "structured"], [exploreTab, explore, "all"]];
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "V2 模板库");
    for (const [tab, panel, name] of tabItems) {
      tab.id = `v2-library-tab-${name}`;
      panel.id = `v2-library-panel-${name}`;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", panel.id);
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      tabs.append(tab);
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const index = tabItems.findIndex(item => item[0] === tab);
        const target = event.key === "Home" ? tabItems[0] : event.key === "End" ? tabItems[tabItems.length - 1]
          : tabItems[(index + (event.key === "ArrowLeft" ? -1 : 1) + tabItems.length) % tabItems.length];
        changeTab(target[2]);
        target[0].focus();
      });
    }

    function syncTabs() {
      tabs.hidden = !available;
      for (const [tab, panel, name] of tabItems) {
        const selected = name === active;
        tab.setAttribute("aria-selected", String(selected));
        tab.tabIndex = selected ? 0 : -1;
        panel.hidden = available ? !selected : name !== "legacy";
      }
      // LAB shares the workbench catalog container with V2.
      if (legacyCount) legacyCount.hidden = available && active !== "legacy";
      if (available) {
        legacy.setAttribute("role", "tabpanel");
        legacy.setAttribute("aria-labelledby", legacyTab.id);
      } else {
        legacy.removeAttribute("role");
        legacy.removeAttribute("aria-labelledby");
      }
      pumpThumbnails();
    }

    function stopSearch(forgetImage = true) {
      cancelLeadWindow();
      stopFinishing();
      if (active === "legacy") onLeaveLegacy?.();
      if (searchState?.loading) {
        clearTimeout(searchTimer);
        searchState.controller?.abort();
        // Detach late callbacks, even when an adapter ignores abort.
        searchState = { ...searchState, loading: false, failed: false, controller: null };
        render(Boolean(searchState.matches.length));
      }
      if (current?.reading || (forgetImage && current?.reference?.image_base64)) clearSearch();
      else if (current?.loading) {
        current.controller.abort();
        current = null;
        feedback.textContent = help;
      }
    }

    function changeTab(next) {
      if (active !== next) stopSearch();
      active = next;
      syncTabs();
      if (next === "structured") {
        void ensureCatalog().catch(() => {});
      } else if (next === "legacy") onLegacy?.();
    }

    function ensureCatalog() {
      if (catalog) return Promise.resolve(catalog);
      if (!catalogRequest) {
        catalogFailed = false;
        catalogRequest = load().then((data) => {
          catalog = data;
          entries = data.groups.flatMap((group) => group.cases.map((item) => ({ group, item })))
            .sort((left, right) => right.item.source_id - left.item.source_id);
          byId = new Map(entries.map(entry => [entry.item.case_id, entry]));
          facet.replaceChildren(new Option("全部用途", ""),
            ...data.groups.map((group) => new Option(group.title, group.id)));
          return data;
        }).catch((error) => {
          catalogFailed = true;
          throw error;
        }).finally(() => {
          catalogRequest = null;
          render();
        });
        render();
      }
      return catalogRequest;
    }

    function ensureReferences() {
      if (references) return Promise.resolve(references);
      if (!referencesRequest) {
        referencesRequest = loadReferences().then((data) => {
          references = new Map(data.cases.map((item) => [item.source_id, item]));
          return references;
        }).finally(() => { referencesRequest = null; });
      }
      return referencesRequest;
    }

    function structuredGrid(item) {
      const match = /^\/api\/v2\/structured-templates\/media\/[a-f0-9]{16}\/([1-9]\d*)\/(?:sample-grid|grid)$/.exec(item.preview_url || "");
      if (!match || item.case_id !== "case_structured_" + match[1]) return null;
      if (item.source_id != null && String(item.source_id) !== match[1]) return null;
      return match[0];
    }

    async function sampleFor(item) {
      const sources = await ensureReferences();
      return sources.get(item.source_id)?.media?.sample;
    }

    function sourceLink(label, url) {
      const link = element("a", "sv2-source", label);
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      if (openSource) {
        link.addEventListener("click", async (event) => {
          event.preventDefault();
          try {
            await openSource(url);
          } catch {
            link.replaceWith(element("span", "sv2-source-address", url));
          }
        });
      }
      return link;
    }

    function choose(item, dialog) {
      const selected = getSelected() === item.case_id;
      const use = button(selected ? "已选用" : "选用", "sv2-control sv2-use", async () => {
        await select(item);
        refreshSelection();
        if (getSelected() === item.case_id) dialog?.close();
      });
      use.dataset.structuredCaseId = item.case_id;
      use.setAttribute("aria-label", `${use.textContent} ${item.title}`);
      use.disabled = selected;
      return use;
    }

    function layoutActions(item, dialog) {
      const footer = element("footer", "sv2-dialog-actions");
      const fields = element("p", "sv2-replaceable");
      fields.append(element("strong", "", "可替换 "), item.replaceable.join("、"));
      footer.append(fields, sourceLink("查看原案例", item.source_url), choose(item, dialog));
      return footer;
    }

    function showCase(item) {
      const illustration = element("img", "sv2-illustration");
      illustration.alt = "";
      illustration.hidden = true;
      const thumb = element("img", "sv2-sample-thumb");
      thumb.alt = "";
      thumb.hidden = true;
      const trigger = button("", "sv2-visual", () => openPhoto(item, thumb.hidden ? illustration : thumb));
      markV2CasePreview(trigger, item.title);
      trigger.dataset.illustrationSource = item.source_id;
      trigger.dataset.illustrationState = "loading";
      trigger.append(illustration, thumb);
      const card = makeV2GalleryCard(trigger, item.title, choose(item));
      card.classList.add("sv2-card");
      addSimilar(card, item.case_id);

      const signal = gallery.signal;
      let hovered = false;
      let thumbRequest;
      let hoverTimer;
      function showThumbnail() {
        trigger.toggleAttribute("data-sample-visible", hovered && !thumb.hidden);
      }
      function loadThumbnail() {
        if (!available || active !== "structured" || !hovered || signal.aborted || !thumb.hidden || thumbRequest) return;
        const grid = structuredGrid(item);
        if (grid && !grid.endsWith("/sample-grid")) return;
        thumbRequest = (grid ? Promise.resolve({ grid_url: grid }) : sampleFor(item))
          .then((sample) => {
            if (sample?.grid_url && hovered && available && active === "structured") return loadPhoto(thumb, sample.grid_url, { signal });
          })
          .catch(() => {})
          .finally(() => {
            thumbRequest = null;
            showThumbnail();
          });
      }
      card.addEventListener("pointerenter", (event) => {
        if (event.pointerType !== "mouse" && event.pointerType !== "pen") return;
        hovered = true;
        showThumbnail();
        if (thumb.hidden && !thumbRequest) hoverTimer = setTimeout(loadThumbnail, 100);
      });
      card.addEventListener("pointerleave", () => {
        hovered = false;
        clearTimeout(hoverTimer);
        showThumbnail();
      });

      return card;
    }

    async function openPhoto(item, preview) {
      const figure = element("figure", "sv2-preview-photo");
      const image = element("img");
      image.alt = `${item.title} · 原样图`;
      image.hidden = true;
      const fallback = !preview.hidden && preview.naturalWidth > 0 ? element("img") : null;
      if (fallback) {
        fallback.alt = item.title;
        fallback.src = preview.src;
        figure.append(fallback);
      }
      const info = element("span", "sv2-image-state", "正在加载大图…");
      const caption = element("figcaption");
      figure.append(image, info, caption);
      const dialog = openV2LibraryPreview({
        title: item.title,
        visual: figure,
        purpose: item.purpose,
        actions: (dialog) => layoutActions(item, dialog),
      });
      const controller = new AbortController();
      dialog.addEventListener("close", () => {
        controller.abort();
        releasePhoto(image);
      }, { once: true });
      try {
        const sample = await sampleFor(item);
        if (controller.signal.aborted) return;
        if (!sample?.original_url || !await loadPhoto(image, sample.original_url, { signal: controller.signal, preview: true })) {
          if (!controller.signal.aborted) info.textContent = "原图暂不可用";
          return;
        }
        fallback?.remove();
        info.textContent = "";
        caption.textContent = sample.author ? `原样图 · ${sample.author}` : "原样图";
        if (sample.permission_url) caption.append(" · ", sourceLink("图片授权", sample.permission_url));
      } catch {
        if (!controller.signal.aborted) info.textContent = "原图暂不可用";
      }
    }

    function refreshSelection() {
      for (const choice of root.querySelectorAll("[data-discovery-choice]")) {
        const selected = choice.dataset.discoveryChoice === getSelected();
        syncV2GalleryChoice(choice, choice.dataset.title, selected);
        choice.closest(".v2-gallery-card")?.classList.toggle("sv2-selected", selected);
      }
      const id = getSelected();
      for (const use of content.querySelectorAll("[data-structured-case-id]")) {
        const selected = use.dataset.structuredCaseId === id;
        const card = use.closest(".sv2-card");
        const heading = card.querySelector(".v2-gallery-title");
        syncV2GalleryChoice(use, globalThis.AlchemyLocale?.sourceText(heading) ?? heading.textContent, selected);
        card.classList.toggle("sv2-selected", selected);
      }
    }

    function browseEntries() {
      return facet.value ? entries.filter(entry => entry.group.id === facet.value) : entries;
    }

    function startSearch(defer = false) {
      clearTimeout(searchTimer);
      limit = PAGE_SIZE;
      const text = query.value.trim();
      const state = text ? { text, facet: facet.value, matches: [], loading: true } : null;
      searchState?.controller?.abort();
      searchState = state;
      render();
      if (!state) return browseEntries();
      if (!defer) return fetchPage(state);
      searchTimer = setTimeout(() => void fetchPage(state), 200);
    }

    async function fetchPage(state) {
      if (state !== searchState) return [];
      state.loading = true;
      state.failed = false;
      state.controller = new AbortController();
      more.disabled = true;
      const body = { library: "structured", query_text: state.text, limit: PAGE_SIZE, related_limit: 6 };
      if (state.facet) body.facet = state.facet;
      if (state.cursor) body.cursor = state.cursor;
      try {
        let page;
        try {
          page = await searchPage(body, state.controller.signal);
        } catch (error) {
          if (state !== searchState) return [];
          if (!body.cursor || (error.status !== 409 && !String(error.message).includes("case_search_index_changed"))) throw error;
          delete body.cursor;
          page = await searchPage(body, state.controller.signal);
        }
        if (state !== searchState) return [];
        // The server owns ranking. The catalog owns the selectable card, its
        // preview and its original source; never treat a summary as a template.
        const rows = page.cases.map(row => byId.get(row.case_id));
        if (rows.some(row => !row || (state.facet && row.group.id !== state.facet))) {
          throw new Error("case_search_catalog_mismatch");
        }
        state.matches = body.cursor ? [...state.matches, ...rows] : rows;
        if (!body.cursor) state.related = page.related_cases;
        state.total = page.total ?? state.matches.length;
        state.cursor = page.next_cursor;
        state.loading = false;
        limit = state.matches.length;
        render(Boolean(body.cursor));
        return state.matches;
      } catch {
        if (state === searchState) {
          state.loading = false;
          state.failed = true;
          render(Boolean(state.matches.length));
        }
        return [];
      }
    }

    function render(append = false) {
      if (!append) drawSuggestions(structuredSuggestions, searchState?.related, !searchState?.matches.length);
      filters.hidden = !catalog;
      more.hidden = true;
      if (!append) {
        gallery.abort();
        gallery = new AbortController();
        clearThumbnails(content);
        content.replaceChildren();
      }
      if (!catalog) {
        status.textContent = catalogFailed ? "结构化模板加载失败。" : "正在加载结构化模板…";
        if (catalogFailed) {
          content.append(button("重新加载", "sv2-control", () => void ensureCatalog().catch(() => {})));
        }
        return;
      }
      const matches = searchState?.matches ?? browseEntries();
      const total = searchState?.total ?? matches.length;
      status.textContent = searchState?.failed ? "结构化模板加载失败。"
        : searchState?.loading ? "搜索中"
        : !matches.length ? "没有匹配结果。"
        : searchState || facet.value ? `找到 ${total} 项` : "";
      let list = content.firstElementChild;
      if (!list) {
        list = element("div", "v2-gallery-grid");
        content.append(list);
      }
      for (const { item } of matches.slice(list.children.length, limit)) {
        const card = showCase(item);
        list.append(card);
        const preview = card.firstElementChild;
        observeThumbnail(preview, preview.querySelector(".sv2-illustration"),
          structuredGrid(item)?.replace(/\/sample-grid$/, "/grid") || (sources => sources.get(item.source_id)?.media?.grid_url), {
            searchTile: Boolean(searchState || facet.value),
            searchLead: list.firstElementChild === card && Boolean(searchState || facet.value),
            onResult: loaded => { preview.dataset.illustrationState = loaded ? "ready" : "unavailable"; },
          });
      }
      more.disabled = Boolean(searchState?.loading);
      const paused = searchState && !searchState.loading && !searchState.controller;
      more.hidden = searchState ? !searchState.cursor && !searchState.failed && !paused : matches.length <= limit;
      if (!more.hidden) more.textContent = searchState?.failed || paused ? "重新加载" : `加载更多（${limit}/${total}）`;
      pumpThumbnails();
      refreshSelection();
    }

    const toolbar = element("form", "sv2-filters");
    const keyword = element("input", "sv2-search");
    keyword.type = "search";
    keyword.maxLength = 500;
    keyword.placeholder = "搜两个库，描述你想要的画面";
    keyword.setAttribute("aria-label", keyword.placeholder);
    const file = element("input");
    file.type = "file";
    file.accept = "image/png,image/jpeg,image/webp";
    file.hidden = true;
    const pick = button("以图搜图", "sv2-control", () => file.click());
    const submit = element("button", "sv2-control", "搜索");
    submit.type = "button";
    submit.addEventListener("click", () => discover());
    keyword.addEventListener("keydown", event => {
      if (event.key === "Enter" && !event.isComposing) { event.preventDefault(); discover(); }
    });
    toolbar.append(keyword, submit, pick, file);
    const refine = element("details", "sv2-refine");
    const summary = element("summary", "", "筛选设计特征");
    const choices = element("div", "sv2-filters");
    const scope = element("select", "sv2-category");
    scope.setAttribute("aria-label", "搜索范围");
    scope.append(new Option("全部案例", "all"), new Option("案例库", "evolink"), new Option("结构化模板", "structured"));
    choices.append(scope);
    const options = [
      ["色彩", { cream: "奶油色", red: "红色", orange: "橙色", yellow: "黄色", green: "绿色", blue: "蓝色", purple: "紫色", muted: "低饱和", light: "明亮", dark: "暗调" }],
      ["构图", { airy: "大面积留白", centered: "居中", overhead: "俯拍", editorial: "杂志排版" }],
      ["光线", { softlight: "柔光", backlight: "逆光" }],
      ["风格", { film: "胶片感", illustrated: "插画", photography: "摄影" }],
      ["字体", { serif: "衬线体", handwritten: "手写字", typography: "文字排版" }],
    ].map(([label, values]) => {
      const field = element("select", "sv2-category");
      field.setAttribute("aria-label", label);
      field.append(new Option(label, ""), ...Object.entries(values).map(([id, text]) => new Option(text, id)));
      choices.append(field);
      return field;
    });
    refine.append(summary, choices);
    const feedback = element("p", "sv2-status");
    feedback.setAttribute("role", "status");
    const hits = element("section", "sv2-hits");
    const referencesPanel = element("section", "sv2-related");
    const next = button("加载更多", "sv2-control sv2-more", () => discover({ append: true }));
    function clearSearch() {
      for (const field of [scope, ...options]) field.selectedIndex = 0;
      keyword.value = "";
      discover();
    }
    const reset = button("清除搜索", "sv2-control", () => {
      clearSearch();
      keyword.focus();
    });
    choices.addEventListener("change", () => discover({ reference: keyword.value.trim() ? null : current?.reference }));
    const tools = element("div", "sv2-refine-row");
    tools.append(refine, reset);
    explore.append(toolbar, tools, feedback, hits, next, referencesPanel);
    const help = "输入关键词、筛选特征或选择一张图片。搜图不会添加生图素材。";
    feedback.textContent = help;
    next.hidden = reset.hidden = true;
    let current;
    toolbar.addEventListener("submit", event => { event.preventDefault(); discover(); });
    keyword.addEventListener("search", () => { if (!keyword.value) discover(); });
    file.addEventListener("change", async () => {
      const photo = file.files?.[0];
      file.value = "";
      if (!photo) return;
      current?.controller?.abort();
      const pending = { reading: true };
      current = pending;
      keyword.value = "";
      feedback.textContent = "正在读取图片…";
      reset.hidden = false;
      next.hidden = true;
      clearGroup(hits, true);
      clearGroup(referencesPanel, true);
      pumpThumbnails();
      try {
        const image_base64 = await searchImageBase64(photo);
        if (current !== pending || !available || active !== "all") return;
        await discover({ reference: { image_base64 } });
      } catch {
        if (current === pending) feedback.textContent = "请使用 20 MB 以内的 JPG、PNG 或 WebP 图片。";
      } finally {
        pending.reading = false;
        pumpThumbnails();
      }
    });

    function addSimilar(card, key) {
      const similar = button("找相似", "sv2-similar", () => {
        changeTab("all");
        keyword.value = "";
        for (const field of [scope, ...options]) field.selectedIndex = 0;
        discover({ reference: { similar_case_id: key } });
        exploreTab.focus({ preventScroll: true });
        tabs.scrollIntoView({ block: "nearest" });
      });
      card.append(similar);
    }

    function clearGroup(group, replacing = false) {
      clearThumbnails(group, replacing);
      group.controller?.abort();
      group.relatedCards = [];
      group.replaceChildren();
      group.hidden = true;
    }

    function drawSuggestions(group, rows, primary) {
      drawGroup(group, rows || [], "相关参考", [], primary);
    }

    function discoveryChoice(row, signal) {
      const key = row.case_id;
      const structuredCase = key.startsWith("case_structured_");
      const use = button("选用", "sv2-control", async () => {
        if (structuredCase) {
          try { await ensureCatalog(); } catch { use.textContent = "重新加载"; return; }
          if (!byId.has(key)) { use.textContent = "已下架"; return; }
        }
        if (signal.aborted) return;
        await select(structuredCase ? byId.get(key).item : row);
        refreshSelection();
      });
      use.dataset.discoveryChoice = key;
      use.dataset.title = row.title || key;
      return use;
    }

    function drawGroup(group, rows, label, variants = [], primary = true, leadCard = null) {
      clearGroup(group);
      if (!rows.length) return;
      group.hidden = false;
      if (group !== hits) group.relatedCards = rows.map(row => ({ id: row.case_id, title: row.title }));
      group.controller = new AbortController();
      const { signal } = group.controller;
      const grid = element("div", "v2-gallery-grid");
      group.append(element("h4", "sv2-heading", label));
      if (variants.length) {
        const details = element("details", "sv2-refine sv2-variants");
        details.append(element("summary", "", "首张样图的其他模板"));
        for (const row of variants) {
          const line = element("div", "sv2-variant");
          const name = element("span", "", row.title);
          name.append(element("small", "", row.case_id));
          line.append(name, discoveryChoice(row, signal));
          details.append(line);
        }
        group.append(details);
      }
      group.append(grid);
      for (const row of rows) {
        const key = row.case_id;
        const isStructured = key.startsWith("case_structured_");
        const title = row.title || key;
        const image = element("img");
        image.alt = title;
        image.hidden = true;
        const asset = /^\/api\/v2\/case-thumbnails\/(?:(?:grid|preview)\/)?(images\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+\.[a-zA-Z0-9]+)$/.exec(row.preview_url || "");
        const path = variant => asset && thumbnailEndpoint(asset[1], variant, row.index_version);
        const use = discoveryChoice(row, signal);
        const preview = button("", "sv2-visual", async () => {
          if (isStructured) {
            try { await ensureCatalog(); } catch { return; }
            if (!signal.aborted && byId.has(key)) openPhoto(byId.get(key).item, image);
            return;
          }
          const full = element("img");
          full.alt = title;
          if (image.src) full.src = image.src;
          const frame = element("figure", "sv2-preview-photo");
          frame.append(full);
          const dialog = openV2LibraryPreview({ title, visual: frame, purpose: row.summary });
          const abort = new AbortController();
          dialog.addEventListener("close", () => { abort.abort(); releasePhoto(full); }, { once: true });
          if (asset) await loadPhoto(full, path("preview"), { signal: abort.signal, preview: true });
        });
        markV2CasePreview(preview, title);
        preview.append(image);
        const card = makeV2GalleryCard(preview, title, use);
        addSimilar(card, key);
        const note = element("small", "sv2-origin", isStructured ? "结构化模板" : "案例库");
        card.append(note);
        grid.append(card);
        const samplePath = sources => {
          const media = sources.get(Number(key.slice("case_structured_".length)))?.media;
          return media?.sample?.grid_url || media?.grid_url;
        };
        const searchLead = primary && grid.firstElementChild === card;
        const attached = searchLead && leadCard?.case_id === key && leadCard.preview_url === row.preview_url
          && typeof leadCard.webp === "string" && leadCard.webp.length <= 128 * 1024
          && /^UklGR[A-Za-z0-9+/]+={0,2}$/.test(leadCard.webp);
        observeThumbnail(preview, image, isStructured ? structuredGrid(row) || samplePath : path("grid"), {
          caseId: key,
          inline: attached ? { epoch: mediaEpoch(), url: "data:image/webp;base64," + leadCard.webp, objectUrl: false } : null,
          searchTile: true,
          searchLead,
          onResult: loaded => {
            preview.querySelector(".sv2-unavailable")?.remove();
            if (!loaded) preview.append(element("span", "sv2-unavailable", "预览暂不可用"));
          },
        });
      }
      refreshSelection();
    }

    async function discover({ reference = null, append = false } = {}) {
      const previous = current;
      const visual_filters = options.map(field => field.value).filter(Boolean);
      const text = reference ? "" : keyword.value.trim();
      const body = append ? { ...previous.body, cursor: previous.cursor } : {
        library: scope.value, query_text: text, visual_filters, limit: PAGE_SIZE, related_limit: reference ? 18 : 8, ...reference,
      };
      previous?.controller?.abort();
      const state = { body, reference: append ? previous.reference : reference, controller: new AbortController() };
      current = state;
      next.hidden = true;
      reset.hidden = false;
      const empty = !append && !reference && !text && !visual_filters.length && scope.value === "all";
      if (empty) stopFinishing();
      if (!append) {
        clearGroup(hits, !empty);
        clearGroup(referencesPanel, !empty);
      }
      if (empty) {
        reset.hidden = true;
        feedback.textContent = help;
        pumpThumbnails();
        return;
      }
      state.loading = true;
      pumpThumbnails();
      feedback.textContent = "搜索中";
      try {
        const started = performance.now();
        let page;
        try { page = await searchPage(body, state.controller.signal, body.cursor ? undefined : cardHeaders()); }
        catch (error) {
          if (current !== state || !body.cursor || (error.status !== 409 && !String(error.message).includes("case_search_index_changed"))) throw error;
          delete body.cursor;
          page = await searchPage(body, state.controller.signal);
        }
        if (current !== state) return;
        state.elapsed = performance.now() - started;
        state.rows = body.cursor ? [...previous.rows, ...page.cases] : page.cases;
        state.cursor = page.next_cursor;
        const related = page.related_cases || [];
        drawGroup(hits, state.rows, "精确匹配", [], true, page.lead_card);
        drawGroup(referencesPanel, related, state.reference ? "相似设计" : "相关参考", page.first_match_variants, !state.rows.length, page.lead_card);
        feedback.textContent = state.rows.length || (state.reference && related.length) ? ""
          : related.length ? "没有完全匹配的案例，以下设计可供参考。" : "没有匹配结果。";
        next.hidden = !state.cursor;
        next.textContent = "加载更多（" + state.rows.length + "/" + page.total + "）";
        return page;
      } catch (error) {
        if (current !== state) return;
        feedback.textContent = searchFailure(error);
        feedback.append(" ", button("重新加载", "sv2-control", () => void discover({ reference: state.reference, append })));
        if (append) { current = previous; next.hidden = false; }
      } finally {
        state.loading = false;
        pumpThumbnails();
      }
    }
    render();
    syncTabs();
    return {
      refreshSelection,
      suspend() {
        stopSearch(false);
        pumpThumbnails();
      },
      clearTileCache() {
        recentTiles.clear();
        for (const [target, task] of thumbnails) {
          task.inline = null;
          if (!task.backoff) continue;
          task.backoff.abort();
          thumbnails.delete(target);
          thumbnailObserver?.unobserve(target);
          target.closest(".v2-gallery-card")?.querySelector(".sv2-reload-grid")?.remove();
        }
        stopSearch();
        pumpThumbnails();
      },
      observeThumbnail,
      clearThumbnails,
      setLegacyLoading(value, searching = false) {
        legacyLoading = value ? (searching ? "search" : "browse") : null;
        pumpThumbnails();
      },
      addSimilar,
      showRelated: (rows, primary = true) => drawSuggestions(legacySuggestions, rows, primary),
      relatedCards: () => ({ all: referencesPanel, structured: structuredSuggestions, legacy: legacySuggestions })[active]?.relatedCards || [],
      scope: () => active,
      isActive: () => available && active !== "legacy",
      async search(text) {
        if (active === "all") {
          keyword.value = text;
          const results = await discover();
          return (results?.cases || []).map(item => ({ id: item.case_id, title: item.title }));
        }
        await ensureCatalog();
        if (!available || active !== "structured") return [];
        query.value = text;
        const matches = await startSearch();
        if (!available || active !== "structured" || query.value !== text) return [];
        return matches.slice(0, PAGE_SIZE).map(({ group, item }) => ({
          id: item.case_id, title: item.title, description: group.title,
          source_id: item.source_id, source_url: item.source_url,
        }));
      },
      setAvailable(value) {
        if (available === value) return;
        if (!value) {
          recentTiles.clear();
          stopSearch();
        }
        available = value;
        syncTabs();
      },
    };
  }

  globalThis.mountV2StructuredLibrary = mountV2StructuredLibrary;
  globalThis.makeV2GalleryCard = makeV2GalleryCard;
  globalThis.syncV2GalleryChoice = syncV2GalleryChoice;
  globalThis.markV2CasePreview = markV2CasePreview;
  globalThis.openV2LibraryPreview = openV2LibraryPreview;
})();
