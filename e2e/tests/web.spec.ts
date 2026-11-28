import { expect, test } from "@playwright/test";

test("首頁有三個入口", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "饒炸165" })).toBeVisible();
  for (const name of ["行員端", "客戶螢幕", "主管"]) {
    await expect(page.getByRole("link", { name })).toBeVisible();
  }
});

for (const [link, path, marker] of [
  ["行員端", "/teller", "臨櫃關懷工作台"],
  ["客戶螢幕", "/customer", "饒炸165"],
  ["主管", "/admin", "主管"],
] as const) {
  test(`點「${link}」進到 ${path}`, async ({ page }) => {
    await page.goto("/");
    await page.getByRole("link", { name: link }).click();
    await expect(page).toHaveURL(path);
    await expect(page.getByText(marker).first()).toBeVisible();
  });
}

test("頁面語言是繁體中文", async ({ page }) => {
  await page.goto("/teller");
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-Hant-TW");
});

test("模擬家人手機頁", async ({ page }) => {
  await page.goto("/family");
  await expect(page.getByText("模擬家人手機")).toBeVisible();
});
