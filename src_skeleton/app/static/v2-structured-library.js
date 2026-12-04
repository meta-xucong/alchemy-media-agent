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

  function mountV2StructuredLibrary(root, { load, loadReferences, select, getSelected, onLegacy, openSource }) {
    if (!root) return null;
    const tabs = root.querySelector("[data-v2-library-tabs]");
    const legacy = root.querySelector("[data-v2-legacy-library]");
    const structured = root.querySelector("[data-v2-structured-library]");
    const legacyCount = root.querySelector("[data-v2-legacy-count]");
    let available = true;
    let active = "legacy";
    let view = "templates";
    let limit = PAGE_SIZE[view];
    const directory = {};
    const pending = new Map();
    const failed = new Set();
    let entries;
    let templatesBySource;
    let facetData;

    const viewControls = element("div", "sv2-views");
    viewControls.setAttribute("role", "group");
    viewControls.setAttribute("aria-label", "浏览方式");
    const templatesButton = button("可用模板", "sv2-control", () => changeView("templates"));
    const referencesButton = button("原案例", "sv2-control", () => changeView("references"));
    viewControls.append(templatesButton, referencesButton);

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

    const hint = element("p", "sv2-hint", "原案例在来源站查看。有对应版式的案例可直接预览并选用。");
    const status = element("p", "sv2-status");
    status.setAttribute("role", "status");
    const content = element("div", "sv2-content");
    const more = button("加载更多", "sv2-control sv2-more", () => {
      limit += PAGE_SIZE[view];
      render();
    });
    structured.append(viewControls, filters, hint, status, content, more);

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

    function openLayout(item) {
      openV2LibraryPreview({
        title: item.title,
        visual: diagram(item),
        purpose: item.purpose,
        actions(dialog) {
          const footer = element("footer", "sv2-dialog-actions");
          const fields = element("p", "sv2-replaceable");
          fields.append(element("strong", "", "可替换 "), item.replaceable.join("、"));
          footer.append(fields, sourceLink("查看原案例", item.source_url), choose(item, dialog));
          return footer;
        },
      });
    }

    function showCase(item) {
      const card = element("article", "sv2-card");
      const preview = button("", "sv2-visual", () => openLayout(item));
      markV2CasePreview(preview, item.title);
      preview.append(diagram(item));
      const body = element("div", "sv2-card-body");
      body.append(element("h4", "", item.title), choose(item));
      card.append(preview, body);
      return card;
    }

    function showReference(item) {
      const row = element("li", "sv2-reference");
      const details = element("div", "sv2-reference-detail");
      const link = sourceLink(item.title + " ↗", item.source_url);
      link.setAttribute("aria-label", `查看原案例 ${item.title} #${item.source_id}`);
      details.append(link, element("small", "", [item.category, item.attribution, `#${item.source_id}`].filter(Boolean).join(" · ")));
      row.append(details);
      const template = templatesBySource.get(item.source_id);
      if (template) {
        const preview = button("看可用版式", "sv2-control", () => openLayout(template));
        preview.setAttribute("aria-haspopup", "dialog");
        row.append(preview);
      }
      return row;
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

    function render() {
      const data = directory[view];
      const references = view === "references";
      const catalog = directory.templates;
      viewControls.hidden = !catalog;
      filters.hidden = !data || !catalog;
      hint.hidden = !data || !references;
      more.hidden = true;
      content.replaceChildren();
      if (catalog) {
        templatesButton.textContent = `可用模板 ${catalog.total}`;
        referencesButton.textContent = catalog.reference_total == null ? "原案例" : `原案例 ${catalog.reference_total}`;
        templatesButton.setAttribute("aria-pressed", String(!references));
        referencesButton.setAttribute("aria-pressed", String(references));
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
      const list = element(references ? "ul" : "div", references ? "sv2-references" : "sv2-cards");
      for (const row of matches.slice(0, limit)) list.append(references ? showReference(row) : showCase(row.item));
      content.append(list);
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
