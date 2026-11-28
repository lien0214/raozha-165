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
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await expect(teller.locator(".pill.rec")).toBeVisible();
  await say(customer, "客戶", "要匯給我外孫，他要買房子。");
  await expect(teller.getByRole("dialog")).toContainText("建議開案");
  await teller.getByRole("button", { name: "同意開案" }).click();
  await expect(teller.locator(".case")).toContainText("CASE-");
}

test("兩個瀏覽器：看案例 → 撥 165 → 客戶不匯 → 結案", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller);
  await expect(teller.locator(".sig-list")).toContainText("收款帳戶已被列管");
  await consentAndOpenCase(teller, customer);
  await expect(teller.locator(".gl", { hasText: "收款人" })).toHaveClass(/doubt/);

  await say(teller, "行員", "林伯伯，檢察官是怎麼跟您聯絡的？");
  await say(customer, "客戶", "他打電話說錢要先放到監管帳戶，還說銀行的人會說我被騙。");
  await expect(teller.locator(".donow h1")).toHaveText("讓客戶看一則相似案例");
  await teller.getByRole("button", { name: "預覽並核准" }).click();
  await teller.getByRole("button", { name: /給客戶看/ }).click();
  await expect(customer.locator(".story")).toBeVisible();
  await customer.getByRole("button", { name: "我看完了" }).click();
  await expect(teller.locator(".donow h1")).not.toHaveText("等客戶看完畫面");

  await say(teller, "行員", "真的檢察官不會要您匯款，我們一起打 165 問問看好嗎？");
  await teller.getByRole("button", { name: "我撥了，開始記錄" }).click();
  await expect(customer.getByRole("heading", { name: /正在幫您打/ })).toBeVisible();
  await teller.getByRole("button", { name: "165：這是常見詐騙手法" }).click();
  await expect(teller.locator(".gl", { hasText: "官方查證" })).toHaveClass(/ok/);

  await say(customer, "客戶", "原來是這樣，那我今天先不要匯了。");
  await teller.getByRole("button", { name: /撤回交易/ }).click();
  await expect(customer.getByRole("heading", { name: "這筆交易已經取消" })).toBeVisible();
  await teller.getByRole("button", { name: "前往結案 →" }).click();
  await expect(teller.getByLabel("結案理由")).toHaveValue(/撥打 165/);
  await teller.getByRole("button", { name: "確認結案" }).click();
  await expect(teller.getByRole("heading", { name: /CASE-.*：交易已撤回/ })).toBeVisible();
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
  await teller.getByRole("button", { name: "客戶仍要辦理 → 主管覆核" }).click();
  await expect(boss.getByText(/待覆核：CASE-/)).toBeVisible();
  await boss.getByRole("button", { name: "暫緩交易，等家人到場" }).click();
  await expect(customer.getByRole("heading", { name: "這筆交易先暫停" })).toBeVisible();
  await expect(boss.getByRole("heading", { name: /沒有待覆核/ })).toBeVisible();
  // 客戶有指定聯絡人：AI 提議通知 → 行員核准 → 再送主管 → 主管核准
  await expect(teller.locator(".donow h1")).toHaveText("通知客戶登記的指定聯絡人");
  await teller.getByRole("button", { name: "核准，送主管" }).click();
  await expect(boss.getByText(/待覆核：CASE-/)).toBeVisible();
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

test("行員不開案、說出「詐騙」被提醒、手動改確認事項", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller);
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await say(customer, "客戶", "檢察官說不能跟家人講。");
  await teller.getByRole("button", { name: "不開案", exact: true }).click();
  await teller.getByRole("button", { name: "客戶已提供合理說明" }).click();
  await teller.getByRole("button", { name: "確認不開案" }).click();
  await expect(teller.locator(".status")).toContainText("已記錄不開案");
  await teller.getByRole("button", { name: "改為開案" }).click();
  await say(teller, "行員", "這聽起來很像詐騙耶");
  await expect(teller.locator(".turn.ban")).toBeVisible();
  await expect(teller.locator(".g.ban")).toContainText("避免說「詐騙」");
  await teller.locator(".gl", { hasText: "官方查證" }).click();
  await teller.getByRole("button", { name: "改為已確認" }).click();
  await expect(teller.locator(".gl", { hasText: "官方查證" })).toHaveClass(/ok/);
});

test("重新整理頁面：狀態從伺服器回來", async ({ browser }) => {
  const { teller, customer } = await setup(browser);
  await startTransfer(teller);
  await consentAndOpenCase(teller, customer);
  await teller.reload();
  await expect(teller.locator(".case")).toContainText("CASE-");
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
