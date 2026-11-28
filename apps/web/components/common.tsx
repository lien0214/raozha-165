"use client";

import { useState } from "react";
import type { Toast } from "@/lib/api";
import type { MicState } from "@/lib/mic";

/* 模擬麥克風：送出的文字 = ASR 定稿 */
export function MicInput({ enabled, onSay, who, hint }: { enabled: boolean; onSay: (t: string) => void; who: string; hint?: string }) {
  const [text, setText] = useState("");
  return (
    <form
      className="mic"
      onSubmit={(e) => {
        e.preventDefault();
        if (!text.trim() || !enabled) return;
        onSay(text.trim());
        setText("");
      }}
    >
      <span className="mic-ic" aria-hidden="true">
        🎙
      </span>
      <input
        aria-label={`模擬麥克風（${who}）`}
        placeholder={enabled ? `模擬麥克風（${who}）：輸入說的話，Enter 送出` : (hint ?? "目前沒有在錄音")}
        value={text}
        disabled={!enabled}
        onChange={(e) => setText(e.target.value)}
      />
      <button type="submit" className="btn btn-outline" disabled={!enabled || !text.trim()}>
        送出
      </button>
    </form>
  );
}

export function Toasts({ items }: { items: Toast[] }) {
  return (
    <div className="toasts" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className="toast">
          {t.msg}
          {t.code && <code>{t.code}</code>}
        </div>
      ))}
    </div>
  );
}


/* 麥克風開關＋音量 */
export function MicButton({ state, level, onStart, onStop, enabled, big }: {
  state: MicState;
  level: number;
  onStart: () => void;
  onStop: () => void;
  enabled: boolean;
  big?: boolean;
}) {
  const on = state === "on" || state === "starting";
  return (
    <button
      type="button"
      className={`micbtn ${on ? "on" : ""} ${big ? "big" : ""}`}
      disabled={!enabled && !on}
      onClick={on ? onStop : onStart}
      aria-pressed={on}
    >
      <span className="micdot" style={{ transform: `scale(${1 + Math.min(level * 3, 1.2)})` }} />
      {state === "starting" ? "連線中…" : on ? "收音中・按一下停止" : "🎙 開麥克風"}
    </button>
  );
}
