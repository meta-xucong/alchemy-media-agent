export const labPath = "/api/lab/rare-style-explorer";
export const v3ProjectsPath = "/api/v3/creative-agent/workbench-projects";
export const products = ["v1", "v2", "v3", "lab"];
export const ratios = ["", "1:1", "2:3", "3:4", "4:5", "9:16", "3:2", "4:3", "5:4", "16:9"];
export const formats = ["png", "jpeg", "webp"];
export const qualities = ["high", "medium", "low", "auto"];
export const labQualities = ["auto", "off", "balanced", "curated"];
export const variationModes = ["auto", "selection_candidates", "delivery_suite", "creative_exploration", "format_layout_adaptation"];
export const intensities = ["swift", "balanced", "studio", "atelier"];
export const transformModes = ["auto", "stable", "enhanced", "exploration"];
export const labModes = ["minimal", "product", "character", "poster", "scene", "material-series"];
export const labFamilies = ["", "film", "fashion", "product", "photography", "illustration", "graphic", "craft", "digital", "space", "material"];
export const labFreshness = ["high", "normal"];
export const labIntent = ["auto", "off"];
export const countLimits = { v1: 10, v2: 4, v3: 4 };
const idPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/;

export function isCatalog(product) {
  return product === "v2" || product === "lab";
}
export function supportsRatio(product, ratio) {
  return ratios.includes(ratio) && (product !== "lab" || ratio !== "");
}
export function initialDraft(product = "v2") {
  return { product, ratio: product === "lab" ? "1:1" : "", count: product === "v3" ? 2 : 1,
    case_id: null, prompt_transform_mode: "auto", subject: "", style: "", use_case: "",
    project_id: null, variation_mode: "auto", brand_or_project_name: "", visual_tone: "",
    preserve_person_identity: true, preserve_product_appearance: false, preserve_scene_consistency: false,
    quality: "high", output_format: "png", work_intensity: "balanced",
    style_ids: [], target_count: 4, per_style: 1, generation_interval_seconds: 8, mode: "minimal",
    style_family: "", freshness: "high", intent_director: "auto", quality_enhancement: "auto", seed: null };
}

export function v3ProjectSettings(project) {
  const saved = project?.generation_preferences || {};
  const count = Number(saved.requested_image_count);
  const size = /^([1-9]\d{0,4})[x:×]([1-9]\d{0,4})$/i.exec(saved.requested_image_size);
  const ratio = size && ratios.find(value => {
    if (!value) return false;
    const [w, h] = value.split(":").map(Number);
    return w * Number(size[2]) === h * Number(size[1]);
  });
  return {
    count: Number.isInteger(count) && count >= 1 && count <= countLimits.v3 ? count : 2,
    ratio: ratio || "",
    variation_mode: variationModes.includes(saved.variation_mode) ? saved.variation_mode : "auto",
  };
}
export function updateDraft(previous, patch, styles, limits, projects = new Map()) {
  const next = { ...previous, ...patch };
  if (!products.includes(next.product)) throw new Error("请选择生图版本。");
  if (!supportsRatio(next.product, next.ratio)) throw new Error("该版本不支持此画幅。");
  const max = countLimits[next.product] || 1;
  if (!Number.isInteger(next.count) || next.count < 1 || next.count > max) throw new Error(`张数为 1–${max}。`);
  if (next.case_id !== null && !idPattern.test(next.case_id)) throw new Error("案例 ID 无效。");
  if (next.project_id !== null && !projects.has(next.project_id)) throw new Error("请从可用项目中选择。");
  if (!qualities.includes(next.quality) || !formats.includes(next.output_format)
    || !variationModes.includes(next.variation_mode) || !labQualities.includes(next.quality_enhancement)
    || !intensities.includes(next.work_intensity) || !transformModes.includes(next.prompt_transform_mode)
    || !labModes.includes(next.mode) || !labFamilies.includes(next.style_family)
    || !labFreshness.includes(next.freshness) || !labIntent.includes(next.intent_director)) {
    throw new Error("该设置不可用。");
  }
  if (!Array.isArray(next.style_ids) || next.style_ids.length > limits.maxSelectedStyles
    || new Set(next.style_ids).size !== next.style_ids.length
    || next.style_ids.some((id) => !styles.has(id))) throw new Error("请从有效的 LAB 风格中选择。");
  if (!Number.isInteger(next.per_style) || next.per_style < 1 || next.per_style > limits.maxImagesPerStyle
    || !Number.isInteger(next.target_count) || next.target_count < 1 || next.target_count > limits.maxTotalImages) {
    throw new Error("总张数或每种风格张数超过上限。");
  }
  if (!Number.isInteger(next.generation_interval_seconds) || next.generation_interval_seconds < 0
    || next.generation_interval_seconds > 60) throw new Error("间隔秒数为 0–60。");
  if (next.seed !== null && (!Number.isSafeInteger(next.seed) || next.seed < 0)) throw new Error("Seed 必须是非负整数。");
  if (next.product === "lab") {
    const supplied = (key) => Object.prototype.hasOwnProperty.call(patch, key);
    const priority = supplied("target_count") ? "total"
      : supplied("per_style") ? "perStyle"
      : supplied("style_ids") ? "styles" : "total";
    const { total, imagesPerStyle } = globalThis.fitAlchemyLabQuantities(
      next.target_count, next.per_style, next.style_ids.length, limits, priority,
    );
    next.target_count = total;
    next.per_style = imagesPerStyle;
  }
  return next;
}

