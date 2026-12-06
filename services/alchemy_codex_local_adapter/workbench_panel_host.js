function connectWorkbenchPanel(samples) {
  const pending = new Map();
  let sequence = 0;

  window.addEventListener("message", ({ source, data }) => {
    if (source !== window.parent || data?.jsonrpc !== "2.0" || !pending.has(data.id)) return;
    const { method, resolve, reject, timeout } = pending.get(data.id);
    pending.delete(data.id);
    clearTimeout(timeout);
    if (data.error) {
      const unavailable = method === "ui/message" && /^the composer is unavailable\.?$/i.test(data.error.message);
      reject(new Error(unavailable
        ? "当前无法写入草稿。请点击右上角「退出全屏视图」，切回会话和工作台并排显示，再点「带到 Codex」。"
        : "Codex 未能完成操作。"));
    } else {
      resolve(data.result);
    }
  });

  function call(method, params) {
    return new Promise((resolve, reject) => {
      const id = ++sequence;
      const timeout = setTimeout(() => {
        pending.delete(id);
        reject(new Error("Codex 桌面端响应超时。"));
      }, 25000);
      pending.set(id, { method, resolve, reject, timeout });
      window.parent.postMessage({ jsonrpc: "2.0", id, method, params }, "*");
    });
  }

  const ready = (async () => {
    if (window.parent === window) throw new Error("请从当前 Codex 会话打开选图工作台。");
    const hello = await call("ui/initialize", {
      appInfo: { name: "Alchemy 选图工作台", version: "1.0.0" },
      appCapabilities: {},
      protocolVersion: "2026-01-26",
    });
    window.parent.postMessage({ jsonrpc: "2.0", method: "ui/notifications/initialized", params: {} }, "*");
    const capabilities = hello?.hostCapabilities;
    if (!capabilities?.message?.text || !Object.hasOwn(capabilities.experimental || {}, "openai/message")) {
      throw new Error("当前 Codex 客户端未提供写入未发送草稿的权限。");
    }
  })();

  return {
    sample: (name) => samples[name] || "",
    async openSource(url) {
      await ready;
      return call("ui/open-link", { url });
    },
    async request(path, body) {
      await ready;
      const args = body ? { path, body } : { path };
      const result = await call("tools/call", { name: "alchemy_workbench_catalog", arguments: args });
      const record = result?.content?.find((entry) => entry.type === "text");
      if (!record) throw new Error("无法读取此目录，请检查 Alchemy API Key。");
      const payload = JSON.parse(record.text);
      if (result.isError) {
        const error = new Error("无法读取此目录，请检查 Alchemy API Key。");
        error.status = payload.http_status;
        throw error;
      }
      return Response.json(payload);
    },
    async stageDraft(text) {
      await ready;
      const result = await call("ui/message", {
        role: "user",
        content: [{ type: "text", text }],
        _meta: { "openai/message": { target: "active", send: false } },
      });
      if (result?.isError) throw new Error("Codex 拒绝了草稿写入。");
    },
  };
}
