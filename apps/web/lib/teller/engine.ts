/* 饒炸165 行員端狀態機（由 design/teller.html v0.1.0 移植，不依賴 DOM）
   流程：準備服務 → 錄音同意 → 聆聽 → 開案提議 → 要確認的事（可來回）→ 結案
   dispatch() 每次複製狀態再套用動作，React 用回傳的新狀態重畫。
   之後接後端：log() 產生的事件就是要送到 api 的 events。 */

import {
  CASES,
  CHOICES,
  type ChoiceKey,
  DID,
  type DidKey,
  FOLLOWS,
  type Follow,
  GOALS,
  type GoalKey,
  type GoalStatus,
  GST,
  LISTEN,
  MORE1,
  MORE2,
  type NewsCase,
  NOTE_PATTERN,
  OUTCOMES,
  PATTERNS,
  SPK,
  SUP_TURNS,
  sopScript,
  TRIGGER_SRC,
  type Turn,
} from "./data";

export type Phase = "idle" | "consent" | "declined" | "listening" | "sop" | "close" | "closed";
export type ModalKind = "proposal" | "decline" | "push" | "goal" | "case" | "compare" | "tools" | "note" | "review" | null;
export type ToolStatus = "pending" | "ok" | "rej" | "waitsup";

export interface LogEvent {
  t: number;
  type: string;
  text: string;
}
export interface ShownTurn extends Turn {
  t: number;
  isNew: boolean;
}
export interface Goal {
  st: GoalStatus;
  ev: string;
  hist: { t: number; st: GoalStatus; ev: string; by: string }[];
  reopen?: boolean;
}
export interface ToolCall {
  id: string;
  name: string;
  args: string;
  t: number;
  status: ToolStatus;
  auto: boolean;
  by?: string;
  why: string;
  res: string;
  caseId?: string;
  title: string;
}
export interface Toast {
  id: number;
  msg: string;
  code?: string;
}

export interface State {
  phase: Phase;
  t: number;
  events: LogEvent[];
  turns: ShownTurn[];
  qi: number;
  fx: Set<string>;
  caseId: string | null;
  recording: boolean;
  goals: Record<GoalKey, Goal> | null;
  did: Set<DidKey>;
  lastDid: DidKey | null;
  didAge: number;
  newGoal: Set<GoalKey>;
  ask: string[] | null;
  proposalDeclined: boolean;
  declines: number;
  declineReasons: string[];
  declineReason: string | null;
  choice: ChoiceKey | null;
  dialRejected: boolean;
  notes: string[];
  push: null | "sent" | "read";
  pushItem: string | null;
  pushCase: string | null;
  screen: string;
  review: null | "pending" | "done";
  decision: null | "withdraw" | "hold" | "review";
  outcome: string | null;
  closeReason: string;
  modal: ModalKind;
  goalKey: GoalKey | null;
  drawer: boolean;
  menu: boolean;
  speak: boolean;
  suggestCount: number;
  newGuide: Set<string>;
  tools: ToolCall[];
  dialed: boolean;
  approveId: string | null;
  follow: Record<Follow["k"], boolean>;
  doneFollows: Follow[];
  toasts: Toast[]; // 這次動作新增的 toast（UI 負責顯示與消失）
  toastSeq: number;
}

/* ---------- helpers ---------- */
export function hhmmss(t: number) {
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = t % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
}
export const hhmm = (t: number) => hhmmss(t).slice(0, 5);
export const stripTags = (html: string) => html.replace(/<[^>]+>/g, "");

function tick(S: State, s = 8) {
  S.t += s;
}
function log(S: State, type: string, text: string) {
  S.events.push({ t: S.t, type, text });
}
function toast(S: State, msg: string, code?: string) {
  S.toasts.push({ id: ++S.toastSeq, msg, code });
}
export const has = (S: State, k: string) => S.fx.has(k);

