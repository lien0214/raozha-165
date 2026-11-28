/* 行員端狀態機：每個劇情分支從頭跑到結案 */
import { describe, expect, it } from "vitest";
import { type ActionName, dispatch, init, instr, matches, nextTurnAvailable, pendingTools, type State } from "./engine";

function run(S: State, ...steps: (ActionName | [ActionName, string])[]) {
  for (const s of steps) S = Array.isArray(s) ? dispatch(S, s[0], s[1]) : dispatch(S, s);
  return S;
}
/* 一直播放下一句，直到停下來（等行員、等客戶、或劇本結束） */
function playAll(S: State, max = 50) {
  for (let i = 0; i < max && nextTurnAvailable(S); i++) S = dispatch(S, "next");
  return S;
}
const types = (S: State) => S.events.map((e) => e.type);
const pendingName = (S: State) => pendingTools(S)[0]?.name;
const approve = (S: State) => dispatch(S, "approveTool", pendingTools(S)[0].id);
const reject = (S: State) => dispatch(S, "rejectTool", pendingTools(S)[0].id);

/* 開案並一路走到「客戶回應」之前；dial=false 走拒絕撥號分支 */
function toChoice(dial = true) {
  let S = run(init(), "start", "consentYes");
  S = playAll(S);
  expect(S.modal).toBe("proposal");
  S = run(S, "acceptCase");
  S = playAll(S);
  expect(pendingName(S)).toBe("show_customer_case");
  S = approve(S); // 開預覽
  expect(S.modal).toBe("case");
  S = run(S, "confirmCase");
  expect(S.push).toBe("sent");
  expect(nextTurnAvailable(S)).toBe(false); // 客戶看畫面時對話暫停
  S = run(S, "customerRead");
  S = playAll(S);
  expect(pendingName(S)).toBe("dial_165_speaker");
  S = dial ? approve(S) : reject(S);
  S = playAll(S);
  expect(S.qi).toBeGreaterThan(0);
  return S;
}

describe("初始狀態", () => {
  it("交易輸入時先做三個唯讀查詢", () => {
    const S = init();
    expect(S.phase).toBe("idle");
    expect(S.tools.map((t) => t.name)).toEqual(["get_customer_baseline", "get_prior_care_cases", "check_beneficiary_account"]);
    expect(S.tools.every((t) => t.auto && t.status === "ok")).toBe(true);
  });
  it("dispatch 不改動舊狀態", () => {
    const a = init();
    const b = dispatch(a, "start");
    expect(a.phase).toBe("idle");
    expect(b.phase).toBe("consent");
  });
});

describe("分支：客戶不同意錄音", () => {
  it("AI 不聆聽，依一般流程辦完", () => {
    let S = run(init(), "start", "consentNo");
    expect(S.phase).toBe("declined");
    expect(nextTurnAvailable(S)).toBe(false);
    S = run(S, ["finishNoCase", "nc_done"]);
    expect(S.closeReason).toContain("未同意錄音");
    S = run(S, "confirmClose");
    expect(S.phase).toBe("closed");
    expect(types(S)).toEqual(expect.arrayContaining(["consent.declined", "session.ended", "transaction.completed"]));
    expect(S.turns).toHaveLength(0);
  });
  it("可以重新詢問，改為同意", () => {
    const S = run(init(), "start", "consentNo", "reask", "consentYes");
    expect(S.phase).toBe("listening");
  });
});

describe("分支：行員不開案", () => {
  it("提議兩次都不開案，對話繼續，最後轉主管處理", () => {
    let S = playAll(run(init(), "start", "consentYes"));
    S = run(S, "declineCase", ["pickDecline", "客戶已提供合理說明"], "confirmDecline");
    expect(S.proposalDeclined).toBe(true);
    S = playAll(S); // MORE1 → urgent → 再次提議
    expect(S.modal).toBe("proposal");
    expect(types(S).filter((t) => t === "case_proposal.created")).toHaveLength(2);
    S = run(S, "declineCase", ["pickDecline", "已知的固定往來對象"], "confirmDecline");
    S = playAll(S); // MORE2 → ready
    expect(S.fx.has("ready")).toBe(true);
    S = run(S, ["finishNoCase", "nc_sup"], "confirmClose");
    expect(S.phase).toBe("closed");
    expect(S.closeReason).toContain("2 次");
    expect(S.doneFollows).toHaveLength(0); // 未開案沒有後續動作
  });
  it("沒選理由不能確認不開案", () => {
    let S = playAll(run(init(), "start", "consentYes"));
    S = run(S, "declineCase", "confirmDecline");
    expect(S.modal).toBe("decline");
    expect(S.declines).toBe(0);
  });
  it("不開案後可以改為開案", () => {
    let S = playAll(run(init(), "start", "consentYes"));
    S = run(S, "declineCase", ["pickDecline", "其他（稍後補充）"], "confirmDecline", "manualOpen", "acceptCase");
    expect(S.caseId).toBe("CASE-002");
    expect(S.phase).toBe("sop");
  });
});

