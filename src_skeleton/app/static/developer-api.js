// Shared by both account dialogs and the standalone developer page. The
// serialized function has no browser dependencies or embedded credentials.
(() => {
  "use strict";

  // The English page renders English only. The downloadable examples support ALCHEMY_LANGUAGE.
  const messages = {
    language: ["zh-CN", "en"],
    paused: ["图片已保存，结算暂停。先核对原任务，用户确认后才能继续原结算。","Images saved. Settlement paused. Verify the original task and obtain user confirmation before payment."],
    verify: ["无法核实结算对象，请核对原回执，勿重发。","Cannot verify the settlement target. Check the original receipt. Do not resubmit."],
    read: ["只重查原任务，勿另建任务。","Look up the original task. Do not create a new one."],
    submit: ["先查原任务，切勿换键重发。","Check the original task first. Do not retry with a new key."],
    lookup: ["仅重试查询。","Retry only this lookup."],
    upload: ["检查原素材和上传状态，尚未提交生图。","Check the asset ID and upload status. No generation was submitted."],
    noResponse: ["未收到 HTTP 响应","No HTTP response"],
    task: ["任务 ","Task "],
    request: ["请求 ","Request "],
    timeout: ["请求超时，提交结果可能尚未返回。","Request timed out. A submission may still be running."],
    interrupted: ["已收到响应头，但读取响应体时连接中断。","Connection lost while reading the response body."],
    network: ["无法连接服务，请检查服务地址、网络和 TLS 连接。","Check the service URL, network and TLS connection."],
    empty: ["响应体为空，请核对代理转发和服务日志。","Empty response. Check the proxy and service logs."],
    html: ["返回了网页，请检查网关、登录跳转和 API 地址。","Received HTML. Check the gateway, login redirects and API URL."],
    invalidJson: ["响应不是完整的 JSON，请检查传输中断和客户端响应大小限制。","Incomplete JSON. Check connection and client size limits."],
    missing: ["缺少必填字段","Required field missing"],
    type: ["检查类型和范围","Check type and range"],
    uuid: ["请使用 UUID v4 作为 Idempotency-Key。","Use a UUID v4 for Idempotency-Key."],
    auth: ["请检查密钥和 Bearer 鉴权。","Check the API key and Bearer authorization."],
    forbidden: ["请检查密钥权限。","Check the key permissions."],
    notFound: ["未找到资源，请核对原账号和编号。","Resource not found. Check the original account and ID."],
    conflict: ["请求冲突，请核对原键和请求体。","Conflict. Check the original key and request body."],
    large: ["请求体过大。","Request body too large."],
    invalid: ["请检查参数和幂等键。","Check parameters and idempotency key."],
    limit: ["请求过于频繁，请按 Retry-After 等待。","Rate limited. Observe Retry-After."],
    failed: ["服务未能完成请求，请核对请求编号。","Request failed. Check the request ID."],
    object: ["期望 JSON 对象。","Expected a JSON object."],
    state: ["任务状态为 ","Task status "],
    keep: ["，请保留已有结果。",". Keep any existing results."],
    responseField: ["缺少或不匹配的响应字段 ","Missing or mismatched response field "],
    output: ["原图 ","Output "],
    resume: ["保留原回执，用 --resume 只查原任务并下载，勿重新生图。","Keep the receipt. Use --resume on the original task to download again. Do not regenerate."],
    noImages: ["原任务没有可下载的图片，请核对交付状态。","No image is available. Check delivery on the original task."],
    downloadUrl: ["原图地址缺失或不属于当前产品的主站下载路径，未发送密钥。","Unexpected download URL. Check the product and original API origin. No credentials sent."],
    redirect: ["原图下载发生跳转，已阻止。请检查主站直出和网关配置。","Download redirect blocked. Check the original API origin and gateway settings."],
    downloadTimeout: ["下载原图超时，请检查网络和代理超时设置。","Image download timed out. Check connectivity and proxy timeouts."],
    downloadFailed: ["无法下载原图，请凭请求编号核对服务状态。","Could not download the original. Check the service using the request ID."],
    badImage: ["响应不是可识别的 PNG、JPEG 或 WebP 原图，请检查网关和响应格式。","Expected a PNG, JPEG or WebP image. Check the gateway and response format."],
    fileConflict: ["同名文件内容不同，已保留原文件。请先备份并移开冲突文件。","A different file already exists. Back it up and move it aside. The existing file was preserved."],
    fileWrite: ["原图未能安全保存。请检查磁盘空间和写入权限，使用支持硬链接的本地目录。","Could not save the original safely. Check free space and write access. Use a local folder that supports hard links."],
    missingProof: ["原图缺少校验信息。请核对主站版本和代理是否保留原图响应头。","Missing original verification headers. Check the server version and proxy settings."],
    integrity: ["原图不完整或校验失败，未保存。请只重试下载，重复失败请提供请求编号。","The original is incomplete or failed verification. Retry the download only. If it persists, provide the request ID."],
  };
  // Pydantic context key, legacy server labels, then UI / example wording.
  // Only localized public strings are serialized into the Node samples.
  const bounds = {
    greater_than_equal: ["ge", "最小值", "Minimum", "至少为", "Must be at least"],
    less_than_equal: ["le", "最大值", "Maximum", "最多为", "Must be at most"],
    greater_than: ["gt", "须大于", "Must exceed", "须大于", "Must exceed"],
    less_than: ["lt", "须小于", "Must be less than", "须小于", "Must be less than"],
    string_too_long: ["max_length", "最多字符数", "Maximum characters", "最多字符数", "Maximum characters"],
    string_too_short: ["min_length", "最少字符数", "Minimum characters", "最少字符数", "Minimum characters"],
    too_long: ["max_length", "最多项数", "Maximum items", "最多项数", "Maximum items"],
    too_short: ["min_length", "最少项数", "Minimum items", "最少项数", "Minimum items"],
  };
  function diagnosticText(en) {
    const text = Object.fromEntries(Object.entries(messages).map(([id, pair]) => [id, pair[en ? 1 : 0]]));
    text.bounds = Object.fromEntries(Object.entries(bounds).map(([type, rule]) => [type, [rule[0], rule[en ? 4 : 3]]]));
    return text;
  }
  function validationBound(type, field, text = clientText) {
    if (!Object.hasOwn(text.bounds, type)) return;
    const [key, label] = text.bounds[type];
    const limit = Object.hasOwn(field, "limit") ? field.limit : field.ctx?.[key];
    if (!Number.isFinite(limit) || Math.abs(limit) > Number.MAX_SAFE_INTEGER) return;
    return {limit, reason:label + " " + limit};
  }

  // Only the local lookup panel parses pasted text. Older diagnostics have
  // no numeric member. Recognize their entire known label plus one number.
  function displayBound(type, field, en) {
    if (!Object.hasOwn(bounds, type)) return;
    const legacy = field.reason ?? field.msg;
    if (!Object.hasOwn(field, "limit") && !field.ctx && typeof legacy === "string" && legacy.length <= 80) {
      const match = /^(.+) (-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)$/i.exec(legacy);
      if (match && bounds[type].slice(1, 3).includes(match[1])) {
        field = {limit:Number(match[2])};
      }
    }
    return validationBound(type, field, en ? diagnosticText(true) : clientText);
  }
  const clientText = diagnosticText(false);
  function requestSource(en, downloads = false) {
    const helpers = ["let alchemyTransport, alchemyPool;", alchemyFetch,
      createIngressDialer, "export " + useAlchemyKeepAlive.toString(), defaultAlchemyTransport, createAlchemyPool,
      networkEvidence, responseEvidence,
      labId, labSessionId, settlementAction, transientRead, retryRead, submitOnce, requireHeaderKey,
      imageChoices, validationBound, requestJson, alchemyJson];
    if (downloads) helpers.push(downloadError, downloadEvidence, originalRequest, downloadOriginal, outputMismatch);
    if (en) return "const clientText = " + JSON.stringify(diagnosticText(true), null, 2) + ";\n\n" + helpers.join("\n\n");
    const choice = 'typeof process !== "undefined" && process.env?.ALCHEMY_LANGUAGE';
    return "const clientText = /^en(?:-|$)/i.test(" + choice + ") ? "
      + JSON.stringify(diagnosticText(true), null, 2) + " : "
      + JSON.stringify(diagnosticText(false), null, 2) + ";\n\n" + helpers.join("\n\n");
  }

  // Imports are inert. Only an actual request to the official Node endpoint
  // initializes a pool. Browsers and custom origins keep their existing fetch.
  let alchemyTransport, alchemyPool;
  async function alchemyFetch(url, options) {
    if (!alchemyTransport && url.origin !== "https://alchemy.aiself.vip")
      return globalThis.fetch(url, options);
    const send = await (alchemyTransport ?? defaultAlchemyTransport());
    return send(url, options);
  }
  // Only the winning, authenticated socket is attached to the HTTP request.
  // The dialer has no access to headers, request bytes or idempotency keys.
  function createIngressDialer(ips, connect) {
    let preferBackupUntil = 0;
    return ({ alchemySignal:signal }, done) => {
      const first = performance.now() < preferBackupUntil ? 1 : 0;
      const pending = new Set();
      let finished = false, started = 0, hedge;
      const abort = () => finish(Object.assign(new Error("Aborted"), {code:"ABORT_ERR"}));
      const deadline = setTimeout(() => finish(Object.assign(new Error("Connect timeout"),
        {code:"ETIMEDOUT",networkPhase:"tls"})), 10000);
      function finish(err, winner, lane) {
        if (finished) return;
        finished = true;
        clearTimeout(deadline);
        clearTimeout(hedge);
        signal?.removeEventListener("abort", abort);
        for (const s of pending) if (s !== winner) s.destroy();
        if (winner) {
          if (lane === 0) preferBackupUntil = 0;
          else if (first === 0) preferBackupUntil = performance.now() + 30000;
          winner.alchemyLane = lane ? "standby" : "primary";
        }
        done(err, winner);
      }
      function start(lane) {
        if (finished || started >= 2) return;
        started++;
        let socket;
        function fail(err) {
          if (finished || (socket && !pending.delete(socket))) return;
          socket?.destroy();
          if (!/^E(?:CONNRESET|CONNREFUSED|HOSTUNREACH|HOSTDOWN|NETUNREACH|NETDOWN|TIMEDOUT|PIPE|ADDRNOTAVAIL|CONNABORTED)$/.test(err.code))
            return finish(err);
          if (started === 1) {
            clearTimeout(hedge);
            start(1 - first);
          } else if (!pending.size) finish(err);
        }
        try {
          socket = connect({ host:ips[lane], port:443, servername:"alchemy.aiself.vip",
            rejectUnauthorized:true, ALPNProtocols:["http/1.1"] });
        } catch (err) { fail(err); return; }
        pending.add(socket);
        const ready = () => {
          if (!socket.authorized)
            return fail(Object.assign(new Error("Unverified certificate"), {code:"CERT_UNTRUSTED"}));
          socket.off("error", fail);
          finish(null, socket, lane);
        };
        socket.once("error", fail);
        socket.once("secureConnect", ready);
      }
      if (signal?.aborted) return abort();
      signal?.addEventListener("abort", abort, {once:true});
      hedge = setTimeout(() => start(1 - first), 500);
      start(first);
    };
  }

  async function useAlchemyKeepAlive(shared) {
    if (shared) alchemyTransport = shared;
    return alchemyTransport ??= defaultAlchemyTransport();
  }

  function defaultAlchemyTransport() {
    if (typeof process === "undefined" || !process.versions?.node ||
        process.env.ALCHEMY_TRANSPORT === "fetch" || process.env.NODE_USE_ENV_PROXY === "1" ||
        process.execArgv.includes("--use-env-proxy") || process.env.NODE_OPTIONS?.includes("--use-env-proxy"))
      return (...args) => globalThis.fetch(...args);
    // Concurrent first callers share the same in-flight initialization.
    return alchemyPool ??= createAlchemyPool();
  }

  async function createAlchemyPool() {
    const { Agent, request } = await import("node:https");
    const { isIP } = await import("node:net");
    const { createGunzip } = await import("node:zlib");
    const { pipeline } = await import("node:stream/promises");
    const { buffer } = await import("node:stream/consumers");
    const agent = new Agent({ keepAlive:true, maxSockets:8, maxFreeSockets:4, maxTotalSockets:32,
      scheduling:"lifo", timeout:30000 });
    const routes = process.env.ALCHEMY_INGRESS_IPS?.trim() || "45.113.1.228,140.235.39.200";
    if (routes.toLowerCase() !== "dns") {
      const ips = routes.split(",").map(x => x.trim());
      if (ips.length !== 2 || ips[0] === ips[1] || ips.some(ip => isIP(ip) !== 4))
        throw new Error("ALCHEMY_INGRESS_IPS requires two distinct IPv4 addresses");
      const { connect } = await import("node:tls");
      const dial = createIngressDialer(ips, connect);
      const ordinary = agent.createConnection.bind(agent);
      agent.createConnection = (opts, cb) =>
        opts.host === "alchemy.aiself.vip" && Number(opts.port) === 443 ? dial(opts, cb) : ordinary(opts, cb);
    }
    return (url, options) => {
      if (url.protocol !== "https:") return globalThis.fetch(url, options);
      return new Promise((resolve, reject) => {
        const start = performance.now();
        const timing = { utc:new Date().toISOString(), method:options.method, reused:false };
        let phase = "pool", since = start;
        function advance(next) {
          const now = performance.now();
          timing[phase + "_ms"] = Math.round(now - since);
          phase = next;
          since = now;
        }
        function trace(outcome) {
          if (process.env.ALCHEMY_NETWORK_TRACE !== "1") return;
          console.error(JSON.stringify({ ...timing, phase, outcome, total_ms:Math.round(performance.now()-start) }));
        }
        // One request only, including on a stale socket. Only retryRead may reconnect.
        const req = request(url, { agent, method:options.method, signal:options.signal,
          alchemySignal:options.signal,
          headers:{...options.headers, "Accept-Encoding":"gzip"} });
        let timer;
        req.once("socket", socket => {
          timing.reused = req.reusedSocket;
          if (socket.alchemyLane) timing.lane = socket.alchemyLane;
          if (!socket.connecting) return advance("headers");
          advance(isIP(url.hostname.replace(/^\[|\]$/g,"")) ? "tcp" : "dns");
          timer = setTimeout(() => req.destroy(Object.assign(new Error("Connect timeout"),
            {code:"ETIMEDOUT"})), 10000);
          if (phase === "dns") socket.once("lookup", err => { if (!err && phase === "dns") advance("tcp"); });
          socket.once("connect", () => advance("tls"));
          socket.once("secureConnect", () => { clearTimeout(timer); advance("headers"); });
        });
        req.once("error", err => {
          clearTimeout(timer);
          if (phase === "body") return;
          trace("error");
          reject(Object.assign(err, {networkPhase:err.networkPhase || (err.syscall === "connect" ? "tcp" : phase)}));
        });
        req.once("response", res => {
          clearTimeout(timer);
          advance("body");
          const status = res.statusCode;
          timing.status = status;
          res.once("close", () => trace(res.complete ? "ok" : "interrupted"));
          // Never follow Location with credentials. The caller checks status, body and proof.
          if (status >= 300 && status < 400 && options.redirect === "error") {
            res.destroy();
            reject(Object.assign(new Error("Unexpected redirect"), {code:"ALCHEMY_REDIRECT"}));
            return;
          }
          const body = () => res.headers["content-encoding"]?.toLowerCase() === "gzip"
            ? pipeline(res, createGunzip(), buffer) : buffer(res);
          resolve({ status, ok:status >= 200 && status < 300, headers:new Headers(res.headers),
            text:async () => new TextDecoder().decode(await body()), arrayBuffer:body,
            body:{cancel:async () => res.destroy()} });
        });
        req.end(options.body);
      });
    };
  }

  function networkEvidence(error, evidence) {
    const cause = error?.cause || error;
    const code = cause?.code;
    if (typeof code === "string" && /^(?:E(?:TIMEDOUT|CONNRESET|CONNREFUSED|PIPE|NOTFOUND|AI_AGAIN|HOSTUNREACH|NETUNREACH)|UND_ERR_(?:CONNECT_TIMEOUT|SOCKET)|ABORT_ERR|ALCHEMY_REDIRECT)$/.test(code))
      evidence.network_code = code;
    if (typeof code === "string" && /^(?:ERR_TLS_|ERR_SSL_|CERT_|UNABLE_TO_VERIFY_|UNABLE_TO_GET_ISSUER_|SELF_SIGNED_|DEPTH_ZERO_)/.test(code))
      evidence.network_code = "TLS_ERROR";
    const phase = error?.networkPhase;
    evidence.network_phase = evidence.http_status ? "body" : evidence.network_code === "TLS_ERROR" ? "tls"
      : ["pool","dns","tcp","tls","headers"].includes(phase) ? phase
      : cause?.syscall === "connect" ? "tcp" : cause?.syscall === "getaddrinfo" ? "dns" : "request";
  }

  function responseEvidence(response, evidence) {
    evidence.http_status = response.status;
    const type = response.headers.get("content-type")?.split(";")[0] || "";
    if (/^[\w+.-]+\/[\w+.-]+$/.test(type)) evidence.content_type = type;
    const requestId = response.headers.get("x-request-id");
    if (requestId && /^[\da-f-]{16,64}$/i.test(requestId)) evidence.request_id = requestId;
    const delay = response.headers.get("retry-after");
    if (delay && /^\d+$/.test(delay)) evidence.retry_after_seconds = Number(delay);
    else if (delay && Number.isFinite(Date.parse(delay)))
      evidence.retry_after_seconds = Math.max(0, Math.ceil((Date.parse(delay) - Date.now()) / 1000));
  }

  function transientRead(error) {
    const d = error.diagnostic;
    if (!d || error.result || d.stage === "settlement" ||
        ["check_settlement","fix_request","check_account","check_access","check_resource"].includes(d.action)) return false;
    if (["TLS_ERROR","ALCHEMY_REDIRECT"].includes(d.network_code)) return false;
    if (["original_image_invalid", "original_integrity_failed", "invalid_schema", "download_redirect",
         "v2_download_redirect", "original_verification_missing"].includes(d.code)) return false;
    if (d.http_status >= 400) return [408, 429, 502, 503, 504].includes(d.http_status);
    return ["network_error","timeout","body_interrupted","empty_response","invalid_json","html_response"].includes(d.code);
  }

  // A retry is always another read. The caller supplies only an immutable GET.
  async function retryRead(read, pendingReceipt = false) {
    const deadline = Date.now() + 120000;
    for (let n = 0; ; n++) {
      try { return await read(); }
      catch (error) {
        const d = error.diagnostic;
        const pending = pendingReceipt && d?.http_status === 404 && !error.result;
        if (n >= 8 || !(pending || transientRead(error))) throw error;
        const backoff = Math.min(8000, 250 * 2 ** n);
        const delay = Math.max(Math.round(backoff * (1 + Math.random() * 0.2)), Number(d.retry_after_seconds ?? 0) * 1000);
        if (!(delay <= 30000) || Date.now() + delay >= deadline) throw error;
        await new Promise(resolve => setTimeout(resolve, delay));
        if (Date.now() >= deadline) throw error;
      }
    }
  }

  async function submitOnce(send, lookup) {
    try { return await send(); }
    catch (error) {
      if (!transientRead(error) || error.diagnostic.http_status === 429) throw error;
      // The write may already have committed. Never invoke send() again.
      try { return await lookup(); }
      catch (readError) {
        if (readError.diagnostic?.http_status === 404) throw error;
        throw readError;
      }
    }
  }

  function requireHeaderKey(key) {
    if (typeof key !== "string" || !/^[\da-f]{8}-[\da-f]{4}-4[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/i.test(key))
      throw new Error("Missing or invalid Idempotency-Key. Check the original task.");
  }

  function imageChoices(product, options = {}) {
    const {count = 1, aspectRatio} = options;
    const limit = {v1:10, v2:8, v3:4, lab:4}[product];
    if (!Number.isSafeInteger(count) || count < 1 || count > limit)
      throw new Error("Expected an integer count from 1 to " + limit + ".");
    const sizes = {"1:1":"1024x1024","2:3":"1024x1536","3:2":"1536x1024","3:4":"1152x1536",
      "4:3":"1536x1152","4:5":"1280x1600","5:4":"1600x1280","9:16":"864x1536","16:9":"1536x864"};
    if (aspectRatio !== undefined && (typeof aspectRatio !== "string" || !Object.hasOwn(sizes, aspectRatio)))
      throw new Error("Choose an aspect ratio from " + Object.keys(sizes).join(", "));
    return {count, aspectRatio, size:sizes[aspectRatio]};
  }

  // Match the server's historical media-session wrapper exactly, once.
  function labId(id) {
    if (typeof id !== "string" || !/^(?!alk_|awb_)[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(id)) return null;
    return /^ses_lab_[A-Za-z0-9_-]+$/.test(id) ? id.slice(4) : id;
  }

  function labSessionId(data, expected) {
    const id = labId(data?.session?.id), variants = data?.session?.variants;
    if (!id || expected != null && labId(expected) !== id ||
        data.board?.session_id != null && labId(data.board.session_id) !== id ||
        variants != null && (!Array.isArray(variants) || variants.some(v =>
          !v || typeof v !== "object" || v.session_id != null && labId(v.session_id) !== id))) return null;
    return id;
  }

  // Large successful responses can bypass the optional gateway diagnostic.
  // Derive the action only from native state and locally constructed paths.
  function settlementAction(path, value, expected) {
    const task = value?.session || value;
    const held = row => row?.error?.detail?.state === "billing_finalization_paused";
    const valid = id => typeof id === "string" && /^(?!alk_|awb_)[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(id);
    const lab = "/api/lab/rare-style-explorer/sessions/";
    const v3 = "/api/v3/creative-agent/jobs/";
    let product, parent, target, read, resume;
    if (path.startsWith("/v1/") && task?.status === "generating" && held(task)) {
      product = "v1";
      parent = target = task.id;
      read = "/v1/image/jobs/" + parent;
      resume = read + "/resume";
    } else if (path.startsWith("/api/v2/")) {
      const run = Array.isArray(task?.generation_jobs);
      const jobs = (run ? task.generation_jobs : [task]).filter(j => j?.status === "failed" && held(j));
      if (!jobs.length) return null;
      if (jobs.length !== 1 || run && jobs[0].run_id != null && jobs[0].run_id !== task.run_id) return {};
      product = "v2";
      target = jobs[0].job_id;
      parent = run ? task.run_id : target;
      const job = "/api/v2/image/jobs/" + target;
      read = run ? "/api/v2/creative/runs/" + parent + "?view=compact" : job;
      resume = job + "/resume?settlement_only=true";
    } else if (path.startsWith("/api/lab/") && task?.status === "running") {
      const child = task.variants?.find(v => !["succeeded","failed"].includes(v.status));
      if (child?.status !== "running" || !held(child)) return null;
      product = "lab";
      parent = labSessionId(value, expected);
      if (!parent) return {};
      expected = parent;
      target = child.provider_metadata?.job_id;
      read = lab + parent;
      resume = read + "/resume?job_id=" + target;
    } else if (path.startsWith(v3) || path.startsWith("/api/v3/creative-agent/projects/")) {
      const bill = task?.metadata?.image_billing;
      if (bill?.status !== "pending" || bill.resume_required !== true) return null;
      product = "v3";
      parent = target = task.job_id;
      read = v3 + parent + "?read_only=true";
      resume = v3 + target + "/resume";
    } else return null;
    if (!valid(parent) || !valid(target) || expected && expected !== parent) return {};
    return { state: "billing_finalization_paused", product, task_id: parent, target_id: target,
      requires_confirmation: true, automatic_retry: false, method: "POST", resume_path: resume, status_path: read };
  }

  async function alchemyJson(baseUrl, apiKey, path, options = {}, validate = () => "") {
    const request = () => requestJson(baseUrl, apiKey, path, options, validate);
    return (options.method || "GET") === "GET" ? retryRead(request, options.pendingReceipt) : request();
  }

  async function requestJson(baseUrl, apiKey, path, options = {}, validate = () => "") {
    const base = new URL(baseUrl);
    const url = new URL(path, base);
    if (!apiKey || apiKey.trim() !== apiKey || /^Bearer\s/i.test(apiKey) || base.origin !== url.origin ||
        base.username || base.password || url.username || url.password ||
        url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname))) {
      throw new Error("Use the HTTPS Alchemy origin and your server-side ALCHEMY_API_KEY.");
    }
    const method = options.method || "GET";
    const stage = options.stage || (method === "GET" ? "query" : "submit");
    const timeout = AbortSignal.timeout(45000);
    const evidence = { stage, method, http_status: null };
    if (typeof options.taskId === "string" && /^(?!alk_|awb_)[a-zA-Z0-9_-]{1,160}$/.test(options.taskId)) {
      evidence.task_id = options.taskId;
    }
    function fail(code, message, info = {}, result) {
      const lookup = stage === "catalog" || path === "/api/access/capabilities" || path === "/api/access/balance";
      const hint = lookup ? clientText.lookup : stage.startsWith("upload") ? clientText.upload
        : method === "GET" ? clientText.read : clientText.submit;
      const d = { ...evidence, action: lookup || method === "GET" ? "retry_read" : "check_original", hint, ...info, code, message };
      const fields = Array.isArray(d.fields) ? d.fields.map(f => f.path + " " + f.reason) : [];
      const parts = [d.product, stage === d.stage ? stage : stage + "/" + d.stage,
        d.http_status ? "HTTP " + d.http_status : clientText.noResponse, code, d.network_phase, d.network_code, message, ...fields,
        d.content_type, d.bytes != null && d.bytes + " B", d.task_id && clientText.task + d.task_id,
        d.request_id && clientText.request + d.request_id, d.retry_after_seconds && d.retry_after_seconds + "s", d.hint];
      const error = new Error(parts.filter(Boolean).join(" · "));
      error.diagnostic = d;
      // Keep partial outputs accessible without logging the original prompt or response.
      if (result) Object.defineProperty(error, "result", { value: result });
      throw error;
    }
    let response, text;
    try {
      response = await alchemyFetch(url, { method, body: options.body, signal: timeout, redirect: "error",
        headers: { "Content-Type": "application/json", "Accept-Language": clientText.language, ...options.headers, Authorization: "Bearer " + apiKey } });
      responseEvidence(response, evidence);
      text = await response.text();
      evidence.bytes = new TextEncoder().encode(text).length;
    } catch (e) {
      networkEvidence(e, evidence);
      if (timeout.aborted || e.name === "TimeoutError" || evidence.network_code?.endsWith("TIMEOUT") || evidence.network_code === "ETIMEDOUT")
        fail("timeout", clientText.timeout);
      if (response) fail("body_interrupted", clientText.interrupted);
      fail("network_error", clientText.network);
    }
    if (!text.trim()) fail("empty_response", clientText.empty);
    let value;
    try { value = JSON.parse(text); }
    catch {
      if (/^\s*</.test(text)) fail("html_response", clientText.html);
      fail("invalid_json", clientText.invalidJson);
    }
    const d = value?.diagnostic;
    const variants = value?.session?.variants;
    if (response.ok && variants != null && (!Array.isArray(variants) || variants.some(v => !v || typeof v !== "object")))
      fail("invalid_schema", clientText.responseField + "session.variants");
    const hold = response.ok && settlementAction(url.pathname, value, options.taskId);
    if (hold || response.ok && d?.code === "billing_finalization_paused") {
      if (options.projectId && [value?.metadata?.project_id, value?.project_id].some(id => id != null && id !== options.projectId))
        fail("settlement_target_unverified", clientText.verify, { action:"check_original", stage:"settlement" });
      if (!hold?.target_id) fail("settlement_target_unverified", clientText.verify, { action:"check_original", stage:"settlement" });
      fail(hold.state, clientText.paused, { action:"check_settlement", stage:"settlement",
        product:hold.product, task_id:hold.task_id, settlement:hold,
        hint:"POST " + hold.resume_path + " → GET " + hold.status_path }, value);
    }
    // Older gateways could promote an individual failure to a session failure.
    const stillRunning = response.ok && ["running","queued"].includes(value?.session?.status)
      && value.session.variants?.some(v => v.status === "failed");
    if (d?.code && d.message && !(stillRunning && d.code !== "billing_finalization_paused")) {
      fail(d.code, d.message, d, response.ok ? value : undefined);
    }
    if (!response.ok) {
      const detail = value?.detail;
      const id = detail?.code || detail?.error_code;
      const code = typeof id === "string" && /^(?!alk_|awb_)[a-z][a-z0-9_]{1,64}$/.test(id) ? id : "http_error";
      const fields = Array.isArray(detail) ? detail.slice(0, 12).map(e => {
        const parts = Array.isArray(e?.loc) ? e.loc : [];
        const path = parts.slice(0, 12).filter(k => (typeof k === "string" &&
          /^(?!alk_|awb_|awt_|bearer|token)[a-z0-9_]{1,40}$/i.test(k)) || Number.isSafeInteger(k)).join(".") || "body";
        const bound = typeof e?.type === "string" && validationBound(e.type, e);
        if (bound) return {path, type:e.type, ...bound};
        return {path, reason:e?.type === "missing" ? clientText.missing : clientText.type};
      }) : [];
      const invalidKey = typeof detail === "string" && detail.startsWith("Idempotency-Key");
      const reason = invalidKey ? clientText.uuid : ({
        401: clientText.auth, 403: clientText.forbidden, 404: clientText.notFound,
        409: clientText.conflict, 413: clientText.large, 422: clientText.invalid,
        429: clientText.limit,
      })[response.status];
      fail(code, reason || clientText.failed, { fields });
    }
    if (!value || Array.isArray(value) || typeof value !== "object") fail("invalid_schema", clientText.object);
    const task = value.session || value;
    const state = task.status || task.state;
    if (["failed", "blocked", "blocked_by_policy", "cancelled", "canceled", "partial_success", "rejected", "provider_not_configured", "waiting_for_user", "partially_completed", "deleted", "scan_failed", "analysis_failed"].includes(state)) {
      fail("task_" + state, clientText.state + state + clientText.keep, { action: "check_original" }, value);
    }
    const missing = validate(value);
    if (missing) fail("invalid_schema", clientText.responseField + missing, {}, value);
    return value;
  }

  // The website and the ZIP use the same origin checks and diagnostics.
  function downloadError(evidence, code, message, action = "retry_read") {
    const d = { ...evidence, code, message, action, hint: clientText.resume };
    const error = new Error([d.product, d.stage, d.http_status ? "HTTP " + d.http_status : clientText.noResponse,
      code, d.network_phase, d.network_code, message, d.content_type, d.bytes != null && d.bytes + " B",
      d.task_id && clientText.task + d.task_id, d.output_id && clientText.output + d.output_id,
      d.request_id && clientText.request + d.request_id, d.retry_after_seconds && d.retry_after_seconds + "s",
      d.hint].filter(Boolean).join(" · "));
    error.diagnostic = d;
    return error;
  }

  function downloadEvidence(product, taskId) {
    const evidence = { product, stage: "download", method: "GET", http_status: null };
    if (typeof taskId === "string" && /^(?!alk_|awb_)[\w-]{1,160}$/.test(taskId)) evidence.task_id = taskId;
    return evidence;
  }

  function originalRequest(base, path, product, taskId) {
    const root = { v1: "/v1", v2: "/api/v2", v3: "/api/v3/creative-agent", lab: "/api/lab" }[product];
    const evidence = downloadEvidence(product, taskId);
    let url, origin;
    try {
      origin = new URL(base);
      if (typeof path === "string" && path) url = new URL(path, origin);
    } catch { /* Never log the URL parser's raw input. */ }
    const match = url?.pathname.startsWith(root + "/outputs/") &&
      /^\/outputs\/((?!alk_|awb_)[\w-]{1,160})\/download$/.exec(url.pathname.slice(root.length));
    if (!match || url.origin !== origin.origin || url.protocol !== "https:" || url.username || url.password) {
      throw downloadError(evidence, "invalid_download_url", clientText.downloadUrl, "check_resource");
    }
    evidence.output_id = match[1];
    // Use the primary origin even when reading a historical receipt.
    if (product === "v2") url.search = "?direct=true";
    url.hash = "";
    return { url, evidence };
  }

  // Validate the entire set before saving the first byte. Older responses
  // omit some IDs. A supplied ID must always agree with its parent and URL.
  function outputMismatch(base, product, parent, jobs) {
    const v2 = product === "v2", seen = new Map(), children = new Set();
    if (!Array.isArray(jobs) || !jobs.length) return "generation_jobs";
    for (const job of jobs) {
      if (!job || typeof job !== "object") return "job";
      const id = v2 ? job.job_id : job.id;
      if (v2 && job.run_id != null && job.run_id !== parent) return "generation_jobs[].run_id";
      if (v2 && job.status != null && job.status !== "completed") return "generation_jobs[].status";
      if (id != null && (typeof id !== "string" || !id || children.has(id))) return "job_id";
      if (id) children.add(id);
      if (!Array.isArray(job.outputs) || !job.outputs.length) return "outputs";
      for (const item of job.outputs) {
        if (!item || typeof item.url !== "string" || !item.url) return "outputs[].url";
        if (item.job_id != null && item.job_id !== id) return "outputs[].job_id";
        if (v2 && item.run_id != null && item.run_id !== parent) return "outputs[].run_id";
        const output = originalRequest(base, item.url, product, parent).evidence.output_id;
        const declared = v2 ? item.output_id : item.id;
        if (seen.has(output) && seen.get(output) !== job || declared != null && declared !== output) return "output_id / url";
        seen.set(output, job);
      }
    }
    return "";
  }

  async function downloadOriginal(key, { url, evidence: identity }) {
    const evidence = { ...identity };
    if (typeof key !== "string" || !key || key.trim() !== key || /^Bearer\s/i.test(key)) {
      throw downloadError(evidence, "invalid_authorization", clientText.auth, "check_access");
    }
    const timeout = AbortSignal.timeout(60000);
    let response, data;
    try {
      // Node's manual mode exposes the status without following the redirect.
      response = await alchemyFetch(url, { method: "GET", redirect: "manual", signal: timeout,
        headers: { Authorization: "Bearer " + key, "X-Alchemy-Verify-Original": "1", "Accept-Language": clientText.language } });
    } catch (e) {
      networkEvidence(e, evidence);
      if (timeout.aborted || e?.name === "TimeoutError" || evidence.network_code?.endsWith("TIMEOUT") || evidence.network_code === "ETIMEDOUT")
        throw downloadError(evidence, "timeout", clientText.downloadTimeout);
      throw downloadError(evidence, "network_error", clientText.network);
    }
    responseEvidence(response, evidence);
    if (response.status >= 300 && response.status < 400) {
      await response.body?.cancel().catch(() => {});
      throw downloadError(evidence, "download_redirect", clientText.redirect);
    }
    try {
      data = Buffer.from(await response.arrayBuffer());
    } catch (e) {
      networkEvidence(e, evidence);
      if (timeout.aborted || e?.name === "TimeoutError") throw downloadError(evidence, "timeout", clientText.downloadTimeout);
      throw downloadError(evidence, "body_interrupted", clientText.interrupted);
    }
    evidence.bytes = data.length;
    const length = response.headers.get("content-length");
    const encoded = (response.headers.get("content-encoding") || "identity").toLowerCase() !== "identity";
    if (response.status === 206 || response.headers.has("content-range") ||
        (!encoded && length !== null && (!/^\d+$/.test(length) || Number(length) !== data.length))) {
      throw downloadError(evidence, "body_interrupted", clientText.interrupted);
    }
    if (/^\s*</.test(data.toString("utf8", 0, 128))) {
      throw downloadError(evidence, "html_response", clientText.html);
    }
    if (!response.ok) {
      // Error bodies and Location may contain private data. Keep only a short code.
      let value;
      if (data.length <= 65536) {
        try { value = JSON.parse(data.toString("utf8")); } catch { /* Non-JSON gateway error. */ }
      }
      const id = value?.diagnostic?.code || value?.detail?.error_code || value?.detail?.code;
      const code = typeof id === "string" && /^(?!alk_|awb_)[a-z][a-z0-9_]{1,64}$/.test(id) ? id : "http_error";
      const reason = code === "v2_download_redirect" ? clientText.redirect :
        code === "original_image_invalid" ? clientText.integrity : ({
        401: clientText.auth, 403: clientText.forbidden, 404: clientText.notFound, 429: clientText.limit,
        504: clientText.downloadTimeout,
      })[response.status];
      const action = ({ 401: "check_access", 403: "check_access", 404: "check_resource" })[response.status];
      throw downloadError(evidence, code, reason || clientText.downloadFailed, action);
    }
    if (!data.length) throw downloadError(evidence, "empty_response", clientText.empty);
    const ext = data.subarray(0, 8).toString("hex") === "89504e470d0a1a0a" ? "png"
      : data.subarray(0, 3).toString("hex") === "ffd8ff" ? "jpg"
      : data.toString("ascii", 0, 4) === "RIFF" && data.toString("ascii", 8, 12) === "WEBP" ? "webp" : "";
    const complete = ext === "png" ? data.subarray(-12).toString("hex") === "0000000049454e44ae426082"
      : ext === "jpg" ? data.subarray(-2).toString("hex") === "ffd9"
      : ext === "webp" && data.readUInt32LE(4) === data.length - 8;
    if (!complete) throw downloadError(evidence, "invalid_image", clientText.badImage);
    const size = response.headers.get("X-Alchemy-Original-Bytes");
    const digest = response.headers.get("X-Alchemy-Original-SHA256");
    if (!size || !digest) throw downloadError(evidence, "original_verification_missing", clientText.missingProof);
    const { createHash } = await import("node:crypto");
    if (response.status !== 200 || size !== String(data.length) || digest !== createHash("sha256").update(data).digest("hex")) {
      throw downloadError(evidence, "original_integrity_failed", clientText.integrity);
    }
    return { data, ext };
  }

  async function publishOriginal(file, data) {
    const temporary = file + "." + randomUUID() + ".part";
    const handle = await open(temporary, "wx", 0o600);
    try {
      try {
        await handle.writeFile(data);
        await handle.sync();
      } finally {
        await handle.close();
      }
      if (!(await readFile(temporary)).equals(data)) throw new Error("short write");
      // A hard link publishes the checked file atomically without replacing a racing writer.
      try {
        await link(temporary, file);
        return true;
      } catch (e) {
        if (e.code !== "EEXIST") throw e;
        const stat = await lstat(file);
        return stat.isFile() && stat.size === data.length && (await readFile(file)).equals(data);
      }
    } finally {
      await unlink(temporary);
    }
  }

  async function saveImages(base, key, paths, prefix, product = "v3", taskId) {
    if (!paths.length) throw downloadError(downloadEvidence(product, taskId), "missing_image", clientText.noImages, "check_original");
    const files = [];
    const seen = new Set();
    const requests = paths.map(path => originalRequest(base, path, product, taskId));
    for (const request of requests) {
      if (seen.has(request.evidence.output_id)) continue;
      seen.add(request.evidence.output_id);
      const { data, ext } = await retryRead(() => downloadOriginal(key, request));
      const file = prefix + "-" + (files.length + 1) + "." + ext;
      const saved = await publishOriginal(file, data).catch(() => {
        throw downloadError(request.evidence, "file_write_failed", clientText.fileWrite, "check_file");
      });
      if (!saved) throw downloadError(request.evidence, "file_conflict", clientText.fileConflict, "check_file");
      files.push(file);
    }
    return files;
  }

  function apiGenerationExample(origin) {
    const en = globalThis.document?.documentElement?.lang === "en";
    return `// ${en ? "Node.js 18+. Save as v3.mjs. Offline by default. Only --generate permits a billable submission." : "Node.js 18+。保存为 v3.mjs，默认不联网。仅 --generate 允许提交付费任务。"}
// ${en ? "Save as a UTF-8 .mjs file and run with Node.js. By default, alchemy-v3-task.json is saved next to this script." : "保存为 UTF-8 的 .mjs 文件，再用 node 运行。默认在脚本旁保存 alchemy-v3-task.json。"}
// ${en ? "Read only: node v3.mjs --resume task.json. Paid: node v3.mjs --generate task.json. Reuse the original file." : "只读查询用 node v3.mjs --resume task.json。付费运行用 node v3.mjs --generate task.json。重试沿用原文件。"}
import { randomUUID } from "node:crypto";
import { link, lstat, open, readFile, unlink, writeFile } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

export const BASE_URL = ${JSON.stringify(origin)};
// ${en ? "Set ALCHEMY_API_KEY in your server environment. Do not put it into the script." : "请先在服务端配置环境变量 ALCHEMY_API_KEY，勿将密钥写入脚本。"}
const sample = "A clean studio product image of a red apple on a white ceramic plate";
${requestSource(en, true)}
${publishOriginal.toString()}
${saveImages.toString()}
export { alchemyJson, saveImages, imageChoices, outputMismatch, originalRequest, labId, labSessionId };
// Server-side inventory only. Never use account history to infer a customer or a missing receipt.
export async function readHistoryPage(key, product, {limit=50, offset=0} = {}) {
  const path = product === "v1" ? "/v1/image/history" : product === "lab" ? "/api/lab/history" : null;
  if (!path || !Number.isSafeInteger(limit) || limit < 1 || limit > 1000 ||
      !Number.isSafeInteger(offset) || offset < 0) throw new Error("invalid_history_page · " + clientText.invalid);
  const {items,total} = await alchemyJson(BASE_URL, key, path+"?limit="+limit+"&offset="+offset,
    {stage:"catalog"}, data => {
      if (!Number.isSafeInteger(data.total) || data.total < 0 || !Array.isArray(data.items)) return "items / total";
      const n = data.items.length;
      if (n > Math.min(limit, Math.max(0, data.total-offset)) || (!n && offset < data.total)) return "items / total";
      return data.items.every(item => typeof item?.id === "string" && item.id) ? "" : "items[].id";
    });
  const next = offset + items.length;
  return {items, total, nextOffset:next < total ? next : null};
}
export function readOriginal(key, path, product, taskId) {
  const request = originalRequest(BASE_URL, path, product, taskId);
  return retryRead(() => downloadOriginal(key, request));
}

export async function runV3({ mode, taskFile, apiKey: API_KEY, prompt: PROMPT = sample, assetIds = [], verifiedAccount, allowNew = true, options, recovered, directoryKeys, checkDirectory }) {
  if (!["--generate", "--resume"].includes(mode)) throw new Error("Choose --resume or --generate explicitly.");
  const call = (path, options, validate) => alchemyJson(BASE_URL, API_KEY, path, options, validate);
  // The kit has already checked this account before preparing a reference upload.
  const account = verifiedAccount ?? await call("/api/access/capabilities");
  if (!account.user_id || !account.surfaces?.includes("v3")) throw new Error("Check V3 access at /api-access.");
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  let task, fresh = false;
  try {
    // A private kit migration reuses only the snapshot just verified. Never reopen another receipt.
    if (recovered) {
      if (mode !== "--resume" || allowNew || !verifiedAccount || recovered.verified?.product !== "v3" ||
          recovered.verified.verified !== true || recovered.verified.proof !== "key" ||
          recovered.verified.operation_id !== recovered.receipt.data.operationId || !recovered.verified.task_id ||
          recovered.verified.parent_id !== recovered.project.data || recovered.verified.task_id !== recovered.receipt.data.jobId ||
          recovered.request.owner != null && recovered.request.owner !== account.user_id)
        throw new Error("Unverified V3 order.");
      task = { ...recovered.request, owner: account.user_id };
    } else task = JSON.parse(await readFile(taskFile, "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT" || mode !== "--generate" || !allowNew) throw error;
    const { count, size } = imageChoices("v3", options);
    const metadata = { require_real_images: true, requested_image_count: count,
      ...(size ? {requested_image_size:size} : {}) };
    task = {
      baseUrl: BASE_URL, owner: account.user_id,
      projectKey: directoryKeys?.projectKey ?? randomUUID(),
      projectBody: JSON.stringify({
        user_goal: PROMPT,
        title: "${en ? "API image example" : "API \\u751f\\u56fe\\u793a\\u4f8b"}",
        primary_template_id: "general_template", uploaded_asset_ids: assetIds,
      }),
      jobKey: directoryKeys?.jobKey ?? randomUUID(),
      jobBody: JSON.stringify({
        user_input: PROMPT,
        template_id: "general_template", uploaded_asset_ids: assetIds,
        metadata, auto_generate: { quality_mode: "standard", metadata }
      }),
    };
    await writeFile(taskFile, JSON.stringify(task, null, 2), { flag: "wx", mode: 0o600 });
    fresh = true;
  }
  if (task.baseUrl !== BASE_URL || task.owner !== account.user_id || !task.projectKey || !task.jobKey || !task.projectBody || !task.jobBody) throw new Error("${en ? "Use the original service URL and task file" : "请使用原服务地址和任务文件"}");

  // ${en ? "Reuse each confirmed receipt. Never select the newest project job." : "回执保存后只查询原操作，项目里的其他任务互不影响。"}
  async function receipt(suffix, key, send, recover, valid) {
    const path = typeof taskFile === "string" ? taskFile + suffix : new URL(taskFile.href + suffix);
    let saved;
    try { saved = recovered ? (suffix === ".project" ? recovered.project : recovered.receipt) : JSON.parse(await readFile(path, "utf8")); }
    catch (e) {
      if (e.code !== "ENOENT") throw e;
      saved = { key, data: fresh ? await submitOnce(send, () => recover(true)) : await recover(false) };
      if (!valid(saved.data)) throw new Error("Invalid receipt. Check the original task.");
      await writeFile(path, JSON.stringify(saved), { flag: "wx", mode: 0o600 });
    }
    if (saved.key !== key || !valid(saved.data)) throw new Error("Receipt mismatch. Check the original task.");
    return saved.data;
  }
  const id = x => typeof x === "string" && /^(?!alk_|awb_)[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}$/.test(x);
  if (checkDirectory) await checkDirectory(task);
  // 1. ${en ? "Create or resume the project" : "创建或恢复项目"}
  const projectId = await receipt(".project", task.projectKey, async () => {
    const created = await call("/api/v3/creative-agent/projects", {
      method: "POST", stage: "project",
      headers: { "Idempotency-Key": task.projectKey }, body: task.projectBody,
    }, data => id(data.project?.project_id) ? "" : "project.project_id");
    return created.project.project_id;
  }, async pendingReceipt => {
    const result = await call("/api/v3/creative-agent/project-submissions/" + encodeURIComponent(task.projectKey),
      { stage: "receipt", pendingReceipt }, d => id(d.project_id) ? "" : "project_id");
    return result.project_id;
  }, id);
  // 2. ${en ? "Submit or resume one generation" : "提交或恢复生图任务"}
  if (checkDirectory) await checkDirectory(task, projectId);
  const root = "/api/v3/creative-agent";
  const project = root + "/projects/" + projectId;
  // Older servers and .job files use "" before the planner assigns a job.
  // Never trim, coerce or discard a malformed nonempty ID.
  const pending = value => value == null || value === "";
  const jobReceipt = (operationId, jobId) => ({
    projectId, operationId, ...(!pending(jobId) ? { jobId } : {}),
  });
  function mismatch(data, operationId, jobId) {
    for (const source of [data, data?.metadata, data?.metadata?.current_operation]) {
      if (source?.project_id != null && source.project_id !== projectId) return "project_id";
      if (operationId && source?.operation_id != null && source.operation_id !== operationId) return "operation_id";
      if (jobId && source?.job_id != null && source.job_id !== jobId) return "job_id";
    }
    return "";
  }
  const lookup = (operationId, jobId, pendingReceipt) => call(project + "/job-submissions/" + encodeURIComponent(task.jobKey),
    { stage: "receipt", pendingReceipt }, d => d.project_id === projectId && id(d.operation_id)
      && (pending(d.job_id) || id(d.job_id)) && (!operationId || d.operation_id === operationId)
      && (!jobId || d.job_id === jobId) ? "" : "project_id / operation_id / job_id");
  let paused;
  const accepted = await receipt(".job", task.jobKey, async () => {
    const result = await call(project + "/jobs", {
      method: "POST", stage: "submit",
      headers: { "Idempotency-Key": task.jobKey }, body: task.jobBody, projectId,
    }, data => {
      const op = data.metadata?.current_operation;
      return mismatch(data, op?.operation_id, data.job_id) || mismatch(op, op?.operation_id, data.job_id)
        || (id(data.job_id) || id(op?.operation_id) ? "" : "job_id / operation_id");
    })
      .catch(error => {
        if (!error.diagnostic?.settlement || !id(error.result?.job_id)) throw error;
        paused = error;
        return error.result;
      });
    return jobReceipt(result.metadata?.current_operation?.operation_id, result.job_id);
  }, async pendingReceipt => {
    const result = await lookup(undefined, undefined, pendingReceipt);
    return jobReceipt(result.operation_id, result.job_id);
  }, r => r?.projectId === projectId && (id(r.jobId) || id(r.operationId))
    && (pending(r.jobId) || id(r.jobId)) && (r.operationId == null || id(r.operationId)));
  if (paused) throw paused;
  let jobId = id(accepted.jobId) ? accepted.jobId : null;
  console.log("project", projectId, "operation", accepted.operationId || "-", "job", jobId || "-");
  // 3. ${en ? "Only follow this operation. Stop polling after 20 minutes." : "只跟踪本次操作，20 分钟后停止轮询。"}
  const deadline = Date.now() + 1200000;
  while (Date.now() < deadline) {
    if (!jobId) {
      const op = await call(project + "/planning-operations/" + accepted.operationId, { stage: "planning", taskId: accepted.operationId },
        d => mismatch(d, accepted.operationId)
          || (!id(d.job_id) && (d.terminal || d.state !== "planning" || !pending(d.job_id)) ? "operation.job_id / state" : ""));
      // A legacy operation without its ID must be corroborated by the original key.
      const verified = op.operation_id == null ? await lookup(accepted.operationId, op.job_id) : op;
      if (!id(verified.job_id)) { await wait(5000); continue; }
      jobId = verified.job_id;
    }
    const jobPath = root + "/jobs/" + jobId;
    const job = await call(jobPath + "?read_only=true&view=compact", { stage: "generation", taskId: jobId, projectId },
      d => mismatch(d, accepted.operationId, jobId) || (d.job_id === jobId && d.status ? "" : "job_id / status"));
    console.log("job", jobId, job.status);
    if (job.metadata?.delivery_settling || job.metadata?.image_billing?.status === "pending") {
      await wait(5000);
      continue;
    }
    if (["generated", "selected", "completed"].includes(job.status)) {
      const paths = [];
      await call(jobPath + "/export", { stage: "export", taskId: jobId }, d => {
        const conflict = mismatch(d, accepted.operationId, jobId) || mismatch(d.manifest, accepted.operationId, jobId);
        if (conflict) return conflict;
        const images = d.manifest?.generated_assets;
        if (!Array.isArray(images) || !images.length) return "manifest.generated_assets[0].download_url";
        const seen = new Set();
        for (const asset of images) {
          const wrong = mismatch(asset, accepted.operationId, jobId);
          if (wrong) return wrong;
          const { url, evidence } = originalRequest(BASE_URL, asset?.download_url, "v3", jobId);
          if (!id(evidence.output_id) || seen.has(evidence.output_id)
              || asset.output_id != null && asset.output_id !== evidence.output_id) return "output_id / download_url";
          seen.add(evidence.output_id);
          paths.push(url.href);
        }
        return "";
      });
      return saveImages(BASE_URL, API_KEY, paths, taskFile + ".image", "v3", jobId);
    }
    await wait(5000);
  }
  throw new Error("${en ? "Polling stopped. Reuse the same task file to continue." : "轮询已停止。保留任务文件，继续查询原任务。"}");
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [mode, name, ...extra] = process.argv.slice(2);
  if (!["--generate", "--resume"].includes(mode) || extra.length || name === "" || name?.startsWith("-")) {
    console.log("No request sent. --resume is read only. Only --generate can incur charges.${en ? "" : " 用 --resume 查原任务。只有 --generate 才允许付费生图。"}");
    if (mode) process.exitCode = 1;
  } else {
    const taskFile = name || fileURLToPath(new URL("./alchemy-v3-task.json", import.meta.url));
    try {
      await useAlchemyKeepAlive();
      const files = await runV3({ mode, taskFile, apiKey: process.env.ALCHEMY_API_KEY });
      console.log("Saved", ...files);
    } catch (e) { console.error(e.message); process.exitCode = 1; }
  }
}`;
  }

  globalThis.AlchemyDeveloper = Object.freeze({ apiGenerationExample, alchemyJson, settlementAction, labId, labSessionId, displayBound });
  for (const name of ["v2-api-submit-example", "v1-lab-api-submit-example"]) {
    const code = globalThis.document?.getElementById(name);
    if (!code) continue;
    const example = code.textContent;
    const render = () => {
      code.textContent = example + "\n\n" + requestSource(document.documentElement?.lang === "en", name === "v2-api-submit-example");
    };
    render();
    if (document.documentElement) {
      new MutationObserver(render).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    }
  }
})();
