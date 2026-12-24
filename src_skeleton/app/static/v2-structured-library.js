(function () {
  const PAGE_SIZE = 24;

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

  function mountV2StructuredLibrary(root, { load, loadReferences, searchPage, resolveMedia, select, getSelected, onLegacy, openSource }) {
    if (!root) return null;
    const tabs = root.querySelector("[data-v2-library-tabs]");
    const legacy = root.querySelector("[data-v2-legacy-library]");
    const structured = root.querySelector("[data-v2-structured-library]");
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
    const pendingIllustrations = new Set();
    let activeIllustrations = 0;
    const illustrationObserver = typeof IntersectionObserver === "function" ? new IntersectionObserver((entries) => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) pendingIllustrations.add(target);
        else pendingIllustrations.delete(target);
      }
      loadVisibleIllustrations();
    }, { rootMargin: "120px" }) : null;

    function loadVisibleIllustrations() {
      if (!available || active !== "structured") return;
      const signal = gallery.signal;
      for (const preview of pendingIllustrations) {
        if (activeIllustrations >= 2) break;
        pendingIllustrations.delete(preview);
        illustrationObserver?.unobserve(preview);
        if (!preview.isConnected) continue;
        activeIllustrations += 1;
        void ensureReferences().then(async (sources) => {
          const path = sources.get(Number(preview.dataset.illustrationSource))?.media?.grid_url;
          const image = preview.querySelector(".sv2-illustration");
          const loaded = path && await loadPhoto(image, path, { signal });
          if (!signal.aborted) preview.dataset.illustrationState = loaded ? "ready" : "unavailable";
        }).catch(() => {
          if (!signal.aborted) preview.dataset.illustrationState = "unavailable";
        }).finally(() => {
          activeIllustrations -= 1;
          loadVisibleIllustrations();
        });
      }
    }

    async function loadPhoto(image, path, { signal, preview = false }) {
      if (signal.aborted) return false;
      try {
        const source = await resolveMedia(path, { signal, preview });
        if (signal.aborted || !image.isConnected) {
          if (source.objectUrl) URL.revokeObjectURL(source.url);
          return false;
        }
        if (source.objectUrl) image.dataset.galleryObject = source.url;
        image.src = source.url;
        await image.decode();
        if (signal.aborted) return false;
        image.hidden = false;
        return true;
      } catch {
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

    const legacyTab = button("案例库", "sv2-tab", () => changeTab("legacy"));
    const structuredTab = button("结构化模板", "sv2-tab", () => changeTab("structured"));
    for (const [tab, source] of [[legacyTab, "EvoLinkAI"], [structuredTab, "freestylefly"]]) {
      const caption = element("small", "sv2-tab-source", source);
      caption.setAttribute("aria-hidden", "true");
      tab.setAttribute("aria-description", `来源 ${source}`);
      tab.append(caption);
    }
    const tabItems = [[legacyTab, legacy, "legacy"], [structuredTab, structured, "structured"]];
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
        const target = event.key === "Home" ? "legacy" : event.key === "End" ? "structured"
          : name === "legacy" ? "structured" : "legacy";
        changeTab(target);
        (target === "legacy" ? legacyTab : structuredTab).focus();
      });
    }

    function syncTabs() {
      tabs.hidden = !available;
      for (const [tab, panel, name] of tabItems) {
        const selected = name === active;
        tab.setAttribute("aria-selected", String(selected));
        tab.tabIndex = selected ? 0 : -1;
        panel.hidden = available ? !selected : name === "structured";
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
    }

    function changeTab(next) {
      active = next;
      syncTabs();
      if (next === "structured") {
        void ensureCatalog().catch(() => {});
        void ensureReferences().catch(() => {});
        loadVisibleIllustrations();
      } else onLegacy?.();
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

      const signal = gallery.signal;
      let hovered = false;
      let thumbRequest;
      let hoverTimer;
      function showThumbnail() {
        trigger.toggleAttribute("data-sample-visible", hovered && !thumb.hidden);
      }
      function loadThumbnail() {
        if (!hovered || signal.aborted || !thumb.hidden || thumbRequest) return;
        thumbRequest = sampleFor(item)
          .then((sample) => {
            if (sample?.grid_url && hovered) return loadPhoto(thumb, sample.grid_url, { signal });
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
      more.disabled = true;
      const body = { library: "structured", query_text: state.text, limit: PAGE_SIZE };
      if (state.facet) body.facet = state.facet;
      if (state.cursor) body.cursor = state.cursor;
      try {
        let page;
        try {
          page = await searchPage(body);
        } catch (error) {
          if (state !== searchState) return [];
          if (!body.cursor || (error.status !== 409 && !String(error.message).includes("case_search_index_changed"))) throw error;
          delete body.cursor;
          page = await searchPage(body);
        }
        if (state !== searchState) return [];
        // The server owns ranking. The catalog owns the selectable card, its
        // preview and its original source; never treat a summary as a template.
        const rows = page.cases.map(row => byId.get(row.case_id));
        if (rows.some(row => !row || (state.facet && row.group.id !== state.facet))) {
          throw new Error("case_search_catalog_mismatch");
        }
        state.matches = body.cursor ? [...state.matches, ...rows] : rows;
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
      filters.hidden = !catalog;
      more.hidden = true;
      if (!append) {
        gallery.abort();
        gallery = new AbortController();
        illustrationObserver?.disconnect();
        pendingIllustrations.clear();
        for (const image of content.querySelectorAll("[data-gallery-object]")) releasePhoto(image);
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
        if (illustrationObserver) illustrationObserver.observe(card.firstElementChild);
        else pendingIllustrations.add(card.firstElementChild);
      }
      loadVisibleIllustrations();
      more.disabled = Boolean(searchState?.loading);
      more.hidden = searchState ? !searchState.cursor && !searchState.failed : matches.length <= limit;
      if (!more.hidden) more.textContent = searchState?.failed ? "重新加载" : `加载更多（${limit}/${total}）`;
      refreshSelection();
    }

    render();
    syncTabs();
    return {
      refreshSelection,
      isActive: () => available && active === "structured",
      async search(text) {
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
        available = value;
        syncTabs();
        loadVisibleIllustrations();
      },
    };
  }

  globalThis.mountV2StructuredLibrary = mountV2StructuredLibrary;
  globalThis.makeV2GalleryCard = makeV2GalleryCard;
  globalThis.syncV2GalleryChoice = syncV2GalleryChoice;
  globalThis.markV2CasePreview = markV2CasePreview;
  globalThis.openV2LibraryPreview = openV2LibraryPreview;
})();
