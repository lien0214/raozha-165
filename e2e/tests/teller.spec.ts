import { type Browser, expect, type Page, test } from "@playwright/test";

/* 真實流程：行員、客戶（、主管）各開一個瀏覽器（獨立 context），透過 api 的 WebSocket 同步。
   每個測試用自己的櫃台代號，互不干擾。音訊用模擬麥克風（文字輸入）代替。 */

let n = 0;
async function open(browser: Browser, path: string, counter: string) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(`${path}?counter=${counter}`);
  return page;
}
async function setup(browser: Browser) {
  const counter = `E${Date.now() % 100000}${n++}`;
  const teller = await open(browser, "/teller", counter);
  const customer = await open(browser, "/customer", counter);
  await expect(customer.getByRole("heading", { name: "歡迎光臨" })).toBeVisible();
  return { counter, teller, customer };
}
async function say(page: Page, who: "行員" | "客戶", text: string) {
  const box = page.getByLabel(`模擬麥克風（${who}）`);
  await expect(box).toBeEnabled();
  await box.fill(text);
  await box.press("Enter");
}
/* 選一位長輩，匯款給一個警示帳戶 */
async function startTransfer(teller: Page, status = "警示帳戶") {
  // 固定一位有定存、有指定聯絡人的長輩（seed 固定，餘額夠多次測試扣款）
  await teller.getByLabel("搜尋客戶").fill("C0075");
  await teller.locator(".prow").first().click();
  await expect(teller.getByLabel("收款帳戶")).toBeVisible();
  const value = await teller.locator("#tpayee option", { hasText: status }).first().getAttribute("value");
  await teller.getByLabel("收款帳戶").selectOption(value as string);
  await teller.getByLabel("金額").fill("300000"); // 固定金額：交易會真的入帳，避免每次測試把模擬客戶的錢扣光
  await teller.getByRole("button", { name: "開始臨櫃服務" }).click();
}
async function consentAndOpenCase(teller: Page, customer: Page) {
  await expect(customer.getByRole("heading", { name: /這次服務會錄音/ })).toBeVisible();
  await expect(customer.getByText(/分析說話的語氣/)).toBeVisible(); // C-11：同意前就告知語氣分析
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await expect(teller.locator(".pill.rec")).toBeVisible();
  // 不分段：同意錄音就開始關懷提問（沒有開案提議這一關）
  await expect(teller.locator(".case")).toContainText("CARE-");
  await say(customer, "客戶", "要匯給我外孫，他要買房子。");
  // 不分級：疑點列在右欄，但「現在做」仍是先把資訊問完
  await expect(teller.locator(".doubts")).toContainText("收款人不是客戶說的人");
  await expect(teller.locator(".sl.known", { hasText: "用途" })).toBeVisible();
}

