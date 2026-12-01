// 從「真的產品」擷取 mockup 用的畫面快照（行員＋客戶），存成 design/current/snapshots.json。
// 前提：產品分支的整套服務已經起來（make up && make seed），web 在 localhost:3000。
// 用法（需要 Playwright；用 e2e 資料夾的 node_modules）：
//   cp design/tools/capture.mjs <產品 repo>/e2e/_capture.mjs && (cd <產品 repo>/e2e && node _capture.mjs <輸出路徑>)
// 走的流程跟 e2e 的主線一樣（不分級）：首次往來的大額匯款 → 同意錄音 → 先問清楚（有疑點也先問完）
// → 處置由輕到重：看案例 → 問家人（客戶不願意，略過）→ 撥 165 → 撤回 → 結案。
import { writeFileSync } from "node:fs";
import { chromium } from "playwright";

const WEB = process.env.RAOZHA_WEB_URL ?? "http://localhost:3000";
const OUT = process.argv[2] ?? "snapshots.json";
const counter = `D${Date.now() % 100000}`;

const b = await chromium.launch();
const mk = async (w, h) => (await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 })).newPage();
const teller = await mk(1440, 900);
const customer = await mk(1280, 800);
await teller.goto(`${WEB}/teller?counter=${counter}`);
await customer.goto(`${WEB}/customer?counter=${counter}`);

async function grab(page) {
  return page.evaluate(() => {
    for (const el of document.querySelectorAll("input")) el.setAttribute("value", el.value);
    for (const el of document.querySelectorAll("textarea")) el.textContent = el.value;
    for (const el of document.querySelectorAll("select"))
      for (const o of el.options) o.toggleAttribute("selected", o.selected);
    const root = document.body.cloneNode(true);
    for (const s of root.querySelectorAll("script, next-route-announcer, nextjs-portal")) s.remove();
    return root.innerHTML;
  });
}
async function css(page) {
  return page.evaluate(() =>
    [...document.styleSheets]
      .map((s) => {
        try {
          return [...s.cssRules].map((r) => r.cssText).join("\n");
        } catch {
          return "";
        }
      })
      .join("\n"),
  );
}
const steps = [];
async function snap(id, title, note) {
  await teller.waitForTimeout(400);
  steps.push({ id, title, note, teller: await grab(teller), customer: await grab(customer) });
  console.log("snap", id);
}
async function say(page, who, text) {
  const box = page.getByLabel(`模擬麥克風（${who}）`);
  await box.waitFor();
  await box.fill(text);
  await box.press("Enter");
}

await customer.getByRole("heading", { name: "歡迎光臨" }).waitFor();
await snap("intake", "下一位客戶", "行員選客戶、交易；客戶螢幕待機");

await teller.getByLabel("搜尋客戶").fill("C0075");
await teller.locator(".prow").first().click();
await teller.getByLabel("收款帳戶").waitFor();
const API = process.env.RAOZHA_API_URL ?? "http://localhost:8000";
const cust = await (await fetch(`${API}/api/customers/C0075`)).json();
// 個人帳戶、未列管、首次往來（公司行號不做「收款人不符」比對）
const payee = cust.payees.find((p) => p.kind === "counterparty" && p.category === "personal" && p.status === "normal" && p.times === 0)?.id;
await teller.getByLabel("收款帳戶").selectOption(payee);
await teller.getByLabel("金額").fill("300000");
await snap("intake-filled", "交易觸發", "系統查帳本：首次往來、金額偏高 → 需要關懷提問");

await teller.getByRole("button", { name: "開始臨櫃服務" }).click();
await customer.getByRole("heading", { name: /這次服務會錄音/ }).waitFor();
await snap("consent", "詢問錄音同意", "客戶螢幕請客戶同意錄音；可以拒絕");

await customer.getByRole("button", { name: "同意錄音" }).click();
await teller.locator(".case").filter({ hasText: "CARE-" }).waitFor();
await snap("care-start", "開始關懷：先問清楚", "同意後自動建立關懷記錄；右欄列出要問清楚的事，「現在做」照順序問（不分級）");

