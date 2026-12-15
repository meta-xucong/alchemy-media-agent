/* One V2 preference per API key. No secret or session data is stored here. */
(() => {
  "use strict";

  function element(tag, text, style) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (style) node.className = style;
    return node;
  }

  function control(value, id) {
    const root = element("div", "", "v2-key-mode");
    const title = element(id ? "label" : "span", "V2 响应模式", "v2-mode-label");
    const note = element("span", "二次开发专用", "v2-mode-note");
    note.hidden = value !== "compact";
    const input = id ? element("select") : element("span", value === "compact" ? "轻量模式" : "完整模式");
    if (id) {
      title.htmlFor = id;
      input.id = id;
      input.setAttribute("aria-description", "仅影响 V2 任务查询。查看完整提示词和执行记录时，请选完整模式。");
      input.append(new Option("轻量模式", "compact"), new Option("完整模式", "full"));
      input.value = value;
      input.addEventListener("change", () => { note.hidden = input.value !== "compact"; });
    }
    root.append(title, note, input);
    return { root, input, note };
  }

  function createBefore(button) {
    if (!button) return;
    const { root, input } = control("compact", button.id + "-v2-mode");
    input.name = "v2_response_mode";
    button.before(root);
    button.form?.after(element("p", input.getAttribute("aria-description"), "v2-mode-help"));
  }

  function appendToKey(info, item, save) {
    if (!item.surfaces?.includes("v2")) return;
    const editable = Boolean(save) && item.status === "active";
    let confirmed = item.v2_response_mode === "compact" ? "compact" : "full";
    const { root, input, note } = control(confirmed, editable ? "v2-mode-" + item.id : null);
    info.append(root);
    if (!editable) return;

    const status = element("span", "", "v2-mode-feedback");
    status.setAttribute("role", "status");
    root.append(status);
    input.addEventListener("change", async () => {
      const mode = input.value;
      if (mode === confirmed || input.disabled) return;
      input.disabled = true;
      status.textContent = "保存中…";
      try {
        const result = await save("/api/access/keys/" + encodeURIComponent(item.id) + "/v2-response-mode", { mode });
        if (result?.key?.id !== item.id || result.key.v2_response_mode !== mode) throw new Error("invalid_response");
        confirmed = mode;
        status.textContent = "已保存";
      } catch {
        input.value = confirmed;
        note.hidden = confirmed !== "compact";
        status.textContent = "更改未确认，请刷新列表。";
      } finally {
        input.disabled = false;
      }
    });
  }

  window.AlchemyV2Mode = Object.freeze({ createBefore, appendToKey });
})();
