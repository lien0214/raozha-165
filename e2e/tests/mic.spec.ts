import { chromium, expect, test } from "@playwright/test";

/* 真實麥克風流程：客戶瀏覽器用音檔當麥克風 → api → ASR（需要 ASR 服務，例如 ssh -L 到 ryan5080）。
   CI 沒有 ASR，預設跳過。本機：
     say -v Meijia "他打電話來說，錢要先放到監管帳戶，不能跟我外孫講。" -o /tmp/u.aiff
     afconvert -f WAVE -d LEI16@48000 -c 1 /tmp/u.aiff /tmp/u.wav   # 前後最好補 1–2 秒靜音
     RAOZHA_E2E_MIC_WAV=/tmp/u.wav npx playwright test mic */
const WAV = process.env.RAOZHA_E2E_MIC_WAV;

test.skip(!WAV, "需要 RAOZHA_E2E_MIC_WAV 與 ASR 服務");

test("客戶開麥克風說話 → 行員看到暫定字幕與定稿 → AI 提議開案", async ({ browser, baseURL }) => {
  test.setTimeout(60_000);
  const counter = `M${Date.now() % 100000}`;
  const teller = await (await browser.newContext()).newPage();
  const micBrowser = await chromium.launch({
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${WAV}%noloop`],
  });
  const customer = await (await micBrowser.newContext({ permissions: ["microphone"] })).newPage();
  await teller.goto(`${baseURL}/teller?counter=${counter}`);
  await customer.goto(`${baseURL}/customer?counter=${counter}`);
  // 固定一位有定存、有指定聯絡人的長輩（seed 固定，餘額夠多次測試扣款）
  await teller.getByLabel("搜尋客戶").fill("C0075");
  await teller.locator(".prow").first().click();
  const v = await teller.locator("#tpayee option", { hasText: "疑似人頭" }).first().getAttribute("value");
  await teller.getByLabel("收款帳戶").selectOption(v as string);
  await teller.getByRole("button", { name: "開始臨櫃服務" }).click();
  await customer.getByRole("button", { name: "同意錄音" }).click();
  await customer.getByRole("button", { name: /開麥克風/ }).click();
  await expect(teller.locator(".turn.partial")).toBeVisible({ timeout: 15_000 });
  await expect(teller.locator(".turn.c:not(.partial)")).toContainText("監管帳戶", { timeout: 20_000 });
  await expect(teller.getByRole("dialog")).toContainText("建議開案");
  await micBrowser.close();
});
