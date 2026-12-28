// Public navigation and examples. Viewing this page never reads a key or sends API requests.
(() => {
  const sections = [...document.querySelectorAll("[data-section]")];
  const links = document.querySelectorAll(".platform-links a");
  function showSection() {
    const target = sections.find(panel => "#" + panel.dataset.section === location.hash) || sections[0];
    const moveFocus = sections.some(panel => panel !== target && panel.contains(document.activeElement));
    for (const panel of sections) panel.hidden = panel !== target;
    for (const link of links) {
      if (link.hash === "#" + target.dataset.section) {
        link.setAttribute("aria-current", "page");
        if (moveFocus) link.focus();
      } else link.removeAttribute("aria-current");
    }
  }
  showSection();
  window.addEventListener("hashchange", showSection);

  const origin = location.origin;
  document.getElementById("mcpEnv").textContent =
    "ALCHEMY_PRODUCT_API_BASE_URL=" + origin + "\nALCHEMY_PRODUCT_SESSION_TOKEN=YOUR_API_KEY";
  const example = document.getElementById("apiCheck");
  const notice = document.getElementById("apiCheckStatus");
  const shell = document.getElementById("apiShell");
  const query = document.getElementById("apiQuery");
  function renderCommand() {
    const url = origin + (query.value === "balance" ? "/api/access/balance" : "/api/access/capabilities");
    document.getElementById("keyCommand").textContent = shell.value === "powershell"
      ? '$env:ALCHEMY_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "Alchemy API key" -AsSecureString)).Password'
      : 'read -rs ALCHEMY_API_KEY && export ALCHEMY_API_KEY';
    example.textContent = shell.value === "powershell"
      ? '$url = "' + url + '"\n$headers = @{\n  Authorization = "Bearer $env:ALCHEMY_API_KEY"\n}\nInvoke-RestMethod -Uri $url -Headers $headers -MaximumRedirection 0'
      : 'curl -sS "' + url + '" \\\n  -H "Authorization: Bearer $ALCHEMY_API_KEY"';
    notice.hidden = true;
  }
  shell.addEventListener("change", renderCommand);
  query.addEventListener("change", renderCommand);
  renderCommand();
  document.getElementById("copyApiCheck").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(example.textContent);
      notice.textContent = "已复制到剪贴板。";
    } catch {
      example.parentElement.focus();
      const range = document.createRange();
      range.selectNodeContents(example);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      notice.textContent = "命令已选中，请使用系统复制。";
    }
    notice.hidden = false;
  });
})();