export function selectionParameters(draft) {
  const aspect = draft.ratio ? { aspect_ratio: draft.ratio } : {};
  if (draft.product === "v1") {
    return { product: "v1", count: draft.count, quality: draft.quality, output_format: draft.output_format,
      work_intensity: draft.work_intensity, ...aspect };
  }
  if (draft.product === "v2") {
    const template = draft.case_id ? { template_case_id: draft.case_id } : {};
    return { product: "v2", ...template, count: draft.count, prompt_transform_mode: draft.prompt_transform_mode, ...aspect,
      ...Object.fromEntries(["subject", "style", "use_case"].filter((key) => draft[key].trim()).map((key) => [key, draft[key].trim()])) };
  }
  if (draft.product === "v3") {
    const target = draft.project_id ? { project_id: draft.project_id } : {};
    const mode = draft.variation_mode === "auto" ? {} : { variation_mode: draft.variation_mode };
    return { product: "v3", ...target, ...mode, count: draft.count, ...aspect,
      ...Object.fromEntries(["brand_or_project_name", "visual_tone"].filter((key) => draft[key].trim()).map((key) => [key, draft[key].trim()])),
      ...(!draft.preserve_person_identity ? { preserve_person_identity: false } : {}),
      ...(draft.preserve_product_appearance ? { preserve_product_appearance: true } : {}),
      ...(draft.preserve_scene_consistency ? { preserve_scene_consistency: true } : {}) };
  }
  if (draft.target_count < draft.style_ids.length) throw new Error("总张数少于已选风格数，请减少风格或增加张数。");
  return { product: "lab", selected_style_ids: [...draft.style_ids], images_per_style: draft.per_style, ...aspect,
    target_count: draft.target_count, mode: draft.mode, freshness: draft.freshness,
    generation_interval_seconds: draft.generation_interval_seconds, intent_director: draft.intent_director,
    quality_enhancement: draft.quality_enhancement,
    ...(draft.style_family ? { style_family: draft.style_family } : {}),
    ...(draft.seed !== null ? { seed: draft.seed } : {}) };
}

export function caseThumbnail(raw, variant = "grid") {
  const value = String(raw || "");
  const local = "/api/v2/case-thumbnails/";
  const github = "https://raw.githubusercontent.com/EvoLinkAI/awesome-gpt-image-2-API-and-Prompts/";
  const path = value.startsWith(local) ? value.slice(local.length).replace(/^(grid|preview)\//, "")
    : value.startsWith(github) ? value.slice(github.length).replace(/^[^/]+\//, "") : "";
  if (!/^images\/[A-Za-z0-9_-]+\/[A-Za-z0-9_.-]+$/.test(path)) return "";
  return local + (variant === "preview" ? "preview/" : "grid/") + path;
}
