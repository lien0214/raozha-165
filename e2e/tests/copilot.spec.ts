import { type Browser, expect, type Page, test } from "@playwright/test";

/* 雷神副駕（pitch 主產品）：行員端 /copilot、客戶端 /copilot/customer，各一個瀏覽器，透過 api 同步。
   CI 沒有 LLM、向量服務：理解用關鍵字規則，案例用內建虛構案例（BM25）。 */

let n = 0;
async function open(browser: Browser, path: string, counter: string): Promise<Page> {
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 1000 } });
  const page = await ctx.newPage();
  await page.goto(`${path}?counter=${counter}`);
  return page;
}
async function say(teller: Page, who: "客戶說" | "行員說", text: string) {
  const toggle = teller.locator("button.link", { hasText: /客戶說|行員說/ }).first();
  if (!((await toggle.textContent()) ?? "").startsWith(who)) await toggle.click();
  const box = teller.getByPlaceholder(/按 Enter/);
  await box.fill(text);
  await box.press("Enter");
}

test("雷神副駕：開案 → 同意錄音 → 標出話術、比中手法 → 給客戶看案例 → 打 165 → 客戶取消 → 結案", async ({ browser }) => {
  const counter = `P${Date.now() % 100000}${n++}`;
  const teller = await open(browser, "/copilot", counter);
  const customer = await open(browser, "/copilot/customer", counter);

  await teller.getByRole("button", { name: "開始關懷" }).click();
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await expect(teller.getByText("錄音中")).toBeVisible();

  await say(teller, "行員說", "請問這筆錢要做什麼用的呢？");
  await say(teller, "客戶說", "地檢署的檢察官說我的帳戶被拿去洗錢，要我把錢轉到監管帳戶，不能跟家人講");
  await expect(teller.locator("mark.risk").first()).toBeVisible(); // 黃色標出可疑話術
  await expect(teller.locator(".aiflow")).toContainText("擷取關鍵詞");
  await expect(teller.locator(".card.match h2")).toBeVisible(); // 疑似手法卡

  await teller.getByRole("button", { name: "給客戶看提醒" }).click();
  await expect(customer.getByText("最近有人遇到類似的情況")).toBeVisible();
  await customer.getByRole("button", { name: "我看完了" }).click();

  await teller.locator(".dock button", { hasText: "165" }).click();
  await expect(teller.getByRole("button", { name: "常見詐騙手法" })).toBeVisible();
  await teller.getByRole("button", { name: "常見詐騙手法" }).click();

  await teller.getByRole("button", { name: /客戶取消(提領|轉帳)/ }).click();
  await expect(teller.getByText(/已取消/).first()).toBeVisible();
});
