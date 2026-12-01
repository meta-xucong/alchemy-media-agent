globalThis.fitAlchemyLabQuantities = function fitAlchemyLabQuantities(
  targetCount, imagesPerStyle, selectedCount, limits, priority,
) {
  const slots = selectedCount || limits.maxSelectedStyles || 8;
  const maxTotal = limits.maxTotalImages || 12;
  const maxPerStyle = limits.maxImagesPerStyle || 4;
  let total = Math.max(1, Math.min(maxTotal, targetCount));
  let perStyle = Math.max(1, Math.min(maxPerStyle, imagesPerStyle));
  const needed = Math.min(maxPerStyle, Math.ceil(total / slots));
  if (priority === "styles" && selectedCount) {
    perStyle = needed;
  } else if (priority !== "perStyle") {
    perStyle = Math.max(perStyle, needed);
  }
  total = Math.min(total, slots * perStyle);
  return { total, imagesPerStyle: perStyle };
};
