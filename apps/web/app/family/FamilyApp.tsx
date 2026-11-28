"use client";

/* 模擬家人手機：主管核准「通知指定聯絡人」後，訊息會出現在這裡（notify.py 的 inbox 管道）。
   demo 時用另一支手機開這頁；有設定 LINE 的話，同一則訊息也會推播到 LINE。 */

import { useEffect, useState } from "react";
import { getJSON } from "@/lib/api";

interface Note {
  notification_id: string;
  customer_name: string;
  to_contact: { name?: string; relation?: string; phone?: string };
  text: string;
  queued_at: string;
  deliveries: { channel: string; status: string; error?: string | null; at: string }[];
}

const hm = (s: string) => new Date(s).toLocaleTimeString("zh-TW", { hour: "2-digit", minute: "2-digit" });

export default function FamilyApp() {
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const load = () =>
      getJSON<Note[]>("/api/notifications?limit=20")
        .then((n) => {
          setNotes(n);
          setErr("");
        })
        .catch((e) => setErr(e.message));
    load();
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, []);
  const sent = (n: Note) => n.deliveries.filter((d) => d.status === "sent").map((d) => d.channel);
  return (
    <div className="phone">
      <header className="ph-top">
        <b>訊息</b>
        <small>模擬家人手機・只顯示模擬資料</small>
      </header>
      <main className="ph-list">
        {err && <p className="ph-err">連不到系統：{err}</p>}
        {notes && !notes.length && <p className="ph-empty">還沒有訊息。主管核准「通知指定聯絡人」後會出現在這裡。</p>}
        {notes?.map((n) => (
          <article key={n.notification_id} className="ph-msg">
            <div className="ph-from">
              饒炸165 銀行通知 <span>{hm(n.queued_at)}</span>
            </div>
            <p>{n.text}</p>
            <div className="ph-meta">
              收件：{n.to_contact.relation} {n.to_contact.name}
              {n.to_contact.phone ? `・${n.to_contact.phone}` : ""}・已送達：{sent(n).join("、") || "傳送中"}
            </div>
            <a className="ph-call" href="tel:165">
              撥打 165 反詐騙專線
            </a>
          </article>
        ))}
      </main>
    </div>
  );
}
