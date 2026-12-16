// A paused settlement waits for a user action. Waking a waiter only re-reads its original ID.
(() => {
  const rows = new Map();
  let panel;
  const held = item => item?.error?.detail?.state === "billing_finalization_paused";
  const english = () => document.documentElement.lang === "en";

  function target(product, data) {
    if (product === "V2") {
      const paused = data.generation_jobs?.filter(item => item.status === "failed" && held(item));
      const job = paused?.length === 1 && paused[0];
      if (job?.job_id && (!job.run_id || job.run_id === data.run_id))
        return ["/image/jobs/" + encodeURIComponent(job.job_id) + "/resume?settlement_only=true", job.error.detail.reason];
    } else if (product === "V3") {
      const bill = data.metadata?.image_billing;
      if (data.job_id && bill?.status === "pending" && bill.resume_required === true) {
        return ["/jobs/" + encodeURIComponent(data.job_id) + "/resume", bill.code];
      }
    } else if (product === "V1" && data.status === "generating" && held(data)) {
      return ["/v1/image/jobs/" + encodeURIComponent(data.id) + "/resume", data.error.detail.reason];
    } else if (product === "Lab" && data.status === "running") {
      const child = data.variants?.find(item => !["succeeded","failed"].includes(item.status));
      if (child?.status === "running" && held(child)) {
        const id = child.provider_metadata?.job_id;
        if (id || data.variants.length === 1)
          return ["/api/lab/rare-style-explorer/sessions/" + encodeURIComponent(data.id) + "/resume"
            + (id ? "?job_id=" + encodeURIComponent(id) : ""), child.error.detail.reason];
      }
    }
    return null;
  }

  globalThis.waitForAlchemySettlement = (product, data) =>
    rows.get(product + "/" + (data.run_id || data.job_id || data.id))?.waiting;

  globalThis.syncAlchemySettlement = function(product, data, send) {
    const id = data?.run_id || data?.job_id || data?.id;
    if (!id) return false;
    const key = product + "/" + id;
    const action = target(product, data);
    const previous = rows.get(key);
    if (!action || (previous && (previous.path !== action[0] || previous.owner !== getVeyraToken() || previous.checked))) {
      previous?.wake();
      previous?.row.remove();
      rows.delete(key);
      if (!rows.size && panel) {
        panel.remove();
        panel = null;
      }
    }
    if (!action) return false;
    if (!panel) {
      panel = document.createElement("aside");
      panel.className = "global-toast";
      panel.setAttribute("aria-live", "polite");
      Object.assign(panel.style, { borderRadius: "16px", maxHeight: "40vh", overflowY: "auto" });
      document.body.append(panel);
    }
    if (!rows.has(key)) {
      const row = document.createElement("div");
      Object.assign(row.style, { display: "flex", gap: "12px", alignItems: "center", padding: "4px" });
      const message = document.createElement("span");
      const button = document.createElement("button");
      button.type = "button";
      Object.assign(button.style, { flex: "none", minHeight: "44px", padding: "0 12px" });
      row.append(message, button);
      panel.append(row);
      const owner = getVeyraToken();
      const item = { row, message, button, path: action[0], owner };
      item.waiting = new Promise(resolve => { item.wake = resolve; });
      rows.set(key, item);
      function recheck() {
        if (rows.get(key) !== item || button.disabled || owner !== getVeyraToken()) return;
        button.disabled = true;
        item.checked = true;
        item.wake();
      }
      // V2 already offers its own "Check again" beside the saved receipt.
      if (product !== "V2") {
        const check = document.createElement("button");
        check.type = "button";
        check.textContent = english() ? "Check" : "刷新";
        check.onclick = recheck;
        row.append(check);
      }
      button.onclick = async () => {
        if (rows.get(key) !== item || button.disabled || owner !== getVeyraToken()) return;
        button.disabled = true;
        try {
          await send(item.path, { method: "POST" });
          message.textContent = english() ? "Check the original task for the result." : "请刷新原任务查看结算结果。";
        } catch {
          message.textContent = english() ? "Check the original task before trying again." : "请先核对原任务的结算状态。";
        } finally {
          item.checked = true;
          item.wake();
        }
      };
    }
    const {message, button} = rows.get(key);
    const topUp = ["user_balance_insufficient", "insufficient_balance"].includes(action[1]);
    message.textContent = product + " · " + (english()
      ? (topUp ? "Images saved. Top up first." : "Images saved. Payment paused.")
      : (topUp ? "图片已保留，请先补足积分。" : "图片已保留，结算已暂停。"));
    button.textContent = english() ? "Resume settlement" : "继续结算";
    return true;
  };
})();
