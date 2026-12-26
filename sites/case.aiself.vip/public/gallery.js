const cases = document.querySelectorAll(".case");
const total = document.querySelector("#total");
total.textContent = String(cases.length).padStart(2, "0");
total.hidden = false;

const views = document.querySelector(".views");
const viewButtons = views.querySelectorAll("button");
function setView(view) {
  document.querySelector(".gallery").classList.toggle("list", view === "list");
  for (const button of viewButtons) {
    button.setAttribute("aria-pressed", String(button.dataset.view === view));
  }
}
views.hidden = false;
for (const button of viewButtons) {
  button.addEventListener("click", () => setView(button.dataset.view));
}

const dialog = document.querySelector("dialog");
const address = dialog.querySelector("input");
const copy = dialog.querySelector("#copy");
const qr = dialog.querySelector("#qr");
const save = dialog.querySelector("#save");

for (const button of document.querySelectorAll("[data-share]")) {
  button.hidden = false;
  button.addEventListener("click", () => {
    const card = button.closest(".case");
    const title = card ? card.querySelector("h2").textContent : "许聪的 AI 作品集";
    const path = card ? card.querySelector(".open").getAttribute("href") : "./";
    const url = new URL(path, document.querySelector("link[rel=canonical]").href);
    if (!dialog.showModal) {
      window.prompt("复制链接分享", url.href);
      return;
    }
    dialog.querySelector("h2").textContent = title;
    qr.src = path + "qr.png";
    qr.alt = title + "二维码";
    save.href = qr.src;
    save.download = title + ".png";
    address.value = url.href;
    copy.textContent = "复制链接";
    dialog.showModal();
  });
}

address.addEventListener("click", () => address.select());
copy.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(address.value);
    copy.textContent = "链接已复制";
  } catch {
    address.focus();
    address.select();
    copy.textContent = "请手动复制上方链接";
  }
});
dialog.addEventListener("click", (event) => {
  if (event.target !== dialog) return;
  const bounds = dialog.getBoundingClientRect();
  if (event.clientX < bounds.left || event.clientX > bounds.right ||
      event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
});
