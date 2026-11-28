import { expect, type Page, test } from "@playwright/test";

/* 行員端 UI：主要分支從頭走到結案 */
async function next(page: Page, n: number) {
  for (let i = 0; i < n; i++) await page.keyboard.press("ArrowRight");
}
async function openCase(page: Page) {
  await page.goto("/teller");
  await page.getByRole("button", { name: "開始臨櫃服務" }).click();
  await page.getByRole("button", { name: "模擬：客戶按「同意錄音」" }).click();
  await next(page, 6);
  await expect(page.getByRole("dialog")).toContainText("建議開案：疑似假冒檢警");
  await page.getByRole("button", { name: "同意開案" }).click();
  await expect(page.locator(".case")).toContainText("CASE-002");
}

test("分支：不同意錄音 → 照常完成", async ({ page }) => {
  await page.goto("/teller");
  await page.getByRole("button", { name: "開始臨櫃服務" }).click();
  await page.getByRole("button", { name: "模擬：客戶按「不同意」" }).click();
  await expect(page.getByRole("heading", { name: "客戶未同意錄音" })).toBeVisible();
  await page.getByRole("button", { name: "交易照常完成" }).click();
  await page.getByRole("button", { name: "確認結束" }).click();
  await expect(page.getByRole("heading", { name: "未開案：交易照常完成" })).toBeVisible();
});

test("分支：開案 → 看案例 → 撥 165 → 打給外孫 → 客戶不匯 → 結案", async ({ page }) => {
  await openCase(page);
  await next(page, 4);
  await page.getByRole("button", { name: "預覽並核准" }).click();
  await expect(page.getByRole("dialog")).toContainText("相似案例");
  await page.getByRole("button", { name: "核准，給客戶看" }).click();
  await expect(page.locator(".donow h1")).toHaveText("等客戶看完畫面");
  await page.getByRole("button", { name: "模擬：客戶按「我看完了」" }).click();
  await next(page, 4);
  await page.getByRole("button", { name: "核准並撥號" }).click();
  await next(page, 4);
  await expect(page.locator(".gl.ok")).toHaveCount(3); // 用途、收款人、官方查證
  await page.getByRole("button", { name: "決定不匯" }).click();
  await page.getByRole("button", { name: /撤回交易/ }).click();
  await page.getByRole("button", { name: "前往結案 →" }).click();
  await expect(page.getByLabel("結案理由")).toHaveValue(/外孫表示不認識收款人/);
  await page.getByRole("button", { name: "確認結案" }).click();
  await expect(page.getByRole("heading", { name: /CASE-002：模擬交易已撤回/ })).toBeVisible();
  await expect(page.locator(".donelist li")).toHaveCount(3);
});

test("分支：客戶仍要匯 → 主管覆核 → 暫緩", async ({ page }) => {
  await openCase(page);
  await next(page, 4);
  await page.getByRole("button", { name: "不要" }).click(); // 不給客戶看案例
  await next(page, 4);
  await page.getByRole("button", { name: "不要" }).click(); // 不撥 165
  await next(page, 5);
  await expect(page.locator(".gl", { hasText: "官方查證" })).toHaveClass(/doubt/);
  await page.getByRole("button", { name: "還是要匯" }).click();
  await page.getByRole("button", { name: /主管覆核/ }).first().click();
  await page.getByRole("button", { name: "核准，送主管" }).click();
  await page.getByRole("button", { name: "模擬：主管完成覆核" }).click();
  await expect(page.locator(".tx-body")).toContainText("等我女兒來");
  await page.getByRole("button", { name: "前往結案 →" }).click();
  await expect(page.locator(".radio.on")).toContainText("主管覆核後暫緩交易");
});

test("要確認的事：行員可以手動修改", async ({ page }) => {
  await openCase(page);
  await page.locator(".gl", { hasText: "官方查證" }).click();
  await page.getByRole("button", { name: "改為已確認" }).click();
  await expect(page.locator(".gl", { hasText: "官方查證" })).toHaveClass(/ok/);
});

test("客戶螢幕與行員端同步", async ({ context }) => {
  const teller = await context.newPage();
  const customer = await context.newPage();
  await teller.goto("/teller");
  await customer.goto("/customer");
  await expect(customer.getByRole("heading", { name: "歡迎光臨" })).toBeVisible();

  await teller.getByRole("button", { name: "開始臨櫃服務" }).click();
  await expect(customer.getByRole("heading", { name: /這次服務會錄音/ })).toBeVisible();
  await customer.getByRole("button", { name: "同意錄音" }).click(); // 客戶自己按
  await expect(teller.locator(".pill.rec")).toBeVisible();

  await next(teller, 6);
  await teller.getByRole("button", { name: "同意開案" }).click();
  await next(teller, 4);
  await teller.getByRole("button", { name: "預覽並核准" }).click();
  await teller.getByRole("button", { name: "核准，給客戶看" }).click();
  await expect(customer.locator(".story")).toContainText("檢察官");
  await customer.getByRole("button", { name: "我看完了" }).click();
  await expect(teller.locator(".screenchip")).toContainText("服務進行中");
});
