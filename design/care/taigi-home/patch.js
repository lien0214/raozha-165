// 台語標註：客戶端的大標與按鈕下面加台語（漢字＋台羅）。行員端的建議問句也附台語說法。
// 這是「文字內容」的改動：選中後要在 apps/web 實作（雙語字串表），台羅需母語者校對。
(() => {
  const C = {
    "同意錄音": "同意錄音 tông-ì lo̍k-im",
    "不同意": "毋同意 m̄ tông-ì",
    "我看完了": "我看了矣 guá khuànn-liáu--ah",
    "歡迎光臨": "歡迎光臨 huan-gîng kong-lîm",
    "這筆交易已經取消": "這筆交易已經取消 tsit pit kau-i̍k í-king tshú-siau",
    "行員正在為您服務": "行員當咧為你服務 hâng-goân tng-leh uī lí ho̍k-bū",
  };
  const T = {
    // 行員端：建議問句的台語說法（行員可以直接用台語問）
    "請問這筆錢要做什麼用的呢？": "這筆錢欲創啥物用的？",
    "這件事是誰跟您說的？對方怎麼聯絡您的？": "這件代誌是啥人共你講的？伊按怎佮你聯絡？",
    "要不要先打給家人問一下？用您原本存的號碼就好。": "欲先敲予厝內的人問看覓無？用你原本存的號碼就好。",
  };
  const add = (el, text) => {
    if (el.querySelector(".tl")) return;
    const s = document.createElement("span");
    s.className = "tl";
    s.lang = "nan-Latn-TW";
    s.textContent = text;
    el.appendChild(s);
  };
  if (document.body.classList.contains("customer")) {
    for (const el of document.querySelectorAll(".bottom .btn, .lead h1, h1")) {
      const k = Object.keys(C).find((x) => el.textContent.trim().startsWith(x));
      if (k) add(el, C[k]);
    }
    if (/錄音/.test(document.querySelector(".lead h1")?.textContent ?? ""))
      add(document.querySelector(".lead h1"), "為著保障你的權益，這擺服務會錄音");
  } else {
    for (const el of document.querySelectorAll(".asknext span, .donow h1")) {
      const raw = el.textContent.replace(/[「」]/g, "").trim();
      if (T[raw]) add(el, `台語：${T[raw]}`);
    }
  }
})();