export function init(): State {
  const S: State = {
    phase: "idle",
    t: 10 * 3600 + 11 * 60 + 40,
    events: [],
    turns: [],
    qi: 0,
    fx: new Set(),
    caseId: null,
    recording: true,
    goals: null,
    did: new Set(),
    lastDid: null,
    didAge: 0,
    newGoal: new Set(),
    ask: null,
    proposalDeclined: false,
    declines: 0,
    declineReasons: [],
    declineReason: null,
    choice: null,
    dialRejected: false,
    notes: [],
    push: null,
    pushItem: null,
    pushCase: null,
    screen: "待機畫面",
    review: null,
    decision: null,
    outcome: null,
    closeReason: "",
    modal: null,
    goalKey: null,
    drawer: false,
    menu: false,
    speak: false,
    suggestCount: 0,
    newGuide: new Set(),
    tools: [],
    dialed: false,
    approveId: null,
    follow: { followup: true, report: true, pattern: true },
    doneFollows: [],
    toasts: [],
    toastSeq: 0,
  };
  /* 交易輸入時，Agent 先以唯讀工具查詢背景（不需錄音） */
  toolCall(S, "get_customer_baseline", "customer=C-002, months=36", {
    res: "近 3 年單筆最高 NT$120,000；常用收款人 2 位（家人）；近 30 天無解約紀錄",
  });
  toolCall(S, "get_prior_care_cases", "customer=C-002", { res: "無過往關懷紀錄" });
  toolCall(S, "check_beneficiary_account", "account=***-***-4417", {
    res: "未列警示帳戶；開戶 21 天；近 7 日有 6 位不同客戶匯入（人頭帳戶特徵）",
  });
  return S;
}

/* ---------- dialogue queue ---------- */
export function queue(S: State): Turn[] | null {
  if (S.phase === "listening") return LISTEN.concat(S.declines >= 1 ? MORE1 : [], S.declines >= 2 ? MORE2 : []);
  if (S.phase === "sop") return sopScript(S.dialRejected);
  return null;
}
export const pendingTools = (S: State) => S.tools.filter((x) => x.status === "pending");
const toolById = (S: State, id: string) => S.tools.find((x) => x.id === id);
const pendingTool = (S: State, name?: string) => S.tools.find((x) => x.status === "pending" && (!name || x.name === name));

/* AI 等待中：有待核准的動作、或客戶正在看畫面時，對話暫停 */
export const blocked = (S: State) => pendingTools(S).length > 0 || S.push === "sent";
export function needChoice(S: State) {
  return S.phase === "sop" && !has(S, "decide") && S.recording && !blocked(S) && S.qi >= sopScript(S.dialRejected).length;
}
export function queueBlockReason(S: State) {
  if (!S.recording) return "錄音已暫停";
  if (pendingTools(S).length) return "等待行員回應 AI 的提議";
  if (S.push === "sent") return "客戶正在看畫面";
  if (needChoice(S)) return "請選擇客戶的回應 →";
  if (S.phase === "listening" && has(S, "ready")) return "對話結束，請決定是否繼續辦理";
  return "目前沒有下一句對話";
}
export function nextTurnAvailable(S: State) {
  const q = queue(S);
  if (!q || !S.recording || S.modal || blocked(S)) return false;
  return S.qi < q.length;
}

function playNext(S: State) {
  if (!nextTurnAvailable(S)) return;
  const q = queue(S) as Turn[];
  const turn = q[S.qi++];
  tick(S, turn.sp === "C" ? 11 : 7);
  S.turns.push({ ...turn, t: S.t, isNew: true });
  log(S, "transcript.finalized", `${SPK[turn.sp]}：${stripTags(turn.html)}`);
  S.didAge++;
  if (turn.did) {
    S.did.add(turn.did);
    S.lastDid = turn.did;
    S.didAge = 0;
    log(S, "guidance.done", `AI 從逐字稿判斷行員已做到：${DID[turn.did]}`);
  }
  if (turn.g) for (const [k, [st, ev]] of Object.entries(turn.g) as [GoalKey, [GoalStatus, string]][]) setGoal(S, k, st, ev);
  if (turn.ask) S.ask = turn.ask;
  else if (turn.sp === "C") S.ask = null;
  if (turn.fx) applyFx(S, turn.fx);
  if (S.phase === "listening" && (turn.fx === "authority" || turn.fx === "urgent")) {
    tick(S, 3);
    log(
      S,
      "case_proposal.created",
      turn.fx === "urgent"
        ? "AI 再次提議開案：新增「收款帳戶由對方指定」「要求當天匯款」"
        : "AI 提議開案：疑似假冒檢警（對話線索＋交易訊號）",
    );
    S.modal = "proposal";
  }
}

