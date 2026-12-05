(function () {
  const PAGE_SIZE = { templates: 12, references: 24 };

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

  function diagram(item) {
    const visual = element("div", "sv2-diagram");
    visual.dataset.palette = item.palette;
    visual.setAttribute("role", "img");
    visual.setAttribute("aria-label", `${item.title}版式，包含${item.regions.map((region) => region.label).join("、")}`);
    for (const region of item.regions) {
      const block = element("span", "sv2-region", region.label);
      block.setAttribute("aria-hidden", "true");
      block.dataset.kind = region.kind;
      const [column, row, width, height] = region.box;
      block.style.gridArea = `${row} / ${column} / span ${height} / span ${width}`;
      visual.append(block);
    }
    return visual;
  }

  function mountV2StructuredLibrary(root, { load, loadReferences, resolveMedia, select, getSelected, onLegacy, openSource }) {
    if (!root) return null;
    const tabs = root.querySelector("[data-v2-library-tabs]");
    const legacy = root.querySelector("[data-v2-legacy-library]");
    const structured = root.querySelector("[data-v2-structured-library]");
    const legacyCount = root.querySelector("[data-v2-legacy-count]");
    let available = true;
    let active = "legacy";
    let view = "templates";
    let showSamples = false;
    let limit = PAGE_SIZE[view];
    const directory = {};
    const pending = new Map();
    const failed = new Set();
    let entries;
    let templatesBySource;
    let referencesBySource;
    let facetData;
    let gridLoads = new AbortController();

    async function loadPhoto(image, path, { signal, preview = false, status }) {
      try {
        const source = await resolveMedia(path, { signal, preview });
        if (signal.aborted || !image.isConnected) {
          if (source.objectUrl) URL.revokeObjectURL(source.url);
          return;
        }
        if (source.objectUrl) image.dataset.galleryObject = source.url;
        image.src = source.url;
        await image.decode();
        if (signal.aborted) return;
        image.hidden = false;
        if (status) status.textContent = "";
      } catch {
        if (!signal.aborted && status) status.textContent = preview ? "大图暂不可用" : "缩略图暂不可用";
      }
    }

    const photos = typeof IntersectionObserver === "function" ? new IntersectionObserver((observed) => {
      for (const { target, isIntersecting } of observed) {
        if (!isIntersecting || !target.isConnected) continue;
        photos.unobserve(target);
        showGridPhoto(target.firstElementChild);
      }
    }, { rootMargin: "160px" }) : null;

    function showGridPhoto(image) {
      const status = image.nextElementSibling;
      void loadPhoto(image, image.dataset.gridMedia, { signal: gridLoads.signal, status });
    }

    function releasePhotos(section) {
      for (const image of section.querySelectorAll("[data-gallery-object]")) {
        URL.revokeObjectURL(image.dataset.galleryObject);
      }
    }

    const viewControls = element("div", "sv2-views");
    viewControls.setAttribute("role", "group");
    viewControls.setAttribute("aria-label", "浏览方式");
    const templatesButton = button("可用模板", "sv2-control", () => changeView("templates"));
    const referencesButton = button("原案例", "sv2-control", () => changeView("references"));
    const samplesButton = button("展示样图", "sv2-control", toggleSamples);
    viewControls.append(templatesButton, referencesButton, samplesButton);

    const filters = element("div", "sv2-filters");
    const facet = element("select", "sv2-category");
    const query = element("input", "sv2-search");
    query.type = "search";
    function filter() {
      limit = PAGE_SIZE[view];
      render();
    }
    for (const field of [facet, query]) field.addEventListener("input", filter);
    filters.append(facet, query);

    const status = element("p", "sv2-status");
    status.setAttribute("role", "status");
    const content = element("div", "sv2-content");
    const more = button("加载更多", "sv2-control sv2-more", () => {
      limit += PAGE_SIZE[view];
      render(true);
    });
    structured.append(viewControls, filters, status, content, more);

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
      if (next === "structured") void ensureDirectory(view).catch(() => {});
      else onLegacy?.();
    }

    function changeView(next) {
      if (view === next) return;
      view = next;
      query.value = "";
      limit = PAGE_SIZE[view];
      render();
      void ensureDirectory(view).catch(() => {});
    }

    function toggleSamples() {
      showSamples = !showSamples;
      if (showSamples && !directory.references) {
        void ensureDirectory("references").catch(() => {
          if (!showSamples) return;
          showSamples = false;
          render();
          status.textContent = "样图目录暂时无法加载，请重试。";
        });
      } else {
        render();
      }
    }

    function ensureDirectory(key) {
      if (directory[key]) return Promise.resolve(directory[key]);
      if (!pending.has(key)) {
        failed.delete(key);
        const request = key === "templates" ? load : loadReferences;
        pending.set(key, request().then((data) => {
          directory[key] = data;
          if (key === "templates") {
            entries = data.groups.flatMap((group) => group.cases.map((item) => ({ group, item })));
            templatesBySource = new Map(entries.map(({ item }) => [item.source_id, item]));
          } else {
            referencesBySource = new Map(data.cases.map((item) => [item.source_id, item]));
          }
          return data;
        }).catch((error) => {
          failed.add(key);
          throw error;
        }).finally(() => {
          pending.delete(key);
          render();
        }));
        render();
      }
      return pending.get(key);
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

    function openLayout(item) {
      openV2LibraryPreview({
        title: item.title,
        visual: diagram(item),
        purpose: item.purpose,
        actions: (dialog) => layoutActions(item, dialog),
      });
    }

    function showCase(item) {
      const card = element("article", "sv2-card");
      const sample = showSamples && referencesBySource?.get(item.source_id)?.media?.sample;
      const preview = sample
        ? photoButton(item, sample, layoutActions, "sv2-template-photo")
        : button("", "sv2-visual", () => openLayout(item));
      if (!sample) {
        markV2CasePreview(preview, item.title);
        preview.append(diagram(item));
      }
      const body = element("div", "sv2-card-body");
      body.append(element("h4", "", item.title), choose(item));
      card.append(preview, body);
      return card;
    }

    function photoLabel(media) {
      return media?.kind === "original" ? "原样图" : media ? "Alchemy 示意" : "图片暂不可用";
    }

    function photoButton(item, media, actions, extraClass = "") {
      const label = photoLabel(media);
      const image = element("img");
      image.alt = `${item.title} · ${label}`;
      image.hidden = true;
      if (media) image.dataset.gridMedia = media.grid_url;
      const preview = button("", `sv2-visual sv2-reference-visual ${extraClass}`,
        () => openPhoto(item, media, image, actions));
      markV2CasePreview(preview, item.title);
      preview.append(image, element("span", "sv2-image-state", media ? "图片加载中…" : label));
      return preview;
    }

    function referenceActions(item, dialog) {
      const footer = element("footer", "sv2-dialog-actions");
      footer.append(sourceLink("查看原案例", item.source_url));
      const template = templatesBySource.get(item.source_id);
      if (template) {
        const action = button("看可用版式", "sv2-control", () => {
          dialog.close();
          openLayout(template);
        });
        action.setAttribute("aria-haspopup", "dialog");
        footer.append(action);
      }
      return footer;
    }

    function showReference(item) {
      const card = element("li", "sv2-card sv2-reference");
      const media = (showSamples && item.media?.sample) || item.media;
      const preview = photoButton(item, media, referenceActions);
      const body = element("div", "sv2-card-body");
      body.append(element("h4", "", item.title), element("small", "", `${item.category} · ${photoLabel(media)}`));
      card.append(preview, body);
      return card;
    }

    function openPhoto(item, media, thumbnail, actions) {
      const figure = element("figure", "sv2-preview-photo sv2-reference-photo");
      const image = element("img");
      image.alt = thumbnail.alt;
      image.hidden = true;
      const fullPath = media?.original_url || media?.preview_url;
      const status = element("span", "sv2-image-state", fullPath ? "正在加载大图…" : "图片暂不可用");
      const caption = element("figcaption", "", photoLabel(media));
      if (media?.author) caption.append(` · ${media.author}`);
      if (media?.permission_url) caption.append(" · ", sourceLink("图片授权", media.permission_url));
      const fallback = element("img");
      fallback.alt = thumbnail.alt;
      fallback.hidden = !thumbnail.naturalWidth;
      if (!fallback.hidden) fallback.src = thumbnail.src;
      figure.append(fallback, image, status, caption);
      const dialog = openV2LibraryPreview({
        title: item.title,
        visual: figure,
        purpose: item.purpose,
        actions: (dialog) => actions(item, dialog),
      });
      if (fullPath) {
        const controller = new AbortController();
        dialog.addEventListener("close", () => {
          controller.abort();
          releasePhotos(figure);
        }, { once: true });
        void loadPhoto(image, fullPath, { signal: controller.signal, preview: true, status })
          .then(() => { if (!image.hidden) fallback.hidden = true; });
      }
    }

    function refreshSelection() {
      const id = getSelected();
      for (const use of content.querySelectorAll("[data-structured-case-id]")) {
        const selected = use.dataset.structuredCaseId === id;
        use.disabled = selected;
        use.textContent = selected ? "已选用" : "选用";
        const card = use.closest(".sv2-card");
        use.setAttribute("aria-label", `${use.textContent} ${card.querySelector("h4").textContent}`);
        card.classList.toggle("sv2-selected", selected);
      }
    }

    function matchingEntries() {
      const terms = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      const matches = (values) => {
        const text = values.join(" ").toLowerCase();
        return terms.every((term) => text.includes(term));
      };
      if (view === "references") {
        return directory.references.cases.filter((item) => (!facet.value || facet.value === item.category)
          && matches([item.title, item.category, item.attribution, `#${item.source_id}`]));
      }
      return entries.filter(({ group, item }) => (!facet.value || facet.value === group.id)
        && matches([item.title, item.purpose, group.title, ...item.replaceable, `#${item.source_id}`]));
    }

    function render(append = false) {
      const data = directory[view];
      const references = view === "references";
      const catalog = directory.templates;
      viewControls.hidden = !catalog;
      filters.hidden = !data || !catalog;
      more.hidden = true;
      if (!append) {
        photos?.disconnect();
        gridLoads.abort();
        gridLoads = new AbortController();
        releasePhotos(content);
        content.replaceChildren();
      }
      if (catalog) {
        templatesButton.textContent = `可用模板 ${catalog.total}`;
        referencesButton.textContent = catalog.reference_total == null ? "原案例" : `原案例 ${catalog.reference_total}`;
        templatesButton.setAttribute("aria-pressed", String(!references));
        referencesButton.setAttribute("aria-pressed", String(references));
        samplesButton.textContent = showSamples ? "显示示意图" : "展示样图";
        samplesButton.setAttribute("aria-pressed", String(showSamples));
      }
      if (!data) {
        const name = references ? "原案例" : "可用模板";
        status.textContent = failed.has(view) ? `${name}加载失败。` : `正在加载${name}…`;
        if (failed.has(view)) {
          content.append(button("重新加载", "sv2-control", () => void ensureDirectory(view).catch(() => {})));
        }
        return;
      }
      if (facetData !== data) {
        facetData = data;
        const options = references
          ? [...new Set(data.cases.map((item) => item.category))].sort((a, b) => a.localeCompare(b, "zh-CN"))
            .map((category) => new Option(category, category))
          : data.groups.map((group) => new Option(group.title, group.id));
        facet.replaceChildren(new Option("全部用途", ""), ...options);
        facet.setAttribute("aria-label", references ? "按原案类别筛选" : "按模板用途筛选");
        query.placeholder = references ? "搜索原案例" : "搜索版式";
        query.setAttribute("aria-label", query.placeholder);
      }
      const matches = matchingEntries();
      status.textContent = !matches.length ? "没有匹配结果。" : query.value.trim() || facet.value ? `找到 ${matches.length} 项` : "";
      let list = content.firstElementChild;
      if (!list) {
        list = element(references ? "ul" : "div", references ? "sv2-cards sv2-references" : "sv2-cards");
        content.append(list);
      }
      for (const row of matches.slice(list.children.length, limit)) {
        const card = references ? showReference(row) : showCase(row.item);
        list.append(card);
        const image = card.querySelector("[data-grid-media]");
        // Use the frame for visibility measurement, even while the image has no src.
        if (image) {
          const frame = image.parentElement;
          if (photos) photos.observe(frame);
          else showGridPhoto(image);
        }
      }
      more.hidden = matches.length <= limit;
      if (!more.hidden) more.textContent = `加载更多（${limit}/${matches.length}）`;
      if (!references) refreshSelection();
    }

    render();
    syncTabs();
    return {
      refreshSelection,
      isActive: () => available && active === "structured",
      async search(text) {
        const searched = view;
        await ensureDirectory(searched);
        if (view !== searched || !available || active !== "structured") return [];
        query.value = text;
        filter();
        const matches = matchingEntries().slice(0, 24);
        return view === "references"
          ? matches.map(({ source_id, title, category, source_url }) => ({
            source_id, title, category, source_url, template_id: templatesBySource.get(source_id)?.case_id,
          }))
          : matches.map(({ group, item }) => ({ id: item.case_id, title: item.title, description: group.title }));
      },
      setAvailable(value) {
        if (available === value) return;
        available = value;
        syncTabs();
      },
    };
  }

  globalThis.mountV2StructuredLibrary = mountV2StructuredLibrary;
  globalThis.markV2CasePreview = markV2CasePreview;
  globalThis.openV2LibraryPreview = openV2LibraryPreview;
})();