test("兩個瀏覽器：問清楚 → 看案例 → 家人（略過）→ 撥 165 → 客戶不匯 → 結案", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller);
  await expect(teller.locator(".sig-list")).toContainText("收款帳戶已被列管");
  await consentAndOpenCase(teller, customer);
  // 有疑點也不會一開場就叫客戶打 165：先照著畫面問
  await expect(teller.locator(".donow h1")).not.toContainText("165");
  await expect(teller.getByRole("button", { name: "我撥了，開始記錄" })).toHaveCount(0);
  await say(teller, "行員", "林伯伯，這件事是誰跟您說的？");
  await say(customer, "客戶", "檢察官打電話說錢要先放到監管帳戶，還說銀行的人會說我被騙。");
  await expect(teller.locator(".sl.known", { hasText: "誰叫您匯" })).toBeVisible();
  await teller.getByRole("button", { name: "資訊夠了 ›" }).click();

  // 處置由輕到重：① 案例
  await expect(teller.locator(".donow h1")).toHaveText("讓客戶看一則相似案例");
  await teller.getByRole("button", { name: "預覽並核准" }).click();
  await teller.getByRole("button", { name: /給客戶看/ }).click();
  await expect(customer.locator(".story")).toBeVisible();
  await customer.getByRole("button", { name: "我看完了" }).click();
  // ② 家人（客戶不想讓家人知道：略過）
  await expect(teller.locator(".donow h1")).toContainText("打給家人");
  await teller.getByRole("button", { name: /客戶不願意/ }).click();
  // ③ 165（最後手段）
  await expect(teller.locator(".donow h1")).toHaveText("用櫃台電話撥 165，開擴音陪客戶一起聽");
  await teller.getByRole("button", { name: "我撥了，開始記錄" }).click();
  await expect(customer.getByRole("heading", { name: /正在幫您打/ })).toBeVisible();
  await teller.getByRole("button", { name: "165：這是常見詐騙手法" }).click();
  await expect(teller.locator(".ladder li.done", { hasText: "165 查證" })).toBeVisible();

  await say(customer, "客戶", "原來是這樣，那我今天先不要匯了。");
  await teller.getByRole("button", { name: /撤回交易/ }).click();
  await expect(customer.getByRole("heading", { name: "這筆交易已經取消" })).toBeVisible();
  await teller.getByRole("button", { name: "前往結案 →" }).click();
  await expect(teller.getByLabel("結案理由")).toHaveValue(/撥打 165/);
  await expect(teller.getByLabel("結案理由")).toHaveValue(/不願意讓家人知道/);
  await teller.getByRole("button", { name: "確認結案" }).click();
  await expect(teller.getByRole("heading", { name: /CARE-.*：交易已撤回/ })).toBeVisible();
  await expect(customer.getByRole("heading", { name: "歡迎光臨" })).toBeVisible();
  await teller.getByRole("button", { name: "開始下一位客戶" }).click();
  await expect(teller.getByRole("heading", { name: "下一位客戶" })).toBeVisible();
});

test("客戶仍要辦 → 主管在第三個瀏覽器覆核 → 暫緩", async ({ browser }) => {
  const { counter, teller, customer } = await setup(browser);
  const boss = await open(browser, "/admin", counter);
  await startTransfer(teller);
  await consentAndOpenCase(teller, customer);
  await say(customer, "客戶", "他說今天不匯帳戶會被凍結，我還是要匯。");
  // 客戶中途堅持：先說明是例行流程（畫面給說法），再繼續問；行員也可以直接處理交易
  await expect(teller.locator(".reassure")).toContainText("例行流程");
  // 客戶堅持不會跳過處置（以前的 bug：「還是要匯」會把看案例往後排，畫面卡在「等 AI 準備」）
  await teller.getByRole("button", { name: "資訊夠了 ›" }).click();
  await expect(teller.locator(".donow h1")).toHaveText("讓客戶看一則相似案例");
  await teller.getByRole("button", { name: "不要" }).click();
  await expect(teller.locator(".donow h1")).toContainText("打給家人");
  await teller.getByRole("button", { name: /客戶已經決定了/ }).click();
  await teller.getByRole("button", { name: "客戶仍要辦理 → 主管覆核" }).click();
  await expect(boss.getByText(/待覆核：CARE-/)).toBeVisible();
  await boss.getByRole("button", { name: "暫緩交易，等家人到場" }).click();
  await expect(customer.getByRole("heading", { name: "這筆交易先暫停" })).toBeVisible();
  await expect(boss.getByRole("heading", { name: /沒有待覆核/ })).toBeVisible();
  // 客戶有指定聯絡人：AI 提議通知 → 行員核准 → 再送主管 → 主管核准
  await expect(teller.locator(".donow h1")).toHaveText("通知客戶登記的指定聯絡人");
  await teller.getByRole("button", { name: "核准，送主管" }).click();
  await expect(boss.getByText(/待覆核：CARE-/)).toBeVisible();
  await boss.getByRole("button", { name: "暫緩交易，等家人到場" }).click();
  await expect(teller.locator(".donow h1")).toHaveText("主管已暫緩交易");
});

