// 強度號誌：讀出目前的提問強度（.level-chip.l0～l3），寫到 body[data-level]，
// 讓整個工作台的色帶、框線跟著變；強度標籤旁邊加 4 格刻度（L0～L3，走過的變深色）。
// 這是行為上的改動：選中後在 apps/web 的 TellerApp 把 level 放到最外層的 data-level。
(() => {
  if (!document.body.classList.contains("teller")) return;
  const chip = document.querySelector(".level-chip");
  const m = chip?.className.match(/\bl([0-3])\b/);
  const lv = m ? Number(m[1]) : 0;
  document.body.dataset.level = String(lv);
  if (!chip || chip.nextElementSibling?.classList.contains("lv-legend")) return;
  const legend = document.createElement("span");
  legend.className = "lv-legend";
  legend.setAttribute("aria-hidden", "true");
  for (let k = 0; k <= 3; k++) {
    const i = document.createElement("i");
    if (k === lv) i.className = "on";
    else if (k < lv) i.className = "past";
    legend.appendChild(i);
  }
  chip.after(legend);
})();
