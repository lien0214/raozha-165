import { expect, test } from "@playwright/test";
import { API_URL } from "../playwright.config";

/* 即時（real-time）自我測試：電話關懷＋165 三方通話，整條路真的跑音訊。
   - 手機 App：用 Node 的 WebSocket 模擬（跟 apps/bank-app 用同一個 /api/mobile/{cid}/ws），一直送 16 kHz PCM
   - 行員、165 席位：Chromium 假麥克風（會一直嗶嗶叫），所以三方都有聲音
   驗證：派單 → 接單 → App 響鈴、接聽 → 先問清楚 → 處置由輕到重 → 邀 165 → 席位接聽 → 三方混音送到 App
        → 165 記下結果 → 客戶撤回 → 手機上的轉帳變成已取消。 */

test.use({
  launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] },
  permissions: ["microphone"],
});
test.setTimeout(90_000);

const CUSTOMER = "C0018"; // 跟其他測試（C0075）分開：同一位客戶同時被兩個櫃台打電話，App 會接到別人的那通

function tone(ms = 100, hz = 440): ArrayBuffer {
  const n = (16000 * ms) / 1000;
  const a = new Int16Array(n);
  for (let i = 0; i < n; i++) a[i] = Math.round(6000 * Math.sin((2 * Math.PI * hz * i) / 16000));
  return a.buffer;
}

/** 模擬手機 App 的通話連線：記下狀態、收到的音訊；接聽後每 100 ms 送一包聲音。 */
function fakePhone(cid: string) {
  const ws = new WebSocket(`${API_URL.replace(/^http/, "ws")}/api/mobile/${cid}/ws`);
  ws.binaryType = "arraybuffer";
  const st = { state: "none", desk: "none", frames: 0, sizes: new Set<number>(), timer: undefined as ReturnType<typeof setInterval> | undefined };
  ws.onmessage = (e) => {
    if (typeof e.data !== "string") {
      st.frames++;
      st.sizes.add((e.data as ArrayBuffer).byteLength);
      return;
    }
    const m = JSON.parse(e.data);
    if (m.type !== "call") return;
    st.state = m.state;
    st.desk = m.desk ?? "none";
  };
  return {
    st,
    opened: new Promise((r) => (ws.onopen = r)),
    answer() {
      ws.send(JSON.stringify({ type: "answer" }));
      st.timer = setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(tone()), 100);
    },
    close() {
      clearInterval(st.timer);
      ws.close();
    },
  };
}

test("電話關懷 → 165 三方通話（真的送音訊）→ 165 說明 → 客戶撤回", async ({ browser, request }) => {
  const cust = await (await request.get(`${API_URL}/api/customers/${CUSTOMER}`)).json();
  const mule = cust.payees.find((p: { status: string }) => p.status === "alert");
  const phone = fakePhone(CUSTOMER);
  await phone.opened;
  try {
    const t = await (
      await request.post(`${API_URL}/api/mobile/${CUSTOMER}/transfers`, { data: { payee_id: mule.id, amount: 40000 } })
    ).json();
    expect(t.status).toBe("review");
    const taskId = `PT-${t.transfer_id.slice(3)}`;

    const counter = `P${Date.now() % 100000}`;
    const teller = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
    await teller.goto(`/teller?counter=${counter}`);
    await expect(teller.getByRole("alertdialog", { name: "待撥電話" })).toBeVisible();
    expect((await request.post(`${API_URL}/api/phone-tasks/${taskId}/accept`, { data: { counter } })).status()).toBe(201);

    // App 響鈴 → 客戶接聽 → 行員端通話列「通話中」
    await expect.poll(() => phone.st.state).toBe("ringing");
    phone.answer();
    await expect(teller.locator(".callbar.connected")).toBeVisible();
    await expect.poll(() => phone.st.frames, { message: "App 收到行員的聲音" }).toBeGreaterThan(5);

    // 錄音同意 → 先問清楚（有疑點也不先叫客戶打 165）
    await teller.getByRole("button", { name: "客戶口頭同意錄音" }).click();
    await expect(teller.locator(".doubts")).toContainText("收款帳戶已列警示帳戶");
    await expect(teller.locator(".donow h1")).not.toContainText("165");
    await teller.getByRole("button", { name: "資訊夠了 ›" }).click();

    // 處置由輕到重；電話上沒有「推畫面」「櫃台撥 165」
    const h1 = teller.locator(".donow h1");
    await expect(h1).toHaveText(/唸一則相似案例|家人加入這通電話/);
    if ((await h1.textContent())?.includes("唸一則相似案例")) await teller.getByRole("button", { name: "我唸完了" }).click();
    await expect(h1).toContainText("家人加入這通電話"); // 跟 165 一樣：邀家人加入通話
    await teller.getByRole("button", { name: /客戶不願意/ }).click();
    await expect(h1).toHaveText("邀 165 專員加入這通電話（三方通話）");
    await expect(teller.getByRole("button", { name: "我撥了，開始記錄" })).toHaveCount(0);
    await teller.getByRole("button", { name: "邀請 165 加入" }).click();
    await expect(teller.locator(".call-desk")).toHaveText("邀請 165 專員中…");

    // 165 席位：收到邀請（含案件摘要）→ 接聽 → 三方
    const desk = await (await browser.newContext({ viewport: { width: 1000, height: 800 } })).newPage();
    await desk.goto("/desk165");
    await expect(desk.getByText(`銀行邀請加入通話・櫃台 ${counter}`)).toBeVisible();
    await expect(desk.locator(".dk-doubts")).toContainText("警示帳戶");
    await desk.getByRole("button", { name: "接聽，加入三方通話" }).click();
    await expect(teller.locator(".call-desk")).toHaveText("165 專員已加入");
    await expect.poll(() => phone.st.desk).toBe("joined");
    // 三方時 App 收到的是混音（每包 20 ms = 640 bytes）
    await expect.poll(() => phone.st.sizes.has(640), { message: "App 收到混音" }).toBe(true);

    // 165 記下結果 → 行員畫面同步 → 客戶撤回
    await desk.getByRole("button", { name: "這是常見詐騙手法" }).click();
    await expect(teller.locator(".ladder li.done", { hasText: "165 查證" })).toBeVisible();
    await teller.getByRole("button", { name: /撤回交易/ }).click();
    await expect
      .poll(async () => (await (await request.get(`${API_URL}/api/mobile/${CUSTOMER}/transfers/${t.transfer_id}`)).json()).status)
      .toBe("cancelled");
    await teller.getByRole("button", { name: "前往結案 →" }).click();
    await expect(teller.getByLabel("結案理由")).toHaveValue(/165 專員加入電話/);
    await teller.getByRole("button", { name: "確認結案" }).click();
    await expect.poll(() => phone.st.state, { message: "結案 → 通話結束" }).toBe("ended");
    await expect(desk.getByRole("heading", { name: "等待銀行邀請" })).toBeVisible();
  } finally {
    phone.close();
  }
});
