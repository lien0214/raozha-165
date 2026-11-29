/* api 回傳的畫面資料（對應 apps/api/src/raozha_api/session.py teller_view / customer_view / supervisor_view） */

export interface Payee {
  id: string;
  name: string;
  kind: "relative" | "counterparty";
  category: string | null;
  relation: string | null;
  account: string;
  status: "normal" | "alert" | "suspicious";
  times: number;
}
export interface CustomerRow {
  id: string;
  name: string;
  gender: string;
  age: number;
  language: string;
  area: string;
  lives_alone: boolean;
  has_time_deposit: boolean;
}
export interface Relative {
  id: string;
  name: string;
  relation: string;
  designated: boolean;
  age: number | null;
  phone: string;
  account: string;
}
export interface CustomerDetail {
  id: string;
  name: string;
  gender: string;
  age: number;
  language: string;
  area: string;
  lives_alone: boolean;
  digital_literacy: string;
  accounts: { no: string; type: string; balance: number }[];
  relatives: Relative[];
  designated: { name: string; relation: string; phone: string } | null;
  payees?: Payee[];
}
export interface Txn {
  type: "transfer" | "withdrawal";
  amount: number;
  source: "savings" | "time_deposit";
  payee: Payee | null;
  first: boolean;
  times: number;
  signals: { code: string; label: string }[];
  baseline: { max: number; p95: number; count: number };
}
export interface Turn {
  id: string;
  sp: "T" | "C" | "S" | "X";
  who: string;
  html: string;
  text: string;
  t: number;
  did: string | null;
  ban: boolean;
  ai?: boolean; // LLM 已經理解過這句
}
export type GoalStatus = "todo" | "doubt" | "ok";
export interface Goal {
  key: string;
  label: string;
  st: GoalStatus;
  ev: string;
  by: string;
  reopen: boolean;
  hist: { t: number; st: GoalStatus; ev: string; by: string }[];
}
export interface Tool {
  id: string;
  name: string;
  args: string;
  res?: string;
  why?: string;
  status: "pending" | "ok" | "rej" | "waitsup";
  auto?: boolean;
  case_id?: string;
  t: number;
}
export interface Match {
  id: string;
  type: string;
  date: string;
  title: string;
  body: string[];
  hit: string[];
  hit_labels: string[];
  total: number;
  shown: boolean;
  src?: string; // 真實案例：出處（官方案例／新聞摘要）
  url?: string;
  counter_intercept?: boolean; // 行員臨櫃攔阻的案例
}
export interface TellerView {
  session_id: string;
  counter: string;
  phase: "none" | "consent" | "declined" | "listening" | "sop" | "closed";
  txn_status: "pending" | "posted" | "cancelled" | "held";
  channel: "counter" | "phone";
  level: number; // 提問強度 0 一般關懷、1 深入確認、2 介入查證、3 主管覆核
  level_label: string;
  level_reasons: string[];
  case_id: string | null;
  customer: CustomerDetail;
  txn: Txn;
  recording: boolean;
  turns: Turn[];
  goals: Goal[];
  instr: {
    goal: string;
    title: string;
    mode: "do" | "listen" | "decide" | "call";
    done: string | null;
    asks: string[];
    suggested?: string | null; // LLM 依對話改寫的問法（asks 的第一句）
    probe?: string; // 提問策略選的題目 id
  } | null;
  pending_tool: (Tool & { title: string; btn: string }) | null;
  tools: Tool[];
  cues: { key: string; cls: string; tag: string; text: string }[];
  status: [string, string];
  summary: string;
  facts: [string, string, string][];
  matches: Match[];
  patterns: { code: string; label: string; src: string }[];
  proposal: { open: boolean; n: number; quotes?: { text: string; t: number }[]; reason?: string; signals: string[] };
  declines: string[];
  push: { kind: string; label: string; case_id: string | null; state: "sent" | "read" } | null;
  call: "calling" | "done" | null;
  call_result: string | null;
  decision_signal: "withdraw" | "hold" | "insist" | null;
  decision: "withdraw" | "hold" | "review" | null;
  review: "pending" | "done" | null;
  review_result: string | null;
  notes: string[];
  outcome: string | null;
  outcome_label: string | null;
  close_reason: string;
  close_draft: { outcome: string; reason: string; follows: string[] };
  done_follows: string[];
  events: { t: number; type: string; text: string }[];
  started_at: number;
  t: number;
}
export interface Meta {
  decline_reasons: string[];
  note_chips: string[];
  outcomes: Record<string, string>;
  follows: Record<string, string>;
  compare_rows: [string, string][];
  news_src: string;
}
export interface CustomerView {
  screen: "standby" | "consent" | "serving" | "safety" | "case" | "compare" | "calling" | "withdrawn" | "held";
  can_speak: boolean;
  customer_name?: string;
  case?: { id: string; type: string; title: string; body: string[]; src: string };
  rows?: [string, string][];
}
export interface SupervisorView {
  pending: boolean;
  session_id?: string;
  case_id?: string;
  customer?: CustomerDetail;
  txn?: Txn;
  summary?: string;
  facts?: [string, string, string][];
  decision?: string | null;
  waiting_tools?: string[];
  turns?: { who: string; text: string }[];
}

/* 主管端 */
export interface CounterRow {
  code: string;
  active: boolean;
  phase: string;
  customer: [string, number] | null;
  amount: number | null;
  case_id: string | null;
  review: "pending" | "done" | null;
  decision: string | null;
  presence: Record<"teller" | "customer" | "supervisor", number>;
}
export interface Followup {
  followup_id: string;
  session_id: string;
  customer_name: string;
  phone: string | null;
  case_id: string | null;
  reason: string;
  due_at: string;
  status: "open" | "done";
  result: string | null;
  note: string | null;
  completed_at: string | null;
}
export interface Report {
  report_id: string;
  session_id: string;
  case_id: string | null;
  payee: { name?: string; account?: string; status?: string };
  amount: number;
  text: string;
  drafted_at: string;
  status: "draft" | "submitted";
  submitted_at: string | null;
}
export interface Insights {
  patterns: { code: string; outcome: string; cases: number }[];
  proposals: { tool: string; proposed: number; approved: number; rejected: number }[];
  cases: { proposed: number; opened: number; declined: number };
  transactions: { status: string; n: number; amount: number }[];
}

/** 手機銀行轉帳被暫停後的待撥電話（GET /api/phone-tasks） */
export interface PhoneTask {
  task_id: string;
  user_id: string;
  customer_name: string;
  phone: string | null;
  transfer_id: string;
  rules: { code: string; label: string; detail: string; basis: string; source: string }[];
  context: string;
  created_at: string;
  phone_session_id: string | null;
  status: "open" | "started";
}
