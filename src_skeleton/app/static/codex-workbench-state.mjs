export const labPath = "/api/lab/rare-style-explorer";
export const v3ProjectsPath = "/api/v3/creative-agent/workbench-projects";
export const products = ["v1", "v2", "v3", "lab"];
export const ratios = ["", "1:1", "2:3", "4:5", "3:2", "9:16", "16:9"];
export const formats = ["png", "jpeg", "webp"];
export const qualities = ["high", "medium", "low", "auto"];
export const labQualities = ["auto", "off", "balanced", "curated"];
export const variationModes = ["auto", "selection_candidates", "delivery_suite", "creative_exploration", "format_layout_adaptation"];
export const countLimits = { v1: 10, v2: 8, v3: 4 };
const idPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/;

export function isCatalog(product) {
  return product === "v2" || product === "lab";
}
export function supportsRatio(product, ratio) {
  return isCatalog(product) ? ratios.includes(ratio) && ratio !== "2:3" : ["", "1:1", "2:3", "3:2"].includes(ratio);
}
export function initialDraft(product = "v2") {
  return { product, ratio: "", count: product === "v3" ? 2 : 1, case_id: null, style_ids: [], per_style: 1,
    project_id: null, variation_mode: "auto", quality: "high", output_format: "png", quality_enhancement: "auto" };
}
export function updateDraft(previous, patch, styles, limits, projects = new Map()) {
  const next = { ...previous, ...patch };
  if (!products.includes(next.product)) throw new Error("请选择生图版本。");
  if (!supportsRatio(next.product, next.ratio)) throw new Error("该版本不支持此画幅。");
  const max = countLimits[next.product] || limits.maxImagesPerStyle;
  if (!Number.isInteger(next.count) || next.count < 1 || next.count > max) throw new Error(`张数为 1–${max}。`);
  if (next.case_id !== null && !idPattern.test(next.case_id)) throw new Error("案例 ID 无效。");
  if (next.project_id !== null && !projects.has(next.project_id)) throw new Error("请从可用项目中选择。");
  if (!qualities.includes(next.quality) || !formats.includes(next.output_format)
    || !variationModes.includes(next.variation_mode) || !labQualities.includes(next.quality_enhancement)) {
    throw new Error("该设置不可用。");
  }
  if (!Array.isArray(next.style_ids) || next.style_ids.length > limits.maxSelectedStyles
    || new Set(next.style_ids).size !== next.style_ids.length
    || next.style_ids.some((id) => !styles.has(id))) throw new Error("请从有效的 LAB 风格中选择。");
  if (!Number.isInteger(next.per_style) || next.per_style < 1 || next.per_style > limits.maxImagesPerStyle
    || next.style_ids.length * next.per_style > limits.maxTotalImages) throw new Error("LAB 总张数或每风格张数超过上限。");
  return next;
}

export function selectionParameters(draft) {
  const aspect = draft.ratio ? { aspect_ratio: draft.ratio } : {};
  if (draft.product === "v1") {
    return { product: "v1", count: draft.count, quality: draft.quality, output_format: draft.output_format, ...aspect };
  }
  if (draft.product === "v2") {
    const template = draft.case_id ? { template_case_id: draft.case_id } : {};
    return { product: "v2", ...template, count: draft.count, ...aspect };
  }
  if (draft.product === "v3") {
    const target = draft.project_id ? { project_id: draft.project_id } : {};
    const mode = draft.variation_mode === "auto" ? {} : { variation_mode: draft.variation_mode };
    return { product: "v3", ...target, ...mode, count: draft.count, ...aspect };
  }
  if (!draft.style_ids.length) throw new Error("请先选至少一种 LAB 风格。");
  const enhancement = draft.quality_enhancement === "auto" ? {} : { quality_enhancement: draft.quality_enhancement };
  return { product: "lab", selected_style_ids: [...draft.style_ids], images_per_style: draft.per_style, ...aspect, ...enhancement };
}

export function caseThumbnail(raw) {
  const value = String(raw || "");
  const local = "/api/v2/case-thumbnails/";
  const github = "https://raw.githubusercontent.com/EvoLinkAI/awesome-gpt-image-2-API-and-Prompts/";
  const path = value.startsWith(local) ? value.slice(local.length).replace(/^(grid|preview)\//, "")
    : value.startsWith(github) ? value.slice(github.length).replace(/^[^/]+\//, "") : "";
  return /^images\/[A-Za-z0-9_-]+\/[A-Za-z0-9_.-]+$/.test(path) ? local + "grid/" + path : "";
}
