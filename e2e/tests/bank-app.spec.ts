import { expect, test } from "@playwright/test";
import { API_URL } from "../playwright.config";

/* 跨通路：手機銀行（apps/bank-app，這裡直接打它用的 API）轉帳被暫停
   → 主管「待撥電話」→ 電話服務（行員畫面不變）→ 客戶決定撤回 → 手機上的轉帳變成已取消。 */

const CUSTOMER = "C0075"; // 與 teller.spec 相同的固定長輩（餘額夠）

test("手機銀行轉帳被暫停 → 行員電話確認 → 撤回 → 手機顯示已取消", async ({ browser, request }) => {
  const cust = await (await request.get(`${API_URL}/api/customers/${CUSTOMER}`)).json();
  const mule = cust.payees.find((p: { status: string }) => p.status === "alert");
  const r = await request.post(`${API_URL}/api/mobile/${CUSTOMER}/transfers`, {
    data: { payee_id: mule.id, amount: 40000, memo: "投資" },
  });
  expect(r.status()).toBe(201);
  const t = await r.json();
  expect(t.status).toBe("review");

  // 主管：待撥電話裡看得到這筆、以及暫停的原因
  const admin = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await admin.goto("/admin");
  await admin.getByRole("button", { name: "待撥電話" }).click();
  const task = admin.locator("li", { hasText: `PT-${t.transfer_id.slice(3)}` });
  await expect(task).toContainText("收款帳戶已列警示或疑似人頭");

  // 行員畫面照舊；電話服務開在這個測試自己的櫃台
  const counter = `B${Date.now() % 100000}`;
  const teller = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await teller.goto(`/teller?counter=${counter}`);
  const start = await request.post(`${API_URL}/api/phone-tasks/PT-${t.transfer_id.slice(3)}/start`, {
    data: { counter },
  });
  expect(start.status()).toBe(201);
  await expect(teller.getByText("📞 電話服務（客戶沒有螢幕）")).toBeVisible();
  await expect(teller.locator(".sig-list")).toContainText("手機銀行暫停");
  await teller.getByRole("button", { name: "客戶口頭同意錄音" }).click();
  await expect(teller.locator(".case")).toContainText("CARE-");
  await expect(admin.locator("li", { hasText: `PT-${t.transfer_id.slice(3)}` })).toContainText("已撥打");

  await teller.getByRole("button", { name: /客戶已經決定了/ }).click();
  await teller.getByRole("button", { name: /撤回交易/ }).click();
  await expect
    .poll(async () => (await (await request.get(`${API_URL}/api/mobile/${CUSTOMER}/transfers/${t.transfer_id}`)).json()).status)
    .toBe("cancelled");
});
