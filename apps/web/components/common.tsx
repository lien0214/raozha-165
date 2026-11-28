"use client";

import { useState } from "react";
import type { Toast } from "@/lib/api";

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

