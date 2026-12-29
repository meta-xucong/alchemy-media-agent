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
})();

(() => {
  // Keep the on-page guide, text download and Codex handoff on the same kit revision.
  const upgrade = document.querySelector(".platform-upgrade");
  if (!upgrade) return;
  const steps = document.getElementById("upgradeSteps");
  const guideLink = document.getElementById("upgradeDownload");
  const manual = document.getElementById("upgradeManual");
  const feedback = document.getElementById("upgradeStatus");
  const kit = document.getElementById("developerKit");
  const routes = "ALCHEMY_INGRESS_IPS=45.113.1.228,140.235.39.200";
  const recovery = [
    "V1   GET /v1/session-submissions/{uuid}",
    "     GET /v1/sessions/{session_id}/image-submissions/{key}",
    "V2   GET /api/v2/creative/submissions/{uuid}",
    "     GET /api/v2/creative/runs/{run_id}?view=compact",
    "     GET /api/v2/outputs/{output_id}/download",
    "V3   GET /api/v3/creative-agent/project-submissions/{projectKey}",
    "     GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{jobKey}",
    "     GET /api/v3/creative-agent/jobs/{job_id}?read_only=true",
    "Lab  GET /api/lab/rare-style-explorer/submissions/{uuid}",
  ].join("\n");
  const copy = {
    "zh-CN": {
      title: "Alchemy 二开升级说明",
      intro: "请检查并升级当前项目中调用 Alchemy API 的后端，按现有接入方式选择一种方案实施。保留业务逻辑、API 地址、密钥配置、未完成的订单、原请求和回执。不要在聊天、日志或代码中暴露密钥，不要改动线上服务。",
      kit: ["新版 Node.js 资料包（推荐）", "Node.js 18 及以上版本可用。下载并解压到新目录，对照教程，将后端入口切换到新版脚本或更新实际导入的模块。V2 用 v2.mjs，V1 和 Lab 用 v1-lab.mjs，V3 用 v3.mjs。默认启用双线路，无需设置线路变量。只下载文件不会更新现有服务。"],
      legacy: ["上一版官方连接池", "仅当旧模块已支持 ALCHEMY_INGRESS_IPS 且实际调用了 useAlchemyKeepAlive()，才可只增加下方服务端环境变量。保留原域名，配置在后端平滑重载后生效。若设置了 ALCHEMY_TRANSPORT=fetch、强制 DNS 或系统代理，请核对实际使用的请求方式和代理策略。"],
      custom: ["自建请求客户端", "仅对 alchemy.aiself.vip:443 使用上面的两个入口。复用 HTTPS 连接，保留官方域名、Host、TLS SNI 和证书验证。主线建连失败或 500 毫秒内未完成握手时尝试 TW1，共用 10 秒建连预算。只在先验证成功的连接上发送一次请求，关闭另一条连接。备线胜出后 30 秒内优先尝试备线，再恢复主线优先。两条线路共用源站，仍须处理超时。"],
      rotation: ["轮换 API 密钥，保留订单归属", "后端用当前密钥调用 GET /api/access/capabilities，核对 user_id 和 surfaces 中的产品权限。首次提交前将服务地址、产品、user_id 存入服务端订单。禁止用 API 密钥、密钥 ID、哈希或指纹绑定订单。每次恢复、查询或下载前都要核对归属和权限，全程使用本次核验的同一凭据。同账号换密钥后沿用原任务和原幂等键，无需旧密钥。"],
      legacyOrders: ["安全迁移旧订单", "已有指纹校验的项目也要升级。缺少归属的旧订单只能凭可信的原始服务端记录补齐，不能用当前密钥或客户端传入的账号认领。不同账号、权限不足、归属不明或核验失败时，保留订单，停止查询和下载，不返回缓存内容，不自动换账号或重提。"],
      retry: ["遇到 502 或超时，先找回原任务", "每次新操作仅生成一次 UUID v4。提交前保存原幂等键和原始请求体。V1 生图用请求体的 idempotency_key，其他提交按文档使用 Idempotency-Key。保存返回的任务编号。禁止自动重放付费 POST。有编号直接查询，缺回执时用原幂等键查询下列接口。一次 404 不能判定失败。结果不明时保留订单待核对。下载中断只重取同一张原图。"],
      rotationTest: ["离线测试密钥轮换", "在实际业务入口用模拟密钥测试。同账号 A1 换 A2 后，有编号和缺回执两种订单均须找回原任务并下载相同原图。不同账号 B 即使拥有相同权限，也必须在访问任务或文件前被拦截。补测缺权限及归属不明的旧订单。核对订单、原幂等键和请求体未变，恢复过程中只有只读请求。不要创建或撤销真实密钥。"],
      verify: ["只读验收", "先在新版资料包目录离线自检。已配置密钥时再查权限。用有权访问的历史任务测试查询和下载，在隔离测试进程中模拟主线超时，核对切换后任务编号、原图和账单不变。自检本身不能证明业务代码已切换。使用官方脚本时，可按下方 V2 示例恢复，将 order-v2 换成原订单目录。"],
      finish: "不要生图、扣费或部署。完成后说明改动、需要重载的服务、验证结果和未验证项。缺少权限时只做离线测试，不要索要明文密钥。",
      copied: "已复制。请在 Codex 中打开现有项目并粘贴指令，指令不含密钥。",
      select: "浏览器未允许自动复制。请复制下方已选中的指令，粘贴到 Codex。",
    },
    en: {
      title: "Alchemy API upgrade guide",
      intro: "Inspect and upgrade the backend that calls the Alchemy API in this project. Apply the option that fits the current integration. Preserve existing business logic, API URL, key configuration, active orders, original requests and receipts. Keep secrets out of chat, logs and code. Leave production services untouched.",
      kit: ["Current Node.js kit (recommended)", "Use Node.js 18 or later. Download and extract the kit into a new directory. Follow the guide and switch the backend entry point or update the modules it actually imports. Use v2.mjs for V2, v1-lab.mjs for V1 and Lab, and v3.mjs for V3. Failover is on by default without route variables. Downloading the files alone does not update a running service."],
      legacy: ["Previous official connection pool", "Use the server setting below only if the older module already supports ALCHEMY_INGRESS_IPS and calls useAlchemyKeepAlive(). Keep the original hostname. Changes take effect after a graceful backend reload. If ALCHEMY_TRANSPORT=fetch, DNS-only mode or an environment proxy is active, check the actual transport and proxy policy."],
      custom: ["Custom HTTP clients", "Use the two addresses above only for alchemy.aiself.vip:443. Reuse HTTPS connections and keep the official hostname, Host header, TLS SNI and certificate validation. Try TW1 if the primary connection fails or the handshake takes over 500 ms. Allow 10 seconds total for connection setup. Send the request once on the first verified connection and close the other. If TW1 wins, prefer it for 30 seconds before trying the primary first again. Both routes share an origin, so handle timeouts too."],
      rotation: ["Rotate API keys without losing orders", "On the backend, call GET /api/access/capabilities with the current key. Check user_id and product access in surfaces. Before the first submission, store the service origin, product and user_id on the server-side order. Never bind orders to an API key, key ID, hash or fingerprint. Verify ownership and scope before each recovery, lookup or download. Use the same verified credential throughout that operation. A new key for the same account can use the existing task and original idempotency key without the old API key."],
      legacyOrders: ["Migrate legacy orders safely", "Replace existing fingerprint checks too. Fill gaps in legacy orders only from trusted original server records. Never assign ownership from the current key or a client-supplied account ID. For a different account, missing scope, unknown owner or failed verification, preserve the order and stop before lookup or download. Withhold cached results. Never switch accounts or resubmit automatically."],
      retry: ["Recover the original task after a 502 or timeout", "Generate one UUID v4 per new operation. Save the original idempotency key and exact request body before submitting. V1 image requests use idempotency_key in the body. Other submissions use Idempotency-Key as documented. Save the returned task ID. Never automatically replay a paid POST. Look up the ID if available. For a missing receipt, use the original idempotency key with the endpoints below. A single 404 is inconclusive. Keep uncertain orders for reconciliation. Retry interrupted downloads for the same image only."],
      rotationTest: ["Test key rotation offline", "Test the application entry point with simulated keys. Rotate A1 to A2 on the same account. Recover the same task and download the identical original both with a saved ID and with a missing receipt. Block account B before it accesses the task or file even with identical permissions. Test missing scope and legacy orders with unknown ownership. Verify the order, idempotency key and request body stay intact and recovery only uses reads. Do not create or revoke real keys."],
      verify: ["Read-only checks", "Run the offline check in the new kit directory. Check access only if a key is already configured. Use an authorized historical task to test lookup and download. Simulate a primary timeout in an isolated test process and verify the same task ID, image and billing record after failover. The kit checks alone cannot confirm the application uses failover. For the V2 recovery example, replace order-v2 with the original kit order directory."],
      finish: "Do not generate images, incur charges or deploy. Report changes, services that need reloading, checks performed and anything unverified. If access is unavailable, run offline tests only. Never ask for a plaintext key.",
      copied: "Copied. Open your existing project in Codex and paste the instructions. No key is included.",
      select: "Clipboard access is unavailable. Copy the selected instructions below and paste them into Codex.",
    },
  };
  let instructions;
  let guideUrl;
  function resetCopy() {
    feedback.hidden = manual.hidden = true;
    feedback.textContent = manual.value = "";
  }
  function renderUpgrade() {
    const lang = document.documentElement.lang === "en" ? "en" : "zh-CN";
    const t = copy[lang];
    const guide = document.querySelector(`[data-section="developer"] .platform-tool a[download][data-alchemy-lang-only="${lang}"]`);
    const links = [kit, guide].map(a => a.href).join("\n");
    const blocks = [
      t.kit, [...t.legacy, routes], t.custom, t.rotation, t.legacyOrders, [...t.retry, recovery], t.rotationTest,
      [...t.verify, "node check.mjs\nnode check.mjs --live\nnode run.mjs v2 --resume order-v2"],
    ];
    const text = blocks.map(block => block.join("\n")).join("\n\n");
    instructions = [t.intro, links, text, t.finish].join("\n\n");
    steps.replaceChildren();
    for (const block of blocks) {
      block.forEach((line, i) => {
        const node = document.createElement(["h3", "p", "code"][i]);
        node.textContent = line;
        steps.append(node);
      });
    }
    guideLink.download = "Alchemy-API-upgrade-" + lang + ".txt";
    if (guideUrl) URL.revokeObjectURL(guideUrl);
    const file = new Blob(["\uFEFF", [t.title, links, text].join("\n\n")], {type: "text/plain;charset=utf-8"});
    guideUrl = URL.createObjectURL(file);
    guideLink.href = guideUrl;
    resetCopy();
  }
  renderUpgrade();
  new MutationObserver(renderUpgrade).observe(document.documentElement, {attributes: true, attributeFilter: ["lang"]});
  window.addEventListener("hashchange", resetCopy);
  document.getElementById("copyUpgrade").addEventListener("click", async () => {
    const value = instructions;
    const t = copy[document.documentElement.lang] || copy["zh-CN"];
    resetCopy();
    try {
      await navigator.clipboard.writeText(value);
      if (value !== instructions || !upgrade.closest("[data-section]:not([hidden])")) return;
      feedback.textContent = t.copied;
    } catch {
      if (value !== instructions || !upgrade.closest("[data-section]:not([hidden])")) return;
      manual.value = value;
      manual.hidden = false;
      manual.focus();
      manual.select();
      manual.scrollTop = 0;
      feedback.textContent = t.select;
    }
    feedback.hidden = false;
  });
})();

(() => {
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
