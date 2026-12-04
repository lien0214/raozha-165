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
  ref?: string; // 手機銀行轉帳編號（被暫停後交給電話服務）
  patterns?: string[];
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
  source?: "typed" | "mic" | "phone"; // 這句怎麼來的（打字補記／麥克風／電話）
  emotion?: { label: string; score: number } | null; // 聲音情緒（ASR 旁路，只有客戶的話）
}
/** 前半段要問清楚的一項資訊（SOP v3 slots） */
export interface Slot {
  id: string;
  label: string;
  ask: string;
  st: "todo" | "asked" | "known" | "skip";
  ev: string;
  by: string;
}
/** 後半段（有疑點時）的處置步驟，由輕到重 */
export interface Step {
  id: "case" | "family" | "call165";
  label: string;
  optional: boolean;
  st: "todo" | "done" | "skipped" | "na";
  res: string;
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
export interface SimilarTurn {
  id: string;
  group: string;
  title: string;
  teller_q: string;
  customer: string;
  codes: string[];
  next_q: string;
  outcome: string;
  cos: number | null;
  score: number;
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
  image?: string; // 虛構案例的插圖（public/cases/<id>.png）
}
export interface TellerView {
  session_id: string;
  counter: string;
  phase: "none" | "consent" | "declined" | "listening" | "sop" | "closed";
  txn_status: "pending" | "posted" | "cancelled" | "held";
  channel: "counter" | "phone";
  stage: "none" | "gather" | "intervene" | "decide"; // 問清楚 → 有疑點的處置 → 客戶決定（不分級）
  case_id: string | null;
  customer: CustomerDetail;
  txn: Txn;
  recording: boolean;
  turns: Turn[];
  slots: Slot[];
  steps: Step[];
  doubts: string[];
  instr: {
    stage: "gather" | "intervene" | "decide";
    goal: string;
    title: string;
    mode: "do" | "listen" | "decide" | "call" | "step";
    done: string | null;
    asks: string[];
    suggested?: string | null; // LLM 依對話改寫的問法（asks 的第一句）
    slot?: string; // 正在問的資訊
    step?: Step["id"]; // 正在做的處置
    optional?: boolean;
    why?: string[]; // 為什麼要處置（疑點）
    note?: string; // 客戶想直接辦：先這樣說明
  } | null;
  pending_tool:
    | (Tool & { title: string; btn: string; why?: string; script?: string })
    | null;
  tools: Tool[];
  cues: {
    key: string;
    cls: string;
    tag: string;
    text: string;
    say?: string[];
    src?: string;
  }[];
  status: [string, string];
  summary: string;
  facts: [string, string, string][];
  matches: Match[];
  similar_turns?: SimilarTurn[]; // 對話 RAG：過去示範對話裡最像的一刻（只給行員看）
  patterns: { code: string; label: string; src: string }[];
  proposal: {
    open: boolean;
    n: number;
    quotes?: { text: string; t: number }[];
    reason?: string;
    signals: string[];
  };
  declines: string[];
  push: {
    kind: string;
    label: string;
    case_id: string | null;
    state: "sent" | "read";
  } | null;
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
  screen:
    | "standby"
    | "consent"
    | "serving"
    | "safety"
    | "case"
    | "compare"
    | "calling"
    | "family_call"
    | "withdrawn"
    | "held";
  relation?: string;
  can_speak: boolean;
  customer_name?: string;
  case?: {
    id: string;
    type: string;
    title: string;
    body: string[];
    src: string;
    image?: string;
  };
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
  proposals: {
    tool: string;
    proposed: number;
    approved: number;
    rejected: number;
  }[];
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
  rules: {
    code: string;
    label: string;
    detail: string;
    basis: string;
    source: string;
  }[];
  context: string;
  created_at: string;
  phone_session_id: string | null;
  status: "open" | "started";
  offered_to?: string[];
}

/* 派單通知（待撥電話）：閒置櫃台都會收到，先接先得 */
export interface Offer {
  task_id: string;
  customer_name: string;
  phone: string | null;
  amount: number | null;
  rules: string[];
  created_at: string;
}
