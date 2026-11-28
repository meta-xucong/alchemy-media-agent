export const labPath = "/api/lab/rare-style-explorer";
export const ratios = ["", "1:1", "4:5", "3:2", "9:16", "16:9"];
const idPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/;

export function initialDraft() {
  return { product: "v2", ratio: "", count: 1, case_id: null, style_ids: [], per_style: 1 };
}
export function updateDraft(previous, patch, styles, limits) {
  const next = { ...previous, ...patch };
  if (!["v2", "lab"].includes(next.product)) throw new Error("请选择 V2 或 LAB。");
  if (!ratios.includes(next.ratio)) throw new Error("画幅不可用。");
  if (!Number.isInteger(next.count) || next.count < 1 || next.count > 8) throw new Error("V2 张数为 1–8。");
  if (next.case_id !== null && !idPattern.test(next.case_id)) throw new Error("案例 ID 无效。");
  if (!Array.isArray(next.style_ids) || next.style_ids.length > limits.maxSelectedStyles
    || new Set(next.style_ids).size !== next.style_ids.length
    || next.style_ids.some((id) => !styles.has(id))) throw new Error("请从有效的 LAB 风格中选择。");
  if (!Number.isInteger(next.per_style) || next.per_style < 1 || next.per_style > limits.maxImagesPerStyle
    || next.style_ids.length * next.per_style > limits.maxTotalImages) throw new Error("LAB 总张数或每风格张数超过上限。");
  return next;
}

export function selectionParameters(draft) {
  const aspect = draft.ratio ? { aspect_ratio: draft.ratio } : {};
  if (draft.product === "v2") {
    if (!draft.case_id) throw new Error("请先选择一个 V2 案例。");
    return { product: "v2", template_case_id: draft.case_id, count: draft.count, ...aspect };
  }
  if (!draft.style_ids.length) throw new Error("请先选至少一种 LAB 风格。");
  return { product: "lab", selected_style_ids: [...draft.style_ids], images_per_style: draft.per_style, ...aspect };
}

export function caseThumbnail(raw) {
  const value = String(raw || "");
  const local = "/api/v2/case-thumbnails/";
  const github = "https://raw.githubusercontent.com/EvoLinkAI/awesome-gpt-image-2-API-and-Prompts/";
  const path = value.startsWith(local) ? value.slice(local.length).replace(/^(grid|preview)\//, "")
    : value.startsWith(github) ? value.slice(github.length).replace(/^[^/]+\//, "") : "";
  return /^images\/[A-Za-z0-9_-]+\/[A-Za-z0-9_.-]+$/.test(path) ? local + "grid/" + path : "";
}
