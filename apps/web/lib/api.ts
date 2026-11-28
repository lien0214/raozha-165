/* 與 apps/api 溝通：REST（選客戶、開始服務）＋ 每個櫃台一條 WebSocket（畫面狀態與指令）。
   畫面需要的資料全部由 api 算好（apps/api/src/raozha_api/session.py 的 *_view）。 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export function apiBase(): string {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL;
  if (typeof window === "undefined") return "http://localhost:8000";
  return `${window.location.protocol}//${window.location.hostname}:8000`;
}

export function counterCode(): string {
  if (typeof window !== "undefined") {
    const q = new URLSearchParams(window.location.search).get("counter");
    if (q && /^[\w-]{1,12}$/.test(q)) return q;
  }
  return process.env.NEXT_PUBLIC_COUNTER ?? "03";
}

/* 櫃台代號只在瀏覽器端讀（網址 ?counter=），避免伺服器渲染與瀏覽器不一致 */
export function useCounterCode(): string {
  const [code, setCode] = useState("");
  useEffect(() => setCode(counterCode()), []);
  return code;
}

export async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(`${apiBase()}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}

export async function postJSON<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`${apiBase()}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    let msg = await r.text();
    try {
      msg = JSON.parse(msg).detail ?? msg;
    } catch {}
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return r.json();
}

export interface Toast {
  id: number;
  msg: string;
  code?: string | null;
}
export type Role = "teller" | "customer" | "supervisor";
export type Presence = Record<Role, number>;

/* 連上櫃台：收 state、送指令、斷線自動重連 */
export function useCounter<V>(role: Role) {
  const [view, setView] = useState<V | null>(null);
  const [presence, setPresence] = useState<Presence>({ teller: 0, customer: 0, supervisor: 0 });
  const [connected, setConnected] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [live, setLive] = useState<Partial<Record<Role, string>>>({});
  const ws = useRef<WebSocket | null>(null);
  const seq = useRef(0);

  const pushToast = useCallback((msg: string, code?: string | null) => {
    const id = ++seq.current;
    setToasts((t) => [...t, { id, msg, code }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 2600);
  }, []);

  useEffect(() => {
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    const open = () => {
      const url = `${apiBase().replace(/^http/, "ws")}/api/counters/${counterCode()}/ws?role=${role}`;
      const s = new WebSocket(url);
      ws.current = s;
      s.onopen = () => setConnected(true);
      s.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.type === "state") {
          setView(m.view);
          if (m.presence) setPresence(m.presence);
          setLive(m.live ?? {});
          for (const t of m.toasts ?? []) pushToast(t.msg, t.code);
        } else if (m.type === "error") {
          pushToast(`無法執行：${m.msg}`);
        }
      };
      s.onclose = () => {
        setConnected(false);
        if (!closed) retry = setTimeout(open, 1000);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(retry);
      ws.current?.close();
    };
  }, [role, pushToast]);

  const send = useCallback((cmd: string, args?: Record<string, unknown>) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ cmd, args: args ?? {} }));
  }, []);

  return { view, presence, connected, toasts, send, pushToast, live };
}

export function hhmmss(t: number): string {
  const d = new Date(t * 1000);
  return [d.getHours(), d.getMinutes(), d.getSeconds()].map((n) => String(n).padStart(2, "0")).join(":");
}
export const hhmm = (t: number) => hhmmss(t).slice(0, 5);
export const money = (n: number) => `NT$ ${Math.round(n).toLocaleString("en-US")}`;
