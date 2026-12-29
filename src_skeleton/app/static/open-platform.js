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
  const ownership = [
    "GET /v1/order-ownership",
    "GET /api/v2/order-ownership",
    "GET /api/v3/creative-agent/order-ownership",
    "GET /api/lab/order-ownership",
  ].join("\n");
  const recovery = [
    "V1   GET /v1/session-submissions/{uuid}",
    "     GET /v1/sessions/{session_id}/image-submissions/{key}",
    "     GET /v1/sessions/{session_id}/image-submissions",
    "     X-Alchemy-Image-Key: base64url(UTF-8(idempotency_key))",
    "     GET /v1/image/jobs/{job_id}?read_only=true",
    "     GET /v1/outputs/{output_id}/download",
    "V2   GET /api/v2/creative/submissions/{uuid}",
    "     GET /api/v2/creative/runs/{run_id}?view=compact",
    "     GET /api/v2/image/jobs/{job_id}",
    "     GET /api/v2/outputs/{output_id}/download?direct=true",
    "V3   GET /api/v3/creative-agent/project-submissions/{projectKey}",
    "     GET /api/v3/creative-agent/projects/{project_id}/job-submissions/{jobKey}",
    "     GET /api/v3/creative-agent/projects/{project_id}/planning-operations/{operation_id}",
    "     GET /api/v3/creative-agent/jobs/{job_id}?read_only=true",
    "     GET /api/v3/creative-agent/jobs/{job_id}/export",
    "     GET /api/v3/creative-agent/outputs/{output_id}/download",
    "Lab  GET /api/lab/rare-style-explorer/submissions/{uuid}",
    "     GET /api/lab/rare-style-explorer/sessions/{session_id}",
    "     GET /api/lab/outputs/{output_id}/download",
  ].join("\n");
  const copy = {
    "zh-CN": {
      title: "Alchemy 二开升级说明",
      paging: ["核对历史分页和错误提示", "V1 和 Lab 历史用 readHistoryPage 或等效的只读 GET。每页默认 50 条，最多 1000 条。按 items.length 增加 offset，短页未到 total 时继续查询。按图片编号去重，不按历史列表认领客户订单。回执查询保留各自原始 UUID v4，V1 图片任务保留原始自定义键。错误展示诊断字段的 path、type 和 reason，兼容缺少 limit 的旧版，保留零值。复制时只保留已知字段和公开限制。"],
      customers: ["按客户找回原单", "参照 customer-orders.mjs 的 readOrder 和 downloadOrderOriginal。只有后台已确认客户、账号和原始提交键时，才可查缺失的回执。参照 sqlite-orders.mjs 实现跨租户唯一检查 ownersOfSubmission 和原子补录 bindTask。只按原任务列出的输出编号下载，交付前再次核验。"],
      keys: ["按原产品查回执", "V1 特殊键请保留首尾空格，使用下方无键路径和不带填充的 X-Alchemy-Image-Key。超过 3072 个 UTF-8 字节或含换行请在后端核对原始记录。V2 的 creative_run 和 revision_run 查 run_id，image_job 查 job_id。V3 先核对项目和规划操作。Lab 的 ses_lab_ 和 lab_ 前缀可指向同一会话。离线复测混放目录和旧编号。"],
      intro: "请检查并升级当前项目中调用 Alchemy API 的后端。网络连接按现有接入方式选择一种方案。所有方案都要落实下方密钥轮换、归属核验和断线恢复。保留业务逻辑、API 地址、密钥配置、未完成的订单、原请求和回执。不要在聊天、日志或代码中暴露密钥，不要改动线上服务。",
      kit: ["新版 Node.js 资料包（推荐）", "Node.js 18 及以上版本可用。下载并解压到新目录，对照教程，将后端入口切换到新版脚本或更新实际导入的模块。V2 用 v2.mjs，V1 和 Lab 用 v1-lab.mjs，V3 用 v3.mjs。默认启用双线路，无需设置线路变量。只下载文件不会更新现有服务。"],
      legacy: ["上一版官方连接池", "仅当旧模块已支持 ALCHEMY_INGRESS_IPS 且实际调用了 useAlchemyKeepAlive()，才可只增加下方服务端环境变量。保留原域名，配置在后端平滑重载后生效。若设置了 ALCHEMY_TRANSPORT=fetch、强制 DNS 或系统代理，请核对实际使用的请求方式和代理策略。"],
      custom: ["自建请求客户端", "仅对 alchemy.aiself.vip:443 使用上面的两个入口。复用 HTTPS 连接，保留官方域名、Host、TLS SNI 和证书验证。主线建连失败或 500 毫秒内未完成握手时尝试 TW1，共用 10 秒建连预算。只在先验证成功的连接上发送一次请求，关闭另一条连接。备线胜出后 30 秒内优先尝试备线，再恢复主线优先。两条线路共用源站，仍须处理超时。"],
      rotation: ["轮换 API 密钥，保留订单归属", "后端用当前密钥调用 GET /api/access/capabilities，核对 user_id 和 surfaces 中的产品权限。首次提交前将服务地址、产品、user_id 存入服务端订单。禁止用 API 密钥、密钥 ID、哈希或指纹绑定订单。每次恢复、查询或下载前都要核对归属和权限，全程使用本次核验的同一凭据。同账号换密钥后沿用原任务和原幂等键，无需旧密钥。"],
      legacyOrders: ["核验旧订单", "单人私有目录用新版 run.mjs --resume，保留原目录。多人服务请阅读下载包 README，接入 ownership.mjs 的 authorizeOrder（依赖同包 v3.mjs）。按后端登录态核对租户、客户和业务订单，不能相信前端传入的账号或路径。把 load、ownersOf、bindOwner 接入真实订单库。全库唯一匹配后才可按版本在事务中补齐空账号，禁止覆盖。每次查询、下载和返回缓存前都要检查。"],
      bound: ["已绑定账号也要核对任务", "用原回执核验已绑定订单。V3 无键找回须有服务端无键记录，且只有一个完成的操作对应原任务。仅从已核验的原任务选择图片，用 originalCacheKey(link, outputId) 区分缓存。旧缓存没有归属证明就跳过。交付前复核订单版本。离线测试两个客户互换任务编号但保留各自原键，确认均无法读取任务或缓存。"],
      proof: ["仅用原始证据补齐归属", "使用原 task_id 和 X-Alchemy-Order-Key，按教程核对原产品、父资源、操作和返回的 verified。V1 保留键原文并编码。V3 私有目录缺任务编号时须同时核对原项目、操作编号和原键，只认已完成的规划，不取最新任务。只有可信原单从未用键且唯一归属时才显式用 proof=history。不同账号、不同客户、缺权限、缺证据、重复关联、404 或超时均保留原单待核。不得降级核验、返回缓存、下载、重提或重新扣费。"],
      retry: ["遇到 502 或超时，先找回原任务", "每次新操作仅生成一次 UUID v4。提交前保存原幂等键和原始请求体。V1 生图用请求体的 idempotency_key，其他提交按文档使用 Idempotency-Key。保存返回的任务编号。禁止自动重放付费 POST。仅在归属已核实后，才按原编号查询，或在缺回执时用原幂等键查询下列接口。一次 404 不能判定失败。结果不明时保留订单待核对。下载中断只重取同一张原图。"],
      rotationTest: ["离线测试密钥轮换", "模拟同账号 A1 换 A2，已绑定订单缺回执时仅按原键找回。未绑定的旧订单须核实原编号和原键后下载相同原图。测试不同账号、同账号不同客户、并发补绑、回执互换和证据不足，验证失败时无业务写入、任务访问、缓存或文件返回。保留原幂等键和请求体。不要创建或撤销真实密钥。"],
      verify: ["只读验收", "先在新版资料包目录离线自检。已配置密钥时再查权限。用有权访问的历史任务测试查询和下载，在隔离测试进程中模拟主线超时，核对切换后任务编号、原图和账单不变。自检本身不能证明业务代码已切换。使用官方脚本时，可按下方 V2 示例恢复，将 order-v2 换成原订单目录。"],
      finish: "不要生图、扣费或部署。完成后说明改动、需要重载的服务、验证结果和未验证项。缺少权限时只做离线测试，不要索要明文密钥。",
      copied: "已复制。请在 Codex 中打开现有项目并粘贴指令，指令不含密钥。",
      select: "浏览器未允许自动复制。请复制下方已选中的指令，粘贴到 Codex。",
    },
    en: {
      title: "Alchemy API upgrade guide",
      paging: ["Check history and diagnostics", "Use readHistoryPage or equivalent read-only GETs for V1 and Lab. Pages default to 50 items and allow up to 1000. Advance offset by items.length and continue past short pages until total. Deduplicate images by ID. Never infer customer ownership from history. Use each original UUID v4 for receipt lookup and preserve V1 custom image keys. Show diagnostic path, type and reason. Allow a missing limit on older servers and preserve zero. Copy only known fields and public bounds."],
      customers: ["Recover orders by customer", "Use readOrder and downloadOrderOriginal in customer-orders.mjs. Recover a missing receipt only with a trusted customer link, account and original submission key. See sqlite-orders.mjs for the cross-tenant check ownersOfSubmission and atomic bindTask. Download only outputs listed on that task. Recheck before delivery."],
      keys: ["Choose the original receipt type", "For special V1 keys, preserve spaces and use the path without a key with the unpadded X-Alchemy-Image-Key header. Check the backend record for multiline keys or keys over 3072 UTF-8 bytes. V2 creative_run and revision_run use run_id. An image_job uses job_id. Check the V3 project and operation together. Lab accepts ses_lab_ and lab_ for the same session. Test mixed folders and legacy IDs offline."],
      intro: "Inspect and upgrade the backend that calls the Alchemy API in this project. Choose one network option for the current integration. Implement key rotation, ownership checks and recovery for every option. Preserve existing business logic, API URL, key configuration, active orders, original requests and receipts. Keep secrets out of chat, logs and code. Leave production services untouched.",
      kit: ["Current Node.js kit (recommended)", "Use Node.js 18 or later. Download and extract the kit into a new directory. Follow the guide and switch the backend entry point or update the modules it actually imports. Use v2.mjs for V2, v1-lab.mjs for V1 and Lab, and v3.mjs for V3. Failover is on by default without route variables. Downloading the files alone does not update a running service."],
      legacy: ["Previous official connection pool", "Use the server setting below only if the older module already supports ALCHEMY_INGRESS_IPS and calls useAlchemyKeepAlive(). Keep the original hostname. Changes take effect after a graceful backend reload. If ALCHEMY_TRANSPORT=fetch, DNS-only mode or an environment proxy is active, check the actual transport and proxy policy."],
      custom: ["Custom HTTP clients", "Use the two addresses above only for alchemy.aiself.vip:443. Reuse HTTPS connections and keep the official hostname, Host header, TLS SNI and certificate validation. Try TW1 if the primary connection fails or the handshake takes over 500 ms. Allow 10 seconds total for connection setup. Send the request once on the first verified connection and close the other. If TW1 wins, prefer it for 30 seconds before trying the primary first again. Both routes share an origin, so handle timeouts too."],
      rotation: ["Rotate API keys without losing orders", "On the backend, call GET /api/access/capabilities with the current key. Check user_id and product access in surfaces. Before the first submission, store the service origin, product and user_id on the server-side order. Never bind orders to an API key, key ID, hash or fingerprint. Verify ownership and scope before each recovery, lookup or download. Use the same verified credential throughout that operation. A new key for the same account can use the existing task and original idempotency key without the old API key."],
      legacyOrders: ["Verify legacy orders", "For a private single-user folder, use the new run.mjs --resume with the original directory. For a shared service, read README.en.md and integrate authorizeOrder from ownership.mjs with its sibling v3.mjs. Check tenant, customer and order against the authenticated server session. Reject client-supplied identities or paths. Implement load, ownersOf and bindOwner against the real order database. Require one global match and a versioned transaction to fill only a missing owner. Check before each lookup, download or cache hit."],
      bound: ["Verify already bound orders", "Check the original receipt on every access. V3 history-only recovery requires server evidence of an unkeyed submission and a single completed operation for the job. Choose images from the verified task and use originalCacheKey(link, outputId). Ignore unscoped caches. Recheck the order version before delivery. Offline, swap two customers' task IDs while keeping their original keys. Both lookups must stop before returning task data or cached files."],
      proof: ["Use the original evidence", "Send the original task_id and X-Alchemy-Order-Key. Check verified, product, parent and operation as documented. Preserve and encode the V1 key exactly. For a private V3 folder missing the job ID, require the original project, operation and key, and completed planning. Never select the latest job. Use proof=history only for trusted unique orders created without a key. For a different account, different customer, missing scope or evidence, duplicate mapping, 404 or timeout, keep the order pending. Never downgrade proof, serve cached results, download, resubmit or charge again."],
      retry: ["Recover the original task after a 502 or timeout", "Generate one UUID v4 per new operation. Save the original idempotency key and exact request body before submitting. V1 image requests use idempotency_key in the body. Other submissions use Idempotency-Key as documented. Save the returned task ID. Never automatically replay a paid POST. Only after verifying ownership, look up the ID or recover a missing receipt with the original idempotency key and the endpoints below. A single 404 is inconclusive. Keep uncertain orders for reconciliation. Retry interrupted downloads for the same image only."],
      rotationTest: ["Test key rotation offline", "Simulate A1 to A2 on the same account. For a bound order with a lost receipt, recover by original key. For an unbound order, verify the original ID and key before downloading the same original. Test another account, two customers sharing one account, concurrent claims, swapped receipts and insufficient evidence. Failed checks must block writes, task access, caches and downloads. Keep the original idempotency key and request body intact. Do not create or revoke real keys."],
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
      t.kit, [...t.legacy, routes], t.custom, t.rotation, t.legacyOrders, t.bound, [...t.proof, ownership],
      t.customers, t.retry, [...t.keys, recovery], t.paging, t.rotationTest,
      [...t.verify, "node check.mjs\nnode check.mjs --live\nnode run.mjs v2 --resume order-v2"],
    ];
    const text = blocks.map(block => block.join("\n")).join("\n\n");
    instructions = [t.title, t.intro, links, text, t.finish].join("\n\n");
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
    const file = new Blob(["\uFEFF", instructions], {type: "text/plain;charset=utf-8"});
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