function setGoal(S: State, k: GoalKey, st: GoalStatus, ev: string, by?: string) {
  const g = (S.goals as Record<GoalKey, Goal>)[k];
  const reopened = g.st === "ok" && st !== "ok";
  g.hist.push({ t: S.t, st, ev, by: by || "AI" });
  g.st = st;
  g.ev = ev;
  if (reopened) g.reopen = true;
  if (st === "ok") g.reopen = false;
  S.newGoal.add(k);
  const name = (GOALS.find((x) => x[0] === k) as [GoalKey, string])[1];
  log(S, "goal.updated", `${by === "teller" ? "行員手動" : "AI"}更新「${name}」→ ${GST[st]}${reopened ? "（重新確認）" : ""}：${ev}`);
}

export function curPatterns(S: State) {
  const p = ["FIRST_BENEFICIARY", "TD_TERMINATION", "LARGE_AMOUNT", "MULE_SIGNALS"];
  if (has(S, "authority")) p.push("AUTHORITY_CLAIM", "SECRECY_REQUEST");
  if (has(S, "safeacct")) p.push("SAFE_ACCOUNT", "COVER_STORY", "UNOFFICIAL_CALLER");
  if (has(S, "prewarned")) p.push("PRE_WARNED");
  if (has(S, "urgent")) p.push("URGENCY", "SAFE_ACCOUNT");
  if (has(S, "reopen")) p.push("COVER_STORY");
  for (const n of S.notes) if (NOTE_PATTERN[n]) p.push(NOTE_PATTERN[n]);
  return [...new Set(p)];
}

export interface Match extends NewsCase {
  hit: string[];
  score: number;
}
/* 只有交易或查詢訊號不觸發比對：至少命中一個「對話」或「行員觀察」特徵 */
export function matches(S: State): Match[] {
  const cur = new Set(curPatterns(S));
  return CASES.map((c) => {
    const hit = c.p.filter((x) => cur.has(x));
    return { ...c, hit, score: hit.length / c.p.length };
  })
    .filter((c) => c.hit.some((x) => TRIGGER_SRC.includes(PATTERNS[x].src)) && c.hit.length >= 2)
    .sort((a, b) => b.score - a.score || b.hit.length - a.hit.length)
    .slice(0, 3);
}

function toolCall(
  S: State,
  name: string,
  args: string,
  o: { approval?: boolean; by?: string; why?: string; res?: string; caseId?: string; title?: string } = {},
) {
  const tc: ToolCall = {
    id: `tc${S.tools.length + 1}`,
    name,
    args,
    t: S.t,
    status: o.approval ? "pending" : "ok",
    auto: !o.approval && !o.by,
    by: o.by,
    why: o.why || "",
    res: o.res || "",
    caseId: o.caseId,
    title: o.title || "",
  };
  S.tools.push(tc);
  const who = o.by === "teller" ? "行員核准後執行" : o.approval ? "Agent 提議" : "Agent 執行";
  log(S, o.approval ? "tool.proposed" : "tool.executed", `${who} ${name}(${args})${o.res ? ` → ${o.res}` : ""}`);
  return tc;
}
function speakIfChecked(S: State, what: string) {
  if (S.speak) toolCall(S, "speak_to_customer", `lang=nan-TW, content=${what}`, { by: "teller", res: "已用台語語音唸出（模擬）" });
}
function runSearch(S: State) {
  const m = matches(S);
  toolCall(S, "search_similar_cases", `patterns=[${curPatterns(S).join(", ")}]`, {
    res: m.length ? `${m.length} 筆相似：${m.map((c) => `${c.id}(${c.hit.length}/${c.p.length})`).join("、")}` : "無相似案例",
  });
}

