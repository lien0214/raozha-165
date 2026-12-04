/* 靜態展示模式（GitHub Pages）：不連 api，改播放事先錄好的步驟（真系統跑出來的畫面狀態）。
   只有 NEXT_PUBLIC_DEMO=1 建置時開啟（scripts/demo/build.sh）；一般建置這些程式不會執行。
   行員端、客戶端兩個分頁用 BroadcastChannel＋localStorage 同步目前是第幾步。 */
"use client";

import { useCallback, useEffect, useState } from "react";

export const DEMO = process.env.NEXT_PUBLIC_DEMO === "1";
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const KEY = "thor-demo-step";

export type DemoStep = { caption: string; teller: unknown; customer: unknown };
export type DemoData = { steps: DemoStep[]; rest: Record<string, unknown> };

let data: DemoData | null = null;
let loading: Promise<DemoData> | null = null;
export function loadDemo(): Promise<DemoData> {
  if (data) return Promise.resolve(data);
  loading ??= fetch(`${BASE}/demo/steps.json`)
    .then((r) => r.json())
    .then((d: DemoData) => (data = d));
  return loading;
}

const channel = () =>
  typeof BroadcastChannel === "undefined"
    ? null
    : new BroadcastChannel("thor-demo");

function readStep(): number {
  try {
    return Number(localStorage.getItem(KEY) ?? 0) || 0;
  } catch {
    return 0;
  }
}

export function setDemoStep(i: number) {
  const n = data?.steps.length ?? 1;
  const v = Math.max(0, Math.min(n - 1, i));
  try {
    localStorage.setItem(KEY, String(v));
  } catch {}
  channel()?.postMessage(v);
  window.dispatchEvent(new CustomEvent("thor-demo", { detail: v }));
}

/** 目前第幾步（兩個分頁同步） */
export function useDemoStep(): [DemoData | null, number] {
  const [d, setD] = useState<DemoData | null>(data);
  const [i, setI] = useState(0);
  useEffect(() => {
    loadDemo().then(setD);
    setI(readStep());
    const ch = channel();
    if (ch) ch.onmessage = (e) => setI(Number(e.data));
    const local = (e: Event) => setI((e as CustomEvent<number>).detail);
    const storage = (e: StorageEvent) => e.key === KEY && setI(readStep());
    window.addEventListener("thor-demo", local);
    window.addEventListener("storage", storage);
    return () => {
      ch?.close();
      window.removeEventListener("thor-demo", local);
      window.removeEventListener("storage", storage);
    };
  }, []);
  return [d, i];
}

/** 取代 useCounter：畫面來自錄好的步驟；任何操作都前進一步 */
export function useDemoCounter<V>(role: "teller" | "customer" | "supervisor") {
  const [d, i] = useDemoStep();
  const step = d?.steps[i];
  const view = (
    step ? (role === "customer" ? step.customer : step.teller) : null
  ) as V | null;
  const send = useCallback(() => setDemoStep(i + 1), [i]);
  const noop = useCallback(() => {}, []);
  return {
    view,
    presence: { teller: 1, customer: 1, supervisor: 0 },
    connected: true,
    toasts: [] as { id: number; msg: string; code?: string | null }[],
    send,
    pushToast: noop as (msg: string, code?: string | null) => void,
    live: {},
    levels: {},
    offer: null,
  };
}

export async function demoGet<T>(path: string): Promise<T> {
  const d = await loadDemo();
  return (d.rest[path] ?? d.rest[path.replace(/\/[^/]+$/, "/:id")] ?? []) as T;
}

export async function demoPost<T>(): Promise<T> {
  const d = await loadDemo();
  setDemoStep(readStep() + 1);
  return {} as T;
  void d;
}

/** 右下角的播放控制（兩個分頁都有）；鍵盤 → ← 也可以 */
export function DemoBar({ who }: { who: "teller" | "customer" }) {
  const [d, i] = useDemoStep();
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT") return;
      if (e.key === "ArrowRight") setDemoStep(readStep() + 1);
      if (e.key === "ArrowLeft") setDemoStep(readStep() - 1);
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, []);
  if (!d) return null;
  const n = d.steps.length;
  const other =
    who === "teller" ? `${BASE}/copilot/customer/` : `${BASE}/copilot/`;
  return (
    <div
      style={{
        position: "fixed",
        right: 16,
        bottom: 16,
        zIndex: 50,
        maxWidth: 460,
        background: "#141a26",
        color: "#fff",
        borderRadius: 14,
        padding: "12px 14px",
        boxShadow: "0 6px 24px rgba(0,0,0,.25)",
        font: "15px/1.45 -apple-system,'PingFang TC','Noto Sans TC',sans-serif",
      }}
    >
      <div style={{ fontSize: 12, opacity: 0.7 }}>
        展示模式・第 {i + 1} / {n} 步・資料為真實系統錄下的模擬案例
      </div>
      <div style={{ margin: "4px 0 10px", fontWeight: 700 }}>
        {d.steps[i]?.caption}
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {(
          [
            ["◀ 上一步", () => setDemoStep(i - 1), i === 0],
            ["下一步 ▶", () => setDemoStep(i + 1), i >= n - 1],
            ["重來", () => setDemoStep(0), false],
          ] as const
        ).map(([t, f, dis]) => (
          <button
            key={t}
            type="button"
            onClick={f}
            disabled={dis}
            style={{
              background: t.startsWith("下一步") ? "#cc2b25" : "#2b3343",
              color: "#fff",
              border: 0,
              borderRadius: 9,
              padding: "7px 12px",
              cursor: dis ? "default" : "pointer",
              opacity: dis ? 0.4 : 1,
              font: "inherit",
            }}
          >
            {t}
          </button>
        ))}
        <a
          href={other}
          target="_blank"
          rel="noreferrer"
          style={{ color: "#fff", alignSelf: "center", marginLeft: 6 }}
        >
          {who === "teller" ? "開客戶螢幕 ↗" : "開行員端 ↗"}
        </a>
      </div>
    </div>
  );
}
