// 手機銀行（模擬）API：對應 apps/api/src/raozha_api/mobile.py
// API 位址：EXPO_PUBLIC_API_URL（make up-lan 會印出來），登入頁也可以改。

export type Customer = { id: string; name: string; age: number | null };

export type Payee = {
  id: string;
  name: string;
  kind: "counterparty" | "relative";
  category: string | null;
  relation: string | null;
  account: string;
  status: string;
  times: number;
};

export type Movement = {
  type: string;
  channel: string;
  at: string;
  amount: number;
  direction: "in" | "out";
  to_name: string | null;
  method: string | null;
};

export type TransferStatus = "pending" | "posted" | "review" | "cancelled" | "held";

export type Transfer = {
  transfer_id: string;
  amount: number;
  payee_name: string;
  status: TransferStatus;
  message: string;
  requested_at: string;
};

export type DemoGroup = {
  key: "alert" | "suspicious" | "normal" | "business";
  label: string;
  hint: string;
  accounts: { name: string; account: string }[];
};

export type Home = {
  customer: Customer;
  account: { no: string; type: string; balance: number } | null;
  recent: Movement[];
  payees: Payee[];
  pending: Transfer[];
};

let base = (process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export const apiUrl = () => base;
export const setApiUrl = (u: string) => {
  base = u.trim().replace(/\/$/, "");
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${base}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : msg;
    } catch {}
    throw new ApiError(r.status, msg);
  }
  return r.json() as Promise<T>;
}

/** 轉帳時的操作訊號（C-12）：只送彙總後的特徵，不送原始觸控／打字紀錄或通話對象 */
export type AppSignals = {
  on_call: boolean;
  pasted_account: boolean;
  confirm_ms: number;
  app_switches: number;
  amount_edits: number;
};

export const api = {
  customers: () => call<Customer[]>("/api/mobile/customers"),
  demoAccounts: () => call<DemoGroup[]>("/api/mobile/demo-accounts"),
  home: (cid: string) => call<Home>(`/api/mobile/${cid}/home`),
  lookup: (cid: string, account: string) =>
    call<Payee>(`/api/mobile/${cid}/payees/lookup?account=${encodeURIComponent(account)}`),
  transfer: (cid: string, payee_id: string, amount: number, memo: string, signals?: AppSignals) =>
    call<Transfer>(`/api/mobile/${cid}/transfers`, {
      method: "POST",
      body: JSON.stringify({ payee_id, amount, memo, signals }),
    }),
  status: (cid: string, tid: string) => call<Transfer>(`/api/mobile/${cid}/transfers/${tid}`),
};

/** 金額讀法（長輩對「萬」比對位數直覺）：40000 → 「4 萬元」、123000 → 「12 萬 3,000 元」。 */
export function wan(n: number): string {
  if (!n) return "";
  const w = Math.floor(n / 10000);
  const r = n % 10000;
  if (!w) return `${r.toLocaleString("en-US")} 元`;
  return r ? `${w.toLocaleString("en-US")} 萬 ${r.toLocaleString("en-US")} 元` : `${w.toLocaleString("en-US")} 萬元`;
}

export const money = (n: number) => `NT$ ${Math.round(n).toLocaleString("en-US")}`;

// 後端的錯誤訊息轉成長輩看得懂的話
export function friendly(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.message.startsWith("insufficient")) return "帳戶餘額不足";
    if (e.status === 404) return "找不到這個帳號，請再確認一次";
    return "系統忙碌中，請稍後再試";
  }
  return "連不上銀行，請確認網路";
}
