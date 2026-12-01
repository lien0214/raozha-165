import { expect, test } from "@playwright/test";
import { API_URL } from "../playwright.config";

/* 跨通路：手機銀行（apps/bank-app，這裡直接打它用的 API）轉帳被暫停
   → 閒置櫃台收到派單通知 → 接單開電話服務（行員畫面不變）→ 客戶決定撤回 → 手機上的轉帳變成已取消。
   系統內通話的音訊由 api 測試（tests/test_mobile.py）涵蓋。 */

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

  // 閒置的櫃台收到派單通知（先接先得）；這個測試用自己的櫃台
  const counter = `B${Date.now() % 100000}`;
  const teller = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await teller.goto(`/teller?counter=${counter}`);
  await expect(teller.getByRole("alertdialog", { name: "待撥電話" })).toBeVisible();
  // 通知一次只顯示最舊的一筆；直接接這一筆（等同在通知上按「接單並撥打」）
  const start = await request.post(`${API_URL}/api/phone-tasks/PT-${t.transfer_id.slice(3)}/accept`, {
    data: { counter },
  });
  expect(start.status()).toBe(201);
  await expect(teller.getByText("📞 電話服務（客戶沒有螢幕）")).toBeVisible();
  await expect(teller.locator(".sig-list")).toContainText("手機銀行暫停");
  await teller.getByRole("button", { name: "客戶口頭同意錄音" }).click();
  await expect(teller.locator(".case")).toContainText("CARE-");
  await expect(admin.locator("li", { hasText: `PT-${t.transfer_id.slice(3)}` })).toContainText("已接單");

  await teller.getByRole("button", { name: /客戶已經決定了/ }).click();
  await teller.getByRole("button", { name: /撤回交易/ }).click();
  await expect
    .poll(async () => (await (await request.get(`${API_URL}/api/mobile/${CUSTOMER}/transfers/${t.transfer_id}`)).json()).status)
    .toBe("cancelled");
});

test("手機銀行：轉帳時正在通話 → 暫停，行員看到操作訊號（C-12）", async ({ browser, request }) => {
  const cust = await (await request.get(`${API_URL}/api/customers/C0040`)).json();
  const fam = cust.payees.find((p: { relation: string | null }) => p.relation);
  const r = await request.post(`${API_URL}/api/mobile/C0040/transfers`, {
    data: {
      payee_id: fam.id,
      amount: 1000,
      signals: { on_call: true, pasted_account: true, confirm_ms: 42000, app_switches: 1, amount_edits: 0 },
    },
  });
  const t = await r.json();
  expect(t.status).toBe("review"); // 小額轉家人平常會直接入帳；通話中 → 先暫停
  const counter = `S${Date.now() % 100000}`;
  const teller = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await teller.goto(`/teller?counter=${counter}`);
  expect((await request.post(`${API_URL}/api/phone-tasks/PT-${t.transfer_id.slice(3)}/accept`, { data: { counter } })).status()).toBe(201);
  await expect(teller.locator(".sig-list")).toContainText("手機銀行暫停：轉帳時正在通話");
  await expect(teller.locator(".sig-list")).toContainText("手機銀行操作：收款帳號是貼上的");
  await expect(teller.locator(".sig-list")).toContainText("在確認頁停留 42 秒");
});
