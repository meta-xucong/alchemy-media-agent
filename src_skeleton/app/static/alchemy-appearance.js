(() => {
  const root = document.documentElement;
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const key = "alchemy-web-theme";
  let chosen;
  try {
    const stored = localStorage.getItem(key);
    if (stored === "light" || stored === "dark") chosen = stored;
  } catch {}

  function apply() {
    const dark = (chosen ?? (media.matches ? "dark" : "light")) === "dark";
    root.dataset.alchemyTheme = dark ? "dark" : "light";
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? "#0b0e13" : "#edf2f7");
    for (const button of document.querySelectorAll("[data-alchemy-appearance]")) {
      button.textContent = dark ? "浅色" : "深色";
      button.setAttribute("aria-label", dark ? "切换到浅色主题" : "切换到深色主题");
    }
  }

  document.addEventListener("click", (event) => {
    if (!event.target.closest("[data-alchemy-appearance]")) return;
    chosen = root.dataset.alchemyTheme === "dark" ? "light" : "dark";
    try { localStorage.setItem(key, chosen); } catch {}
    apply();
  });
  media.addEventListener("change", apply);
  apply();
  document.addEventListener("DOMContentLoaded", apply, { once: true });
})();