function applyFx(S: State, k: string) {
  S.fx.add(k);
  if (k === "authority") {
    log(S, "warning.created", "警示・高：疑似假冒檢警（AUTHORITY_CLAIM, SECRECY_REQUEST）");
    runSearch(S);
    S.newGuide.add("care");
  }
  if (k === "safeacct") {
    log(S, "evidence.updated", "偵測前後說法不一致：用途「外孫買房」→「監管帳戶」");
    log(S, "warning.updated", "新增 SAFE_ACCOUNT");
    S.newGuide.add("info");
    S.newGuide.add("hangup");
    S.suggestCount += 2;
    toolCall(S, "extract_caller_info", "turn=latest", {
      res: "自稱：地檢署 陳檢察官｜來電：(02) 2■■■-5566｜要求：匯至監管帳戶、對家人保密",
    });
    toolCall(S, "check_phone_number", "number=(02) 2■■■-5566", { res: "模擬詐騙電話資料庫 37 筆回報；非官方號碼" });
    toolCall(S, "lookup_official_contact", "org=地檢署", { res: "已取得官方總機（模擬通訊錄），可由行員獨立回撥查證" });
    runSearch(S);
  }
  if (k === "banned") {
    log(S, "guidance.banned_word", "偵測到行員說出「詐騙」，提醒避免使用");
    S.newGuide.add("banned");
    toast(S, "提醒：避免說「詐騙」");
  }
  if (k === "prewarned") {
    log(S, "warning.updated", "新增 PRE_WARNED；建議避免使用「詐騙」字眼");
    S.newGuide.add("prewarned");
    S.suggestCount += 1;
    runSearch(S);
    const top = matches(S)[0];
    if (top && !S.push) {
      toolCall(S, "show_customer_case", `case_id=${top.id}, format=elder_large_text`, {
        approval: true,
        caseId: top.id,
        why: `客戶已被預告「銀行會說你被騙」，行員口頭說明可能被排斥。讓客戶看一則特徵相似的案例（符合 ${top.hit.length}/${top.p.length}），由客戶自己比對。`,
      });
      S.suggestCount += 1;
      toast(S, "AI 提議：讓客戶看相似案例");
    }
  }
  if (k === "want165") {
    toolCall(S, "dial_165_speaker", "line=counter_03, speaker=on", {
      approval: true,
      title: "用櫃台電話撥打 165，開擴音陪客戶一起聽",
      why: "客戶表示不會操作手機。由行員用櫃台電話撥打 165 並開擴音，客戶不用自己找號碼、按按鍵。",
    });
    toast(S, "AI 提議：撥打 165");
  }
  if (k === "call165") {
    log(S, "evidence.updated", "165 專員說明此為常見假檢警手法（擴音通話）");
    S.screen = "服務進行中";
    log(S, "call.ended", "165 擴音通話結束");
  }
  if (k === "urgent") {
    log(S, "warning.updated", "新增 URGENCY：要求當天匯款、收款帳戶由對方指定");
    runSearch(S);
  }
  if (k === "ready") log(S, "evidence.updated", "客戶要求儘快完成匯款");
  if (k === "decide" && S.choice) {
    log(S, "evidence.updated", `${CHOICES[S.choice].ev}（客戶陳述）`);
    setGoal(S, "decision", S.choice === "insist" ? "doubt" : "ok", CHOICES[S.choice].ev);
  }
}

/* ---------- 結案理由草稿（依實際分支組合） ---------- */
export function caseReason(S: State) {
  const a = [
    "客戶表示接到自稱檢察官來電，被要求將資金轉入「監管帳戶」並對家人保密，前後用途說法不一致。收款帳戶有人頭帳戶特徵、來電號碼有多筆詐騙回報。",
  ];
  if (S.pushItem?.startsWith("相似案例") || S.tools.some((x) => x.name === "show_customer_case" && x.status === "ok"))
    a.push("客戶看過相似案例。");
  if (has(S, "grandson")) a.push("客戶對收款人說法前後改變，當場致電外孫，外孫表示不認識收款人。");
  a.push(S.dialed ? "行員以櫃台電話撥打 165 並開擴音，" : "行員向客戶說明官方查證管道，");
  const notified = S.tools.some((x) => x.name === "notify_trusted_contact" && x.status === "ok");
  const tail = {
    withdraw: "客戶聽取說明後決定今日不匯款，交易已撤回。",
    hold: "客戶決定先回家與女兒討論，交易暫緩。",
    review: `客戶仍堅持匯款，經主管覆核後暫緩交易${notified ? "，並通知客戶登記的指定聯絡人（女兒）" : ""}。`,
  };
  a.push(S.decision ? tail[S.decision] : "客戶尚未表達明確決定。");
  return a.join("");
}
export function ncReason(S: State) {
  if (!S.declines) return "客戶未同意錄音，AI 未聆聽。行員依一般流程辦理。";
  return `AI 提議開案 ${S.declines} 次，行員判斷不開案（理由：${S.declineReasons.join("、")}）。客戶提到「檢察官」與當天必須匯款，交易依客戶指示辦理。`;
}

