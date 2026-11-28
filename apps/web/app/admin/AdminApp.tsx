"use client";

/* 主管覆核（最小版）：看到覆核請求、摘要與最近對話，決定暫緩或依客戶意願辦理。 */

import { Toasts } from "@/components/common";
import { money, useCounter, useCounterCode } from "@/lib/api";
import type { SupervisorView } from "@/lib/types";

export default function AdminApp() {
  const { view, connected, toasts, send } = useCounter<SupervisorView>("supervisor");
  const code = useCounterCode();
  return (
    <>
      <header className="topbar">
        <div className="logo">
          <span className="logo-mark">饒</span>饒炸165<small>主管覆核</small>
        </div>
        <span className="demo-tag">模擬資料</span>
        <div className="spacer" />
        <span className="pill off">{connected ? `櫃台 ${code}` : "未連線"}</span>
      </header>
      <main className="main center">
        <div style={{ width: "100%", maxWidth: 860 }}>
          {!view?.pending ? (
            <section className="card">
              <h2>目前沒有待覆核的案件</h2>
              <p className="lead">行員送出覆核時，這裡會自動出現。</p>
            </section>
          ) : (
            <section className="card">
              <div className="status warn" style={{ marginBottom: 12 }}>
                <i />
                待覆核：{view.case_id}
              </div>
              <h2>
                {view.customer?.name}（{view.customer?.age} 歲）・{view.txn?.type === "transfer" ? "匯款" : "領現"}{" "}
                {money(view.txn?.amount ?? 0)}
              </h2>
              <p className="lead">{view.summary}</p>
              <dl className="facts2 wide">
                {view.facts?.map(([a, b, c], i) => (
                  <div key={i} style={{ display: "contents" }}>
                    <dt>{a}</dt>
                    <dd className={c}>{b}</dd>
                  </div>
                ))}
              </dl>
              {!!view.waiting_tools?.length && <p className="muted-note">等你核准才會執行：{view.waiting_tools.join("、")}</p>}
              <h5 className="h5">最近的對話</h5>
              <div className="script" style={{ fontSize: 14 }}>
                {view.turns?.map((t, i) => (
                  <div key={i}>
                    <b>{t.who}：</b>
                    {t.text}
                  </div>
                ))}
              </div>
              <div className="actions">
                <button type="button" className="btn btn-outline" onClick={() => send("review", { result: "proceed" })}>
                  依客戶意願辦理
                </button>
                <button type="button" className="btn btn-primary" onClick={() => send("review", { result: "hold" })}>
                  暫緩交易，等家人到場
                </button>
              </div>
            </section>
          )}
        </div>
      </main>
      <Toasts items={toasts} />
    </>
  );
}
