(() => {
  const logo = document.querySelector("[data-alchemy-logo]");
  if (!logo) return;

  const sources = globalThis.alchemyLogoSources ?? Array.from(
    { length: 59 },
    (_, index) => `/static/alchemy-logo/${String(index).padStart(2, "0")}.webp`,
  );
  const key = "alchemy-brand-logo";
  let previous = -1;
  try {
    previous = Number(sessionStorage.getItem(key) ?? -1);
  } catch {}

  const skipPrevious = Number.isInteger(previous) && previous >= 0 && previous < sources.length;
  const pick = Math.floor(Math.random() * (sources.length - Number(skipPrevious)));
  const index = skipPrevious && pick >= previous ? pick + 1 : pick;
  logo.src = sources[index];
  try {
    sessionStorage.setItem(key, String(index));
  } catch {}
})();