/* 現在做：由「還沒確認的事」推出來，不是固定步驟 */
export function instr(S: State): [GoalKey, string, "do" | "listen" | "decide"] {
  const d = (k: DidKey) => S.did.has(k);
  if (!d("askContact")) return ["purpose", "問客戶「檢察官」是怎麼聯絡他的", "do"];
  if (!has(S, "prewarned")) return ["payee", "仔細聽客戶說明", "listen"];
  if (!d("askPayee")) return ["payee", "問客戶收款帳戶是誰的名字", "do"];
  if (!has(S, "payee1")) return ["payee", "聽客戶怎麼說", "listen"];
  if (!d("invite165")) return ["verify", "告訴客戶真的檢察官不會要人匯款，邀他打 165", "do"];
  if (S.dialed && !has(S, "call165")) return ["verify", "陪客戶聽 165 說明", "listen"];
  if (!has(S, "call165") && !has(S, "willcall")) return ["verify", "聽客戶怎麼說", "listen"];
  if (!has(S, "reopen")) return ["payee", "聽客戶怎麼說", "listen"];
  if (!d("askGrandson")) return ["payee", "收款人說法又變了，請客戶直接打給外孫確認", "do"];
  if (!has(S, "grandson")) return ["payee", "聽客戶怎麼說", "listen"];
  if (!has(S, "decide")) return ["decision", "聽客戶怎麼決定", "listen"];
  return ["decision", "", "decide"];
}

/* ---------- actions ---------- */
type Action = (S: State, v?: string) => void;

