(function () {
  const PAGE_SIZE = 12;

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

  function diagram(item) {
    const visual = element("div", "sv2-diagram");
    visual.dataset.palette = item.palette;
    visual.setAttribute("role", "img");
    visual.setAttribute("aria-label", `${item.title}版式示意，包含${item.regions.map((region) => region.label).join("、")}`);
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

  function mountV2StructuredLibrary(root, { load, select, getSelected, onLegacy, openSource }) {
    if (!root) return null;
    const tabs = root.querySelector("[data-v2-library-tabs]");
    const legacy = root.querySelector("[data-v2-legacy-library]");
    const structured = root.querySelector("[data-v2-structured-library]");
    const legacyCount = root.querySelector("[data-v2-legacy-count]");
    let available = true;
    let active = "legacy";
    let groupId = null;
    let listing = "groups";
    let limit = PAGE_SIZE;
    let groups;
    let pending;

    const groupsButton = button("按用途", "sv2-control", () => changeListing("groups"));
    const allButton = button("全部案例", "sv2-control", () => changeListing("cases"));
    const query = element("input", "sv2-search");
    query.type = "search";
    query.placeholder = "搜索模板或用途";
    query.setAttribute("aria-label", "搜索结构化模板");
    query.addEventListener("input", () => {
      groupId = null;
      limit = PAGE_SIZE;
      render();
    });
    const filters = element("div", "sv2-filters");
    const views = element("div", "sv2-views");
    views.append(groupsButton, allButton);
    filters.append(views, query);
    const status = element("p", "sv2-status");
    status.setAttribute("role", "status");
    const content = element("div", "sv2-content");
    const more = button("加载更多", "sv2-control sv2-more", () => {
      limit += PAGE_SIZE;
      render();
    });
    structured.append(filters, status, content, more);

    const legacyTab = button("案例库", "sv2-tab", () => changeTab("legacy"));
    const structuredTab = button("结构化模板", "sv2-tab", () => changeTab("structured"));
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
      if (legacyCount) legacyCount.hidden = active !== "legacy";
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
      if (next === "structured") void loadDirectory();
      else onLegacy?.();
    }

    function changeListing(next) {
      listing = next;
      groupId = null;
      query.value = "";
      limit = PAGE_SIZE;
      render();
    }

    async function loadDirectory() {
      if (groups || pending) return;
      pending = true;
      filters.hidden = true;
      more.hidden = true;
      content.replaceChildren();
      status.textContent = "正在加载结构化模板…";
      try {
        const data = await load();
        groups = data.groups;
        filters.hidden = false;
        render();
      } catch {
        status.textContent = "结构化模板暂时无法加载。";
        content.append(button("重新加载", "sv2-control", () => void loadDirectory()));
      } finally {
        pending = false;
      }
    }

    function showGroup(group) {
      const tile = button("", "sv2-group", () => {
        groupId = group.id;
        query.value = "";
        limit = PAGE_SIZE;
        render();
        content.querySelector(".sv2-back")?.focus();
      });
      tile.dataset.structuredGroup = group.id;
      tile.append(
        element("strong", "", group.title),
        element("span", "", group.description),
        element("small", "", `${group.cases.length} 个案例`),
      );
      return tile;
    }

    function showCase(item, group) {
      const card = element("article", "sv2-card");
      card.append(diagram(item));
      const body = element("div", "sv2-card-body");
      body.append(element("small", "sv2-topic", group.title), element("h4", "", item.title),
        element("p", "", item.purpose));
      const detail = element("details", "sv2-details");
      detail.append(element("summary", "", "版式和替换项"),
        element("p", "", `固定区块：${item.regions.map((region) => region.label).join("、")}`),
        element("p", "", `可替换：${item.replaceable.join("、")}`));
      const source = element("a", "sv2-source", "查看参考来源");
      source.href = item.source_url;
      source.target = "_blank";
      source.rel = "noopener noreferrer";
      if (openSource) {
        source.addEventListener("click", async (event) => {
          event.preventDefault();
          try {
            await openSource(item.source_url);
          } catch {
            source.replaceWith(element("span", "sv2-source-address", item.source_url));
          }
        });
      }
      detail.append(source);
      const use = button("选用模板", "sv2-control sv2-use", async () => {
        await select(item);
        refreshSelection();
      });
      use.dataset.structuredCaseId = item.case_id;
      body.append(detail, use);
      card.append(body);
      return card;
    }

    function refreshSelection() {
      const id = getSelected();
      for (const use of content.querySelectorAll("[data-structured-case-id]")) {
        const selected = use.dataset.structuredCaseId === id;
        use.disabled = selected;
        use.textContent = selected ? "已选择" : "选用模板";
        use.closest(".sv2-card").classList.toggle("sv2-selected", selected);
      }
    }

    function render() {
      if (!groups) return;
      const terms = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      const grouping = listing === "groups" && !groupId && terms.length === 0;
      groupsButton.setAttribute("aria-pressed", String(listing === "groups"));
      allButton.setAttribute("aria-pressed", String(listing === "cases"));
      content.replaceChildren();
      if (grouping) {
        const count = groups.reduce((sum, group) => sum + group.cases.length, 0);
        status.textContent = `${groups.length} 套模板 · ${count} 个案例`;
        more.hidden = true;
        const sections = new Map();
        for (const group of groups) {
          if (!sections.has(group.section)) {
            const section = element("section", "sv2-section");
            const grid = element("div", "sv2-groups");
            section.append(element("h4", "", group.section), grid);
            sections.set(group.section, grid);
            content.append(section);
          }
          sections.get(group.section).append(showGroup(group));
        }
        return;
      }
      const visibleGroups = groupId ? groups.filter((group) => group.id === groupId) : groups;
      const items = visibleGroups.flatMap((group) => group.cases.map((item) => ({ group, item })));
      const matched = items.filter(({ group, item }) => {
        const haystack = [group.title, group.section, group.description, item.title, item.purpose, ...item.replaceable,
          ...item.regions.map((region) => region.label)].join(" ").toLowerCase();
        return terms.every((term) => haystack.includes(term));
      });
      if (groupId) {
        content.append(button("返回用途分类", "sv2-control sv2-back", () => {
          changeListing("groups");
          content.querySelector("[data-structured-group]")?.focus();
        }));
        const group = visibleGroups[0];
        content.append(element("h4", "sv2-group-title", group.title));
      }
      status.textContent = matched.length ? `${matched.length} 个案例 · 自制版式示意` : "没有找到匹配的案例。";
      const grid = element("div", "sv2-cards");
      grid.append(...matched.slice(0, limit).map(({ group, item }) => showCase(item, group)));
      content.append(grid);
      more.hidden = matched.length <= limit;
      refreshSelection();
    }

    filters.hidden = true;
    more.hidden = true;
    syncTabs();
    return {
      refreshSelection,
      setAvailable(value) {
        if (available === value) return;
        available = value;
        syncTabs();
      },
    };
  }

  globalThis.mountV2StructuredLibrary = mountV2StructuredLibrary;
})();
