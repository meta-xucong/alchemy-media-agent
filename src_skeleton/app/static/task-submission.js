// A batch can be alternatives on one canvas. Only infer separate frames
// when the user asks for them. The server validates the final output list.
function alchemyGeneralVariationMode(prompt, {requestedCount, hasReference, selectedSize}) {
  const text = String(prompt || "").toLowerCase().replace(/“[^”]*”|"[^"]*"|「[^」]*」|\x60[^\x60]*\x60/g, "");
  const count = Number.parseInt(requestedCount, 10);
  const sizes = text.match(/\d+(?:\.\d+)?\s*[:：x×]\s*\d+(?:\.\d+)?/g) || [];
  const orientations = [/竖版|竖图|竖屏|竖向|\b(?:vertical|portrait)\b/, /方图|方形|方版|\bsquare\b/,
    /横版|横图|横屏|横向|\b(?:landscape|horizontal)\b/].filter(pattern => pattern.test(text));
  const hasCanvas = sizes.length || (selectedSize && selectedSize !== "auto") ||
    /横版|横向|方图|正方形|\b(?:square|landscape|horizontal)\b/.test(text);
  if (count === 1) {
    if (!hasCanvas && /适配|改版|裁[切剪](?:成|为|到)|\b(?:adapt(?:ation|ing)?|crop\s+(?:to|into))\b/.test(text)) {
      return "format_layout_adaptation";
    }
  } else {
    const distinct = new Set(sizes.map(size => size.replace(/\s/g, "").replace("：", ":").replace("×", "x")));
    const uniform = /每张|全部同|统一画幅|\b(?:each|all in|same format)\b/.test(text);
    const adapt = /适配|(?:多(?:个|种)?|不同的?)(?:尺寸|画幅|比例|版式)|\b(?:adapt(?:ation|ations|ed|ing)?|(?:different|multiple|various)\s+(?:formats|sizes|ratios|layouts))\b/.test(text);
    if ((sizes.length === count && distinct.size > 1) || (!sizes.length && (orientations.length > 1 || (!uniform && adapt)))) {
      return "format_layout_adaptation";
    }
  }
  if (/探索|不同方向|不同概念|尝试新风格|不同风格|多种风格|explore|different directions|different concepts|try new styles|different styles|new concepts/.test(text)) return "creative_exploration";
  if (/沿.{0,12}方向.{0,12}(一组|系列|套图)|套图|一组|系列|组图|延展|扩展|\b(series|suite|set|extend|campaign)\b/.test(text)) return "delivery_suite";
  if (/相似|备选|多给|挑选|同一|同款|不同姿势|不同角度|similar|alternative|same person|same product|different pose|different angle/.test(text)) return "selection_candidates";
  if (count > 1 || hasReference) return "selection_candidates";
  return "delivery_suite";
}

function alchemyTaskId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  // Older WebViews may expose only getRandomValues.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (value, index) =>
    ([4, 6, 8, 10].includes(index) ? "-" : "") + value.toString(16).padStart(2, "0")
  ).join("");
}

// One user action owns one immutable request. Only recover a lost transport receipt.
globalThis.postAlchemyTask = async function postAlchemyTask(send, path, options, getToken) {
  const { taskSubmission, ...args } = options;
  const owner = getToken();
  const key = alchemyTaskId();
  if (taskSubmission === "v1") args.body = { ...args.body, idempotency_key: key };
  else args.headers = { ...args.headers, "Idempotency-Key": key };
  const snapshot = JSON.stringify(args.body);
  for (let attempt = 0; ; attempt++) {
    try {
      return await send(path, { ...args, body: JSON.parse(snapshot) });
    } catch (error) {
      const lostReceipt = error?.name === "TypeError" || [502, 503, 504].includes(error?.status);
      if (attempt || !lostReceipt || args.signal?.aborted || getToken() !== owner) throw error;
    }
  }
};