const A = {
  start(S) {
    tick(S, 20);
    S.phase = "consent";
    S.screen = "錄音與資料使用告知";
    log(S, "session.started", "行員開始臨櫃服務，交易已輸入");
    log(S, "customer.screen", "客戶螢幕顯示錄音與資料使用告知");
  },
  consentYes(S) {
    if (S.phase !== "consent") return;
    tick(S, 14);
    S.phase = "listening";
    S.screen = "服務進行中";
    log(S, "consent.granted", "客戶於螢幕確認同意錄音（告知版本 demo-1.0）");
    toast(S, "客戶已同意錄音，AI 開始聆聽", "consent.granted");
  },
  consentNo(S) {
    if (S.phase !== "consent") return;
    tick(S, 14);
    S.phase = "declined";
    S.screen = "服務進行中";
    log(S, "consent.declined", "客戶未同意錄音；不擷取音訊");
  },
  reask(S) {
    tick(S, 5);
    S.phase = "consent";
    S.screen = "錄音與資料使用告知";
    log(S, "customer.screen", "重新顯示錄音告知");
  },
  next(S) {
    playNext(S);
  },
  acceptCase(S) {
    tick(S, 6);
    S.caseId = "CASE-002";
    S.modal = null;
    S.phase = "sop";
    S.qi = 0;
    S.suggestCount += 2;
    S.goals = Object.fromEntries(GOALS.map(([k]) => [k, { st: "todo", ev: "", hist: [] }])) as unknown as Record<GoalKey, Goal>;
    log(S, "case.created", "行員 T-0123 同意開案：CASE-002");
    setGoal(S, "purpose", "doubt", "說要給外孫買房，但不能讓外孫知道");
    if (has(S, "urgent")) setGoal(S, "payee", "doubt", "帳戶由「檢察官」指定");
    toast(S, "已開案 CASE-002", "case.created");
  },
  declineCase(S) {
    S.modal = "decline";
    S.declineReason = null;
  },
  pickDecline(S, v) {
    S.declineReason = v ?? null;
  },
  confirmDecline(S) {
    if (!S.declineReason) return;
    tick(S, 5);
    S.modal = null;
    S.proposalDeclined = true;
    S.declines++;
    S.declineReasons.push(S.declineReason);
    log(S, "case_proposal.declined", `行員不開案，理由：${S.declineReason}`);
    toast(S, "已記錄不開案理由", "case_proposal.declined");
  },
  backToProposal(S) {
    S.modal = "proposal";
  },
  manualOpen(S) {
    S.modal = "proposal";
  },
  openPush(S) {
    S.modal = "push";
  },
  previewCase(S, v) {
    S.pushCase = v ?? null;
    S.modal = "case";
  },
  approveTool(S, v) {
    const tc = toolById(S, v as string);
    if (!tc) return;
    S.approveId = tc.id;
    if (tc.name === "show_customer_case") {
      S.pushCase = tc.caseId ?? null;
      S.modal = "case";
      return;
    }
    if (tc.name === "show_customer_comparison") {
      S.modal = "compare";
      return;
    }
    tick(S, 3);
    if (tc.name === "dial_165_speaker") {
      tc.status = "ok";
      tc.res = "行員 T-0123 核准；櫃台電話已撥出 165，擴音中（模擬）";
      S.dialed = true;
      S.screen = "165 通話中（擴音）";
      log(S, "tool.approved", "行員核准 dial_165_speaker");
      log(S, "call.started", "櫃台電話撥打 165（擴音，行員陪同）");
      toast(S, "已撥打 165（擴音）", "call.started");
    }
    if (tc.name === "notify_trusted_contact") {
      tc.status = "waitsup";
      tc.res = "行員已核准，等待主管覆核後發送";
      log(S, "tool.approved", "行員核准 notify_trusted_contact，送主管覆核");
      if (!S.review) {
        S.review = "pending";
        log(S, "review.requested", "通知指定聯絡人需主管覆核");
      }
      toast(S, "已送主管覆核", "review.requested");
    }
  },
  custChoice(S, v) {
    const c = v as ChoiceKey;
    S.choice = c;
    tick(S, 11);
    S.screen = "服務進行中";
    S.turns.push({ sp: "C", html: CHOICES[c].html, fx: "decide", t: S.t, isNew: true });
    log(S, "transcript.finalized", `客戶：${stripTags(CHOICES[c].html)}`);
    applyFx(S, "decide");
  },
  finishNoCase(S, v) {
    tick(S, 5);
    S.phase = "close";
    S.outcome = v || "nc_done";
    S.closeReason = ncReason(S);
  },
  rejectTool(S, v) {
    const tc = toolById(S, v as string);
    if (!tc) return;
    tick(S, 3);
    tc.status = "rej";
    if (tc.name === "dial_165_speaker") S.dialRejected = true;
    log(S, "tool.rejected", `行員拒絕 ${tc.name}(${tc.args})`);
    toast(S, "已拒絕 Agent 請求", "tool.rejected");
  },
  confirmCompare(S) {
    tick(S, 5);
    const tc = pendingTool(S, "show_customer_comparison");
    if (tc) {
      tc.status = "ok";
      tc.res = "行員 T-0123 核准，已顯示於客戶螢幕";
      log(S, "tool.approved", "行員核准 show_customer_comparison");
    }
    speakIfChecked(S, "對照表");
    S.modal = null;
    S.push = "sent";
    S.pushItem = "對照表";
    S.screen = "「您遇到的」vs「真正的檢察官」對照表";
    log(S, "customer.prompt.created", "客戶螢幕顯示對照表（大字版）");
    toast(S, "已顯示到客戶螢幕", "customer.prompt.created");
  },
  toggleFollow(S, v) {
    const k = v as Follow["k"];
    S.follow[k] = !S.follow[k];
  },
  confirmCase(S) {
    tick(S, 5);
    const tc = pendingTool(S, "show_customer_case");
    const c = CASES.find((x) => x.id === S.pushCase);
    if (!c) return;
    if (tc && tc.caseId === c.id) {
      tc.status = "ok";
      tc.res = "行員 T-0123 核准，已顯示於客戶螢幕";
      log(S, "tool.approved", `行員核准 show_customer_case(${c.id})`);
    } else
      toolCall(S, "show_customer_case", `case_id=${c.id}, format=elder_large_text`, {
        by: "teller",
        res: "行員主動推送，已顯示於客戶螢幕",
      });
    speakIfChecked(S, c.id);
    S.modal = null;
    S.push = "sent";
    S.pushItem = `相似案例 ${c.id}`;
    S.screen = `相似案例 ${c.id}`;
    log(S, "customer.prompt.created", `客戶螢幕顯示示範案例 ${c.id}（大字版）`);
    toast(S, "已顯示到客戶螢幕", "customer.prompt.created");
  },
  confirmPush(S) {
    tick(S, 5);
    speakIfChecked(S, "TPL-POLICE-01");
    S.modal = null;
    S.push = "sent";
    S.pushItem = "TPL-POLICE-01";
    S.screen = "安全提醒 TPL-POLICE-01";
    log(S, "customer.prompt.created", "行員確認推送 TPL-POLICE-01 至客戶螢幕");
    toast(S, "已推送到客戶螢幕", "customer.prompt.created");
  },
  customerRead(S) {
    if (S.push !== "sent") return;
    tick(S, 18);
    S.push = "read";
    S.screen = "服務進行中";
    log(S, "customer.acknowledged", `客戶看完 ${S.pushItem}，按「我看完了」`);
    toast(S, "客戶已閱讀", "customer.acknowledged");
  },
  note(S) {
    S.modal = "note";
  },
  addNote(S, v) {
    const n = v as string;
    if (S.notes.includes(n)) return;
    tick(S, 2);
    S.notes.push(n);
    log(S, "teller.note", `行員註記：${n}`);
    S.modal = null;
    if (S.phase === "sop" && NOTE_PATTERN[n]) runSearch(S);
  },
  review(S) {
    S.modal = "review";
    if (!S.tools.some((x) => x.name === "draft_review_packet"))
      toolCall(S, "draft_review_packet", "case=CASE-002", { res: "已整理覆核摘要（警示、對方資訊卡、帳戶查詢、對話重點）" });
  },
  sendReview(S) {
    tick(S, 4);
    S.review = "pending";
    S.modal = null;
    toolCall(S, "request_supervisor_review", "case=CASE-002, packet=draft_review_packet", { by: "teller", res: "已送出，主管 S-007 收件" });
    log(S, "review.requested", "請求主管覆核：疑似假冒檢警，客戶仍在考慮");
    toast(S, "已送出主管覆核", "review.requested");
  },
  reviewDone(S) {
    if (S.review !== "pending") return;
    tick(S, 40);
    S.review = "done";
    log(S, "review.decided", "主管 S-007 覆核：同意依客戶意願處理；同意通知指定聯絡人");
    toast(S, "主管已回覆", "review.decided");
    for (const x of S.tools.filter((x) => x.status === "waitsup")) {
      x.status = "ok";
      x.res = "主管 S-007 覆核通過，已發送簡訊通知女兒（模擬）";
      log(S, "tool.executed", `notify_trusted_contact → ${x.res}`);
    }
    if (S.decision === "review") {
      toolCall(S, "hold_transaction", "txn=X-002, reason=supervisor_review", { by: "teller", res: "ON_HOLD（主管 S-007 核定）" });
      log(S, "transaction.updated", "Mock 交易 X-002 → ON_HOLD（主管覆核）");
      S.screen = "交易暫緩（模擬）";
      setGoal(S, "decision", "ok", "主管覆核後暫緩，等女兒到場");
      for (const x of SUP_TURNS) {
        tick(S, 10);
        S.turns.push({ ...x, t: S.t, isNew: true });
        log(S, "transcript.finalized", `${SPK[x.sp]}：${stripTags(x.html)}`);
      }
    }
  },
  toggleRec(S) {
    tick(S, 2);
    S.recording = !S.recording;
    log(S, S.recording ? "recording.resumed" : "recording.paused", S.recording ? "恢復錄音" : "暫停錄音");
  },
  goal(S, v) {
    S.goalKey = v as GoalKey;
    S.modal = "goal";
  },
  goalSet(S, v) {
    if (!S.goalKey) return;
    tick(S, 2);
    const st = v as GoalStatus;
    setGoal(S, S.goalKey, st, st === "ok" ? "行員確認" : "行員認為仍有疑點", "teller");
    S.modal = null;
  },
  decide(S, v) {
    tick(S, 6);
    const d = v as "withdraw" | "hold" | "review";
    S.decision = d;
    if (d === "withdraw") {
      S.screen = "交易已撤回（模擬）";
      toolCall(S, "cancel_mock_transaction", "txn=X-002, confirmed_by=customer", { by: "teller", res: "CANCELLED_BY_CUSTOMER" });
      log(S, "transaction.cancelled", "Mock 交易 X-002 → CANCELLED_BY_CUSTOMER（客戶於螢幕確認）");
      toast(S, "模擬交易已撤回", "transaction.cancelled");
    }
    if (d === "review") {
      if (!S.review) {
        toolCall(S, "draft_review_packet", "case=CASE-002", { res: "已整理覆核摘要" });
        toolCall(S, "request_supervisor_review", "case=CASE-002", { by: "teller", res: "已送出，主管 S-007 收件" });
        S.review = "pending";
        log(S, "review.requested", "客戶仍要匯款，請求主管覆核");
      }
      toast(S, "已請求主管覆核", "review.requested");
      if (!S.tools.some((x) => x.name === "notify_trusted_contact"))
        toolCall(S, "notify_trusted_contact", "contact=女兒 林○○（2025 年登記）, channel=sms", {
          approval: true,
          title: "通知客戶事先登記的指定聯絡人（女兒）",
          why: "客戶仍堅持匯款。客戶曾於 2025 年登記女兒為指定聯絡人並同意在疑似詐騙時通知。依 Demo Policy，需行員與主管雙重核准。",
        });
    }
    if (d === "hold") {
      S.screen = "交易暫緩（模擬）";
      toolCall(S, "hold_transaction", "txn=X-002, reason=family_discussion", { by: "teller", res: "ON_HOLD" });
      log(S, "transaction.updated", "Mock 交易 X-002 → ON_HOLD，客戶回家與家人討論");
    }
  },
  toClose(S) {
    tick(S, 5);
    S.phase = "close";
    S.outcome = S.decision ? { withdraw: "withdrew", review: "escalated", hold: "held" }[S.decision] : "unresolved";
    S.closeReason = caseReason(S);
  },
  pickOutcome(S, v) {
    S.outcome = v ?? null;
  },
  editClose(S, v) {
    S.closeReason = v ?? "";
  },
  backToSop(S) {
    S.phase = S.caseId ? "sop" : S.declines ? "listening" : "declined";
  },
  confirmClose(S) {
    S.closeReason = S.closeReason.trim();
    if (!S.closeReason) {
      toast(S, "請填寫結案理由");
      return;
    }
    tick(S, 10);
    S.phase = "closed";
    S.screen = "待機畫面";
    const o = OUTCOMES.find((x) => x.id === S.outcome);
    log(S, S.caseId ? "case.closed" : "session.ended", `${S.caseId ? "結案" : "服務結束（未開案）"}：${o?.t ?? ""}`);
    log(S, "customer.screen", "客戶螢幕清空，回到待機畫面");
    if (S.outcome === "nc_done") log(S, "transaction.completed", "Mock 交易 X-002 → COMPLETED（行員未開案，依客戶指示辦理）");
    S.doneFollows = S.caseId ? FOLLOWS.filter((f) => S.follow[f.k]) : [];
    for (const f of S.doneFollows) {
      tick(S, 1);
      toolCall(S, f.tool, f.args, { by: "teller", res: f.res });
    }
  },
  toggleSpeak(S) {
    S.speak = !S.speak;
  },
  drawer(S) {
    S.drawer = !S.drawer;
  },
  menu(S) {
    S.menu = !S.menu;
  },
  closeMenu(S) {
    S.menu = false;
  },
  openTools(S) {
    S.menu = false;
    S.modal = "tools";
  },
  openLog(S) {
    S.menu = false;
    S.drawer = true;
  },
  closeModal(S) {
    S.modal = S.modal === "decline" ? "proposal" : null;
  },
  reset(S) {
    Object.assign(S, init());
  },
  escape(S) {
    if (S.modal && S.modal !== "proposal") S.modal = S.modal === "decline" ? "proposal" : null;
    S.drawer = false;
  },
} satisfies Record<string, Action>;

export type ActionName = keyof typeof A;

/* 每次動作：複製狀態 → 清掉上一輪的「新」標記 → 套用動作。
   原型是 render 之後才清標記；這裡在下一個動作開始時清，效果相同。 */
export function dispatch(prev: State, name: ActionName, v?: string): State {
  const S = structuredClone(prev);
  for (const x of S.turns) x.isNew = false;
  S.newGuide.clear();
  S.newGoal.clear();
  S.toasts = [];
  const prevModal = S.modal;
  (A[name] as Action)(S, v);
  if (S.modal !== prevModal) S.speak = false; // 「同時用台語唸」每次開關視窗都重設
  return S;
}

/* 客戶螢幕需要的最小狀態（BroadcastChannel 同步給 /customer） */
export interface CustomerView {
  phase: Phase;
  screen: string;
  push: State["push"];
  pushItem: string | null;
  pushCase: string | null;
  decision: State["decision"];
  dialed: boolean;
}
export function customerView(S: State): CustomerView {
  return {
    phase: S.phase,
    screen: S.screen,
    push: S.push,
    pushItem: S.pushItem,
    pushCase: S.pushCase,
    decision: S.decision,
    dialed: S.dialed && !has(S, "call165"),
  };
}