describe("分支：開案後客戶決定不匯", () => {
  it("撥 165、打給外孫、撤回交易、結案並執行三個後續動作", () => {
    let S = toChoice(true);
    expect(S.fx.has("call165")).toBe(true);
    expect(S.goals?.verify.st).toBe("ok");
    expect(S.goals?.payee.st).toBe("ok"); // 外孫確認後
    expect(instr(S)[2]).toBe("listen");
    S = run(S, ["custChoice", "withdraw"]);
    expect(S.goals?.decision.st).toBe("ok");
    expect(instr(S)[2]).toBe("decide");
    S = run(S, ["decide", "withdraw"], "toClose");
    expect(S.outcome).toBe("withdrew");
    expect(S.closeReason).toContain("撥打 165");
    expect(S.closeReason).toContain("外孫表示不認識收款人");
    S = run(S, "confirmClose");
    expect(S.phase).toBe("closed");
    expect(S.doneFollows.map((f) => f.tool)).toEqual(["schedule_followup", "draft_police_report", "submit_case_pattern"]);
    expect(types(S)).toEqual(expect.arrayContaining(["case.created", "transaction.cancelled", "case.closed"]));
  });
  it("可以取消部分後續動作", () => {
    let S = run(toChoice(true), ["custChoice", "withdraw"], ["decide", "withdraw"], "toClose");
    S = run(S, ["toggleFollow", "report"], "confirmClose");
    expect(S.doneFollows.map((f) => f.k)).toEqual(["followup", "pattern"]);
  });
});

describe("分支：行員拒絕撥打 165", () => {
  it("改走客戶自己打，官方查證停在有疑點", () => {
    const S = toChoice(false);
    expect(S.dialRejected).toBe(true);
    expect(S.fx.has("willcall")).toBe(true);
    expect(S.fx.has("call165")).toBe(false);
    expect(S.goals?.verify.st).toBe("doubt");
    const S2 = run(S, ["custChoice", "hold"], ["decide", "hold"], "toClose");
    expect(S2.outcome).toBe("held");
    expect(S2.closeReason).toContain("說明官方查證管道");
  });
});

describe("分支：客戶仍要匯款 → 主管覆核", () => {
  it("通知指定聯絡人需雙重核准，主管覆核後暫緩", () => {
    let S = run(toChoice(true), ["custChoice", "insist"]);
    expect(S.goals?.decision.st).toBe("doubt");
    S = run(S, ["decide", "review"]);
    expect(S.review).toBe("pending");
    expect(pendingName(S)).toBe("notify_trusted_contact");
    S = approve(S);
    expect(S.tools.find((t) => t.name === "notify_trusted_contact")?.status).toBe("waitsup");
    S = run(S, "reviewDone");
    expect(S.review).toBe("done");
    expect(S.tools.find((t) => t.name === "notify_trusted_contact")?.status).toBe("ok");
    expect(S.turns.slice(-2).map((t) => t.sp)).toEqual(["S", "C"]);
    expect(S.goals?.decision.st).toBe("ok");
    S = run(S, "toClose");
    expect(S.outcome).toBe("escalated");
    expect(S.closeReason).toContain("通知客戶登記的指定聯絡人");
  });
});

describe("要確認的事可以來回", () => {
  it("收款人先確認、說法改變後重新確認、外孫證實後再確認", () => {
    let S = run(init(), "start", "consentYes");
    S = run(playAll(S), "acceptCase");
    S = playAll(S);
    S = run(approve(S), "confirmCase", "customerRead");
    S = playAll(S);
    expect(S.goals?.payee.st).toBe("ok"); // 王○明
    S = playAll(approve(S));
    const hist = S.goals?.payee.hist.map((h) => h.st);
    expect(hist).toEqual(["doubt", "ok", "doubt", "ok"]);
    expect(S.goals?.payee.reopen).toBe(false);
  });
  it("行員可以手動改狀態，記為行員", () => {
    let S = run(playAll(run(init(), "start", "consentYes")), "acceptCase");
    S = run(S, ["goal", "verify"], ["goalSet", "doubt"]);
    expect(S.goals?.verify.st).toBe("doubt");
    expect(S.goals?.verify.hist.at(-1)?.by).toBe("teller");
    expect(S.modal).toBeNull();
  });
});

describe("其他行為", () => {
  it("暫停錄音時不能播放下一句", () => {
    let S = run(init(), "start", "consentYes", "toggleRec");
    expect(nextTurnAvailable(S)).toBe(false);
    S = run(S, "toggleRec");
    expect(nextTurnAvailable(S)).toBe(true);
  });
  it("行員說出「詐騙」會被提醒", () => {
    let S = run(playAll(run(init(), "start", "consentYes")), "acceptCase");
    for (let i = 0; i < 3; i++) S = dispatch(S, "next");
    expect(S.fx.has("banned")).toBe(true);
    expect(S.toasts.map((t) => t.msg)).toContain("提醒：避免說「詐騙」");
  });
  it("行員觀察會加入特徵比對", () => {
    let S = run(playAll(run(init(), "start", "consentYes")), "acceptCase");
    S = run(S, "note", ["addNote", "客戶手機持續通話中"]);
    expect(S.notes).toEqual(["客戶手機持續通話中"]);
    expect(matches(S)[0].hit).toContain("ON_CALL");
    expect(S.tools.at(-1)?.name).toBe("search_similar_cases");
  });
  it("結案理由不能空白", () => {
    let S = run(toChoice(true), ["custChoice", "withdraw"], ["decide", "withdraw"], "toClose", ["editClose", "   "], "confirmClose");
    expect(S.phase).toBe("close");
    expect(S.toasts[0].msg).toBe("請填寫結案理由");
  });
  it("勾選「用台語唸」才會呼叫語音工具，且關掉視窗會重設", () => {
    let S = run(playAll(run(init(), "start", "consentYes")), "acceptCase");
    S = playAll(S);
    S = run(approve(S), "toggleSpeak", "confirmCase");
    expect(S.tools.some((t) => t.name === "speak_to_customer")).toBe(true);
    expect(S.speak).toBe(false);
  });
  it("只有交易訊號時不觸發案例比對", () => {
    expect(matches(init())).toHaveLength(0);
  });
});