test("客戶不同意錄音：沒有 AI、不能說話，照常辦完", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller, "首次往來");
  await customer.getByRole("button", { name: "不同意" }).click();
  await expect(teller.getByRole("heading", { name: "客戶未同意錄音" })).toBeVisible();
  await expect(customer.getByLabel("模擬麥克風（客戶）")).toHaveCount(0);
  await teller.getByRole("button", { name: "交易照常完成" }).click();
  await teller.getByRole("button", { name: "確認結束" }).click();
  await expect(teller.getByRole("heading", { name: "未開案：交易照常完成" })).toBeVisible();
});

test("沒有疑點：照著畫面問完就交給客戶決定（不會叫客戶打 165）、說出「詐騙」被提醒、手動改資訊", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller, "首次往來");
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await expect(teller.locator(".level-chip")).toHaveCount(0); // 不分級
  await expect(teller.locator(".donow h1")).toContainText("這筆錢要做什麼用");
  await say(teller, "行員", "跟您確認一下匯款的原因？"); // 說法跟畫面不一樣也算問過
  await say(customer, "客戶", "是我自己要繳學費。");
  await expect(teller.locator(".sl.known", { hasText: "用途" })).toContainText("客戶");
  await say(teller, "行員", "這聽起來很像詐騙耶");
  await expect(teller.locator(".turn.ban")).toBeVisible();
  await expect(teller.locator(".g.ban")).toContainText("避免說「詐騙」");
  // 行員手動修正：其他項目標成不適用 → 沒有疑點 → 直接交給客戶決定
  for (const label of ["收款人是誰", "誰叫您匯", "期限", "保密", "正在通話"]) {
    const row = teller.locator(".sl", { hasText: label });
    if (await row.locator(".mini", { hasText: "–" }).count()) await row.locator(".mini", { hasText: "–" }).click();
  }
  await expect(teller.locator(".donow h1")).toContainText("沒有發現疑點");
  await expect(teller.getByRole("button", { name: /撤回交易/ })).toBeVisible();
});

test("重新整理頁面：狀態從伺服器回來", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller);
  await consentAndOpenCase(teller, customer);
  await teller.reload();
  await expect(teller.locator(".case")).toContainText("CARE-");
  await expect(teller.locator(".tx-body")).toContainText("要匯給我外孫");
});

test("電話服務：沒有客戶螢幕，行員記錄口頭同意後 AI 才聆聽", async ({ browser }) => {
  const counter = `E${Date.now() % 100000}${n++}`;
  const teller = await open(browser, "/teller", counter);
  await teller.getByLabel("搜尋客戶").fill("C0075");
  await teller.locator(".prow").first().click();
  await teller.getByLabel("服務管道").selectOption("phone");
  await teller.getByLabel("交易類型").selectOption("withdrawal");
  await teller.getByRole("button", { name: "開始臨櫃服務" }).click();
  await expect(teller.getByText("📞 電話服務（客戶沒有螢幕）")).toBeVisible();
  await teller.getByRole("button", { name: "客戶口頭同意錄音" }).click();
  await expect(teller.locator(".pill.rec")).toBeVisible();
  await say(teller, "行員", "您好，這裡是銀行，想跟您確認剛剛網銀的轉帳。");
  await expect(teller.locator(".turn").first()).toContainText("網銀");
});

test("客戶情緒：說出害怕的話 → 行員提示欄出現語氣提示與建議說法（T-14）", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller, "首次往來");
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await expect(teller.locator(".pill.rec")).toBeVisible();
  await say(customer, "客戶", "我好怕，不知道該怎麼辦。");
  const cue = teller.locator(".g", { hasText: "客戶聽起來很害怕" });
  await expect(cue).toBeVisible();
  await expect(cue.locator(".say")).toContainText("錢現在都還在您的帳戶");
  await expect(cue.locator(".src")).toHaveText("依客戶說的話");
  await expect(customer.getByText(/害怕/)).toHaveCount(0); // 客戶畫面不顯示情緒判斷
  // 之後兩句平靜的話：提示消失
  await say(customer, "客戶", "要給孫子繳學費。");
  await say(customer, "客戶", "下禮拜前繳就好。");
  await expect(cue).toHaveCount(0);
});
