/* 與 apps/api 溝通：REST（選客戶、開始服務）＋ 每個櫃台一條 WebSocket（畫面狀態與指令）。
   畫面需要的資料全部由 api 算好（apps/api/src/raozha_api/session.py 的 *_view）。 */
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { DEMO, demoGet, demoPost, useDemoCounter } from "./demo";
import type { Offer } from "./types";

declare global {
  interface Window {
    __RAOZHA__?: { apiPort: number; apiUrl: string }; // app/layout.tsx 從 config.yaml 帶進來
  }
}

export function apiBase(): string {
  if (process.env.NEXT_PUBLIC_API_URL) return process.env.NEXT_PUBLIC_API_URL;
  if (typeof window === "undefined") return "http://localhost:8000";
  const c = window.__RAOZHA__;
  if (c?.apiUrl) return c.apiUrl;
  return `${window.location.protocol}//${window.location.hostname}:${c?.apiPort ?? 8000}`;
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
  if (DEMO) return demoGet<T>(path);
  const r = await fetch(`${apiBase()}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}

export async function postJSON<T>(path: string, body: unknown): Promise<T> {
  if (DEMO) return demoPost<T>();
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

/* 連上櫃台：收 state、送指令、斷線自動重連（展示模式改播錄好的步驟） */
export const useCounter: <V>(
  role: Role,
  code?: string,
) => ReturnType<typeof realUseCounter<V>> = DEMO
  ? (useDemoCounter as never)
  : realUseCounter;

function realUseCounter<V>(role: Role, code?: string) {
  const [view, setView] = useState<V | null>(null);
  const [presence, setPresence] = useState<Presence>({
    teller: 0,
    customer: 0,
    supervisor: 0,
  });
  const [connected, setConnected] = useState(false);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [live, setLive] = useState<Partial<Record<Role, string>>>({});
  const [levels, setLevels] = useState<Partial<Record<Role, number>>>({});
  const [offer, setOffer] = useState<Offer | null>(null);
  const decay = useRef<Partial<Record<Role, ReturnType<typeof setTimeout>>>>(
    {},
  );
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
      const url = `${apiBase().replace(/^http/, "ws")}/api/counters/${code ?? counterCode()}/ws?role=${role}`;
      const s = new WebSocket(url);
      ws.current = s;
      s.onopen = () => setConnected(true);
      s.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.type === "state") {
          setView(m.view);
          if (m.presence) setPresence(m.presence);
          setLive(m.live ?? {});
          if (role === "teller") setOffer(m.offer ?? null);
          for (const t of m.toasts ?? []) pushToast(t.msg, t.code);
        } else if (m.type === "level") {
          // 另一端麥克風的音量（api 每 150 ms 最多送一次）；沒有新資料就歸零
          const r = m.role as Role;
          setLevels((l) => ({ ...l, [r]: m.v }));
          clearTimeout(decay.current[r]);
          decay.current[r] = setTimeout(
            () => setLevels((l) => ({ ...l, [r]: 0 })),
            400,
          );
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
  }, [role, code, pushToast]);

  const send = useCallback((cmd: string, args?: Record<string, unknown>) => {
    if (ws.current?.readyState === WebSocket.OPEN)
      ws.current.send(JSON.stringify({ cmd, args: args ?? {} }));
  }, []);

  return {
    view,
    presence,
    connected,
    toasts,
    send,
    pushToast,
    live,
    levels,
    offer,
  };
}

export function hhmmss(t: number): string {
  const d = new Date(t * 1000);
  return [d.getHours(), d.getMinutes(), d.getSeconds()]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
export const hhmm = (t: number) => hhmmss(t).slice(0, 5);
export const money = (n: number) =>
  `NT$ ${Math.round(n).toLocaleString("en-US")}`;
