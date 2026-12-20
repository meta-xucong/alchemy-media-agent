(() => {
  // The package can change independently of this cached script.
  const bundlePath = `/static/downloads/alchemy-api-mcp-v1.zip?v=${document.currentScript.dataset.bundleVersion}`;
  function installationInstructions(origin) {
    if (document.documentElement.lang === "en") {
      return [
        "Help me install and configure Alchemy API MCP on this computer.",
        `Alchemy service URL: ${origin}`,
        `Installation package (ZIP): ${origin}${bundlePath}`,
        `Installation guide: ${origin}/mcp-download/guide.md?lang=en`,
        "Read the guide, download and extract the ZIP into a permanent user folder, and configure the local STDIO server alchemy_api using Python 3.10 or later. Keep my existing Codex configuration.",
        "If alchemy_api is installed, update its working directory and keep its existing key. Use a single server entry.",
        "For a new installation, show me where to enter the API key in my local Codex MCP settings. Keep the key in those settings.",
        "Verify the connection with alchemy_list_capabilities. Only run read-only checks during setup.",
      ].join("\n");
    }
    return [
      "请帮我在这台电脑上安装并配置 Alchemy API MCP。",
      `Alchemy 服务地址 ${origin}`,
      `安装包（ZIP） ${origin}${bundlePath}`,
      `安装指南 ${origin}/mcp-download/guide.md`,
      "请读取安装指南，从上面的 Alchemy 地址下载并解压到固定用户目录，使用 Python 3.10 或更高版本配置本地 STDIO 服务 alchemy_api。请保留现有 Codex 配置。",
      "若已有 alchemy_api，请更新原服务的工作目录，保留原密钥，不要重复添加服务。",
      "首次安装请告诉我在 Codex 的本机 MCP 设置中填写 API 密钥的位置。密钥留在本机设置里。",
      "配置后用 alchemy_list_capabilities 验证连接，安装验收只做查询。",
    ].join("\n");
  }

  window.alchemyMcpInstallInstructions = installationInstructions;

  const button = document.querySelector("#copyMcpInstallInstructions");
  if (!button) return;
  const manual = document.querySelector("#mcpInstallManualCopy");
  const feedback = document.querySelector("#mcpInstallCopyFeedback");
  button.addEventListener("click", async () => {
    const instructions = installationInstructions(location.origin);
    feedback.hidden = false;
    try {
      await navigator.clipboard.writeText(instructions);
      manual.hidden = true;
      feedback.textContent = "已复制。请粘贴到 Codex 会话。";
    } catch {
      manual.value = instructions;
      manual.hidden = false;
      manual.focus();
      manual.select();
      feedback.textContent = "安装指令已选中。请使用系统复制，再粘贴到 Codex 会话。";
    }
  });
})();
