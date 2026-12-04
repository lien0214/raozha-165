// 錄製展示步驟：在真的系統（預設 http://localhost:3000，例如經 infra/aws/copilot/connect.sh 連到 AWS）走一遍情境，
// 每一步存下行員端、客戶端收到的畫面狀態（api 的 teller_view／customer_view）。
// 用法：cp scripts/demo/record.mjs e2e/_record.mjs && cd e2e && node _record.mjs ../scripts/demo/steps.json（要用 e2e 的 playwright）
import { writeFileSync } from "node:fs";
import { chromium } from "playwright";

const OUT = process.argv[2] ?? "steps.json";
const WEB = process.env.DEMO_WEB ?? "http://localhost:3000";
const counter = `DEMO${Date.now() % 100000}`;
const latest = { teller: null, customer: null };
const rest = {};
const steps = [];

const b = await chromium.launch();
const ctx = await b.newContext({ viewport: { width: 1500, height: 1000 } });
const watch = (page) => {
  page.on("websocket", (ws) => {
    const role = new URL(ws.url()).searchParams.get("role");
    if (!/\/ws\?/.test(ws.url())) return;
    ws.on("framereceived", (f) => {
      try {
        const m = JSON.parse(f.payload);
        // 行員端頁面只取 role=teller；客戶端頁面取 role=customer（行員端也會開一條 customer 連線用來補記客戶的話）
        if (m.type === "state" && ((page === teller && role === "teller") || (page === cust && role === "customer"))) latest[role] = m.view;
      } catch {}
    });
  });
  page.on("response", async (r) => {
    const u = new URL(r.url());
    if (r.request().method() === "GET" && u.pathname.startsWith("/api/customers")) {
      try { rest[u.pathname] = await r.json(); } catch {}
    }
  });
};
const teller = await ctx.newPage();
const cust = await ctx.newPage();
watch(teller); watch(cust);
await teller.goto(`${WEB}/copilot?counter=${counter}`);
await cust.goto(`${WEB}/copilot/customer?counter=${counter}`);
await teller.waitForTimeout(3000);

const snap = (caption) => {
  steps.push({ caption, teller: structuredClone(latest.teller), customer: structuredClone(latest.customer) });
  console.log(steps.length, caption, latest.teller?.phase, latest.customer?.screen);
};
const toggle = teller.locator("button.link", { hasText: /客戶說|行員說/ }).first();
const say = async (who, text, wait = 9000) => {
  if (!((await toggle.textContent()) ?? "").startsWith(who)) await toggle.click();
  const box = teller.getByPlaceholder(/按 Enter/);
  await box.fill(text);
  await box.press("Enter");
  await teller.waitForTimeout(wait); // 等 LLM 理解、改寫下一句
};

snap("行員選好客戶與交易，按「開始關懷」");
await teller.getByRole("button", { name: "開始關懷" }).click();
await teller.waitForTimeout(2500);
snap("客戶螢幕詢問是否同意錄音");
await cust.getByRole("button", { name: "同意錄音" }).click();
await teller.waitForTimeout(3000);
snap("客戶同意錄音，副駕開始聆聽，給出第一句建議問法");
await say("行員說", "請問這筆錢要做什麼用的呢？", 5000);
snap("行員照建議問用途");
await say("客戶說", "地檢署的檢察官打電話說我的帳戶被拿去洗錢，要我把錢領出來交給專員保管");
snap("LLM 標出可疑話術（黃色），RAG 比中相似案例，建議下一句");
await say("客戶說", "他說偵查不公開，不能跟我女兒講，今天下午專員就會來拿");
snap("又出現「要求保密」「專人收取」，疑點累積、對話進展前進");
await teller.getByRole("button", { name: "給客戶看提醒" }).click();
await teller.waitForTimeout(3000);
snap("行員把相似案例推到客戶螢幕（大字、不出現「詐騙」）");
await cust.getByRole("button", { name: "我看完了" }).click();
await teller.waitForTimeout(3000);
snap("客戶看完案例");
await teller.locator(".dock button").first().click();
await teller.waitForTimeout(4000);
snap("行員撥給銀行登記的家人，開擴音陪客戶聽");
await teller.getByRole("button", { name: "家人：沒有這件事" }).click();
await teller.waitForTimeout(3000);
snap("家人表示不知情，記錄查證結果");
await say("客戶說", "原來是這樣，那我今天先不領了");
snap("客戶開始動搖、決定不領（綠色標記）");
await teller.getByRole("button", { name: /客戶取消(提領|轉帳)/ }).click();
await teller.waitForTimeout(3000);
snap("客戶取消提領：系統排好 3 天後關懷，結果回寫雷神");

writeFileSync(OUT, JSON.stringify({ counter, recorded_at: new Date().toISOString(), steps, rest }));
console.log("saved", OUT, steps.length, Object.keys(rest));
await b.close();
