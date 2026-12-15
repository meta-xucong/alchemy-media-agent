// The task surfaces keep polling their original IDs. No read can send a debit.
(() => {
  const rows = new Map();
  let panel;
  const held = item => item?.error?.detail?.state === "billing_finalization_paused";
  const english = () => document.documentElement.lang === "en";

  function target(product, data) {
    if (product === "V2") {
      const job = data.generation_jobs?.find(item => item.status === "failed" && held(item));
      if (job?.job_id) return ["/image/jobs/" + encodeURIComponent(job.job_id), job.error.detail.reason];
    } else if (product === "V3") {
      const bill = data.metadata?.image_billing;
      if (bill?.status === "pending" && bill.resume_required) {
        return ["/jobs/" + encodeURIComponent(data.job_id), bill.code];
      }
    } else if (product === "V1" && data.status === "generating" && held(data)) {
      return ["/v1/image/jobs/" + encodeURIComponent(data.id), data.error.detail.reason];
    } else if (product === "Lab" && data.status === "running") {
      const child = data.variants?.find(item => item.status === "running" && held(item));
      if (child) return ["/api/lab/rare-style-explorer/sessions/" + encodeURIComponent(data.id), child.error.detail.reason];
    }
    return null;
  }

  globalThis.syncAlchemySettlement = function(product, data, send) {
    const id = data?.run_id || data?.job_id || data?.id;
    if (!id) return false;
    const key = product + "/" + id;
    const action = target(product, data);
    const previous = rows.get(key);
    if (!action || (previous && previous.path !== action[0])) {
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
      const item = { row, message, button, path: action[0] };
      rows.set(key, item);
      const owner = getVeyraToken();
      button.onclick = async () => {
        if (rows.get(key) !== item || button.disabled || owner !== getVeyraToken()) return;
        button.disabled = true;
        try {
          await send(item.path + "/resume", { method: "POST" });
        } catch {
          message.textContent = english() ? "Check the original task before trying again." : "请先核对原任务的结算状态。";
        } finally {
          button.disabled = false;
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