await say(teller, "行員", "請問這筆錢要做什麼用的呢？");
await say(customer, "客戶", "要匯給我外孫，他要買房子。");
await teller.locator(".doubts").filter({ hasText: "收款人不是客戶說的人" }).waitFor();
await snap("evidence", "收款人不符：記為疑點，繼續問", "客戶說給外孫，但收款戶名不是外孫 → 列為疑點；有疑點也先把資訊問完");

await say(teller, "行員", "這件事是誰跟您說的？對方怎麼聯絡您的？");
await say(customer, "客戶", "他打電話說錢要先放到監管帳戶，還說銀行的人會說我被騙。");
await say(teller, "行員", "對方有說今天一定要辦好嗎？");
await say(customer, "客戶", "他說今天三點前一定要匯，我還是要匯。");
await teller.locator(".reassure").waitFor();
await snap("reassure", "客戶想直接辦：先說明是例行流程", "畫面給一句說法（例行公事、不是針對您），說完再繼續問");

await say(teller, "行員", "這是每位客戶都會走的例行流程，最近這類案件很多，不是針對您喔。");
await say(teller, "行員", "有人交代您不要跟家人或我們說嗎？");
await say(customer, "客戶", "他說偵查不公開，不能跟家人講。");
await say(teller, "行員", "您現在手機有在跟對方通話嗎？");
await say(customer, "客戶", "沒有啦。");
await say(teller, "行員", "房子是在哪裡呢？您有去看過嗎？"); // 客戶說要買房子：SOP 追問細節
await say(customer, "客戶", "我沒去看過，是外孫說的。");
await teller.locator(".donow h1").filter({ hasText: "讓客戶看一則相似案例" }).waitFor();
await snap("suggest-case", "問完了、有疑點 → ① 看相似案例", "處置由輕到重的第一步：讓客戶自己比對；AI 提議，行員核准才推送");

await teller.getByRole("button", { name: "預覽並核准" }).click();
await snap("preview-case", "預覽案例", "行員先預覽，再決定要不要給客戶看");
await teller.getByRole("button", { name: /給客戶看/ }).click();
await customer.locator(".story").waitFor();
await snap("customer-case", "客戶看案例", "客戶螢幕顯示真實新聞案例的摘要與出處");

await customer.getByRole("button", { name: "我看完了" }).click();
await teller.locator(".donow h1").filter({ hasText: "打給家人" }).waitFor();
await snap("family", "② 問家人（可略過）", "很多長輩會瞞著家人；客戶被交代保密時畫面會提醒，不願意就跳過");

await teller.getByRole("button", { name: /客戶不願意/ }).click();
await teller.getByRole("button", { name: "我撥了，開始記錄" }).click();
await customer.getByRole("heading", { name: /正在幫您打/ }).waitFor();
await snap("calling", "③ 一起撥 165（最後手段）", "櫃台電話開擴音；客戶螢幕陪伴。電話服務則是邀 165 專員加入三方通話");

await teller.getByRole("button", { name: "165：這是常見詐騙手法" }).click();
await say(customer, "客戶", "原來是這樣，那我今天先不要匯了。");
await teller.getByRole("button", { name: /撤回交易/ }).waitFor();
await snap("decide", "客戶決定", "AI 偵測到「不匯了」，行員確認客戶的決定");

await teller.getByRole("button", { name: /撤回交易/ }).click();
await customer.getByRole("heading", { name: "這筆交易已經取消" }).waitFor();
await snap("withdrawn", "交易撤回", "交易帳寫入「已取消」；客戶螢幕：錢還在帳戶裡");

await teller.getByRole("button", { name: "前往結案 →" }).click();
await teller.getByLabel("結案理由").waitFor();
await snap("close", "結案", "結案理由與後續（3 天後電話關懷、通報草稿）自動帶入");

await teller.getByRole("button", { name: "確認結案" }).click();
await teller.getByRole("heading", { name: /CARE-.*：交易已撤回/ }).waitFor();
await snap("closed", "結案摘要", "結案；留下 72 小時跨通路提醒");

writeFileSync(
  OUT,
  JSON.stringify(
    { captured_at: new Date().toISOString(), source: "apps/web（2026-12-01，不分級）", css: { teller: await css(teller), customer: await css(customer) }, steps },
    null,
    1,
  ),
);
console.log("wrote", OUT, steps.length, "steps");
await b.close();
