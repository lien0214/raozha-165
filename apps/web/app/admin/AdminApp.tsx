"use client";

/* 主管端：8 個櫃台總覽＋覆核；服務之後的工作（3 天後電話關懷、警示帳戶通報、SOP 回饋）。
   櫃台狀態每 2 秒更新；選中的櫃台用 WebSocket 即時同步（與行員、客戶同一套）。 */

import { useCallback, useEffect, useState } from "react";
import { Toasts } from "@/components/common";
import { getJSON, money, postJSON, useCounter } from "@/lib/api";
import type { CounterRow, Followup, Insights, PhoneTask, Report, SupervisorView } from "@/lib/types";

type Tab = "counters" | "calls" | "followups" | "reports" | "insights";
const PHASE: Record<string, string> = {
  idle: "空閒",
  consent: "等待錄音同意",
  declined: "未錄音服務中",
  listening: "服務中",
  sop: "關懷提問中（已開案）",
};
const FU_RESULT: Record<string, string> = {
  reached_safe: "已聯絡，客戶安全",
  reached_concern: "已聯絡，仍有疑慮",
  no_answer: "未接聽",
};
const PATTERN_OUTCOME: Record<string, string> = {
  withdrew: "撤回",
  held: "暫緩",
  escalated: "主管暫緩",
  safe: "安全結案",
  unresolved: "無法判定",
};
const TX: Record<string, string> = { posted: "已入帳", cancelled: "已撤回", held: "暫緩", pending: "未處理" };
const day = (s: string) => new Date(s).toLocaleString("zh-TW", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });

function usePoll<T>(path: string, ms: number, onError: (m: string) => void) {
  const [data, setData] = useState<T | null>(null);
  const load = useCallback(() => {
    getJSON<T>(path)
      .then(setData)
      .catch((e) => onError(`讀取失敗：${e.message}`));
  }, [path, onError]);
  useEffect(() => {
    load();
    const t = setInterval(load, ms);
    return () => clearInterval(t);
  }, [load, ms]);
  return { data, reload: load };
}

function Review({ code }: { code: string }) {
  const { view, send } = useCounter<SupervisorView>("supervisor", code);
  if (!view?.pending)
    return (
      <section className="card">
        <h2>櫃台 {code}：沒有待覆核</h2>
        <p className="lead">行員送出覆核時，這裡會自動出現。</p>
      </section>
    );
  return (
    <section className="card">
      <div className="status warn" style={{ marginBottom: 12 }}>
        <i />
        櫃台 {code} 待覆核：{view.case_id}
      </div>
      <h2>
        {view.customer?.name}（{view.customer?.age} 歲）・{view.txn?.type === "transfer" ? "匯款" : "領現"} {money(view.txn?.amount ?? 0)}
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
  );
}

function Counters({ rows }: { rows: CounterRow[] }) {
  const [sel, setSel] = useState<string | null>(null);
  const pending = rows.find((r) => r.review === "pending")?.code;
  const code = sel ?? pending ?? rows[0]?.code ?? "01";
  return (
    <>
      <div className="ctr-grid">
        {rows.map((r) => (
          <button
            type="button"
            key={r.code}
            className={`ctr ${r.code === code ? "on" : ""} ${r.review === "pending" ? "alert" : ""} ${r.active ? "" : "idle"}`}
            onClick={() => setSel(r.code)}
          >
            <span className="ctr-code">櫃台 {r.code}</span>
            {r.review === "pending" && <span className="pill wait">待覆核</span>}
            <b>{r.customer ? `${r.customer[0]}・${r.customer[1]} 歲` : PHASE.idle}</b>
            <small>
              {r.active ? `${PHASE[r.phase] ?? r.phase}・${money(r.amount ?? 0)}` : r.presence.teller ? "行員在線" : "行員未上線"}
            </small>
          </button>
        ))}
      </div>
      <Review key={code} code={code} />
    </>
  );
}

function PhoneTasks({ rows, onError }: { rows: CounterRow[]; onError: (m: string) => void }) {
  /* 手機銀行轉帳被暫停 → 待撥電話。按「撥打」會在選的櫃台開一個電話服務（行員畫面照常）。 */
  const { data, reload } = usePoll<PhoneTask[]>("/api/phone-tasks", 3000, onError);
  const free = rows.filter((r) => !r.active).map((r) => r.code);
  const [ctr, setCtr] = useState<Record<string, string>>({});
  const start = async (t: PhoneTask) => {
    const code = ctr[t.task_id] ?? free[0];
    if (!code) return onError("沒有空的櫃台");
    try {
      await postJSON(`/api/phone-tasks/${t.task_id}/start`, { counter: code });
      reload();
    } catch (e) {
      onError(`無法開始：${(e as Error).message}`);
    }
  };
  if (!data) return null;
  if (!data.length)
    return (
      <section className="card">
        <h2>沒有待撥電話</h2>
        <p className="lead">手機銀行的轉帳被暫停時，會排進這裡。</p>
      </section>
    );
  return (
    <section className="card">
      <h2>待撥電話（手機銀行轉帳暫停）</h2>
      <ul className="queue">
        {data.map((t) => (
          <li key={t.task_id} className={t.status === "open" ? "open" : "done"}>
            <div className="q-head">
              <b>
                {t.customer_name}
                {t.phone ? `・${t.phone}` : ""}
              </b>
              <span className="muted">
                {t.task_id}・{day(t.created_at)}
              </span>
              {t.status !== "open" && <span className="pill off">已撥打（{t.phone_session_id}）</span>}
            </div>
            <ul className="q-body">
              {t.rules.map((r) => (
                <li key={r.code}>
                  <b>{r.label}</b>：{r.detail}
                </li>
              ))}
            </ul>
            <p className="q-body muted">{t.context}</p>
            {t.status === "open" && (
              <div className="q-act">
                <select
                  className="inp"
                  aria-label="要在哪個櫃台撥打"
                  value={ctr[t.task_id] ?? free[0] ?? ""}
                  onChange={(e) => setCtr({ ...ctr, [t.task_id]: e.target.value })}
                >
                  {free.map((c) => (
                    <option key={c} value={c}>
                      櫃台 {c}
                    </option>
                  ))}
                </select>
                <button type="button" className="btn btn-primary" disabled={!free.length} onClick={() => start(t)}>
                  撥打
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Followups({ onError }: { onError: (m: string) => void }) {
  const { data, reload } = usePoll<Followup[]>("/api/followups", 5000, onError);
  const [note, setNote] = useState<Record<string, string>>({});
  const done = async (id: string, result: string) => {
    try {
      await postJSON(`/api/followups/${id}/complete`, { result, note: note[id] ?? "" });
      reload();
    } catch (e) {
      onError(`無法完成：${(e as Error).message}`);
    }
  };
  if (!data) return null;
  if (!data.length)
    return (
      <section className="card">
        <h2>沒有電話關懷</h2>
        <p className="lead">結案時勾選「3 天後由行員電話關懷」，會排進這裡。</p>
      </section>
    );
  return (
    <section className="card">
      <h2>3 天後電話關懷</h2>
      <ul className="queue">
        {data.map((f) => (
          <li key={f.followup_id} className={f.status}>
            <div className="q-head">
              <b>
                {f.customer_name}
                {f.phone ? `・${f.phone}` : ""}
              </b>
              <span className="muted">
                {f.case_id ?? ""}・預定 {day(f.due_at)}
              </span>
              {f.status === "done" && <span className="pill off">{FU_RESULT[f.result ?? ""] ?? "完成"}</span>}
            </div>
            <p className="q-body">{f.reason}</p>
            {f.status === "open" ? (
              <div className="q-act">
                <input
                  className="inp"
                  placeholder="通話記錄（可留空）"
                  value={note[f.followup_id] ?? ""}
                  onChange={(e) => setNote({ ...note, [f.followup_id]: e.target.value })}
                  aria-label={`${f.customer_name} 通話記錄`}
                />
                {Object.entries(FU_RESULT).map(([k, t]) => (
                  <button type="button" key={k} className="btn btn-outline" onClick={() => done(f.followup_id, k)}>
                    {t}
                  </button>
                ))}
              </div>
            ) : (
              f.note && <p className="q-body muted">記錄：{f.note}</p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Reports({ onError }: { onError: (m: string) => void }) {
  const { data, reload } = usePoll<Report[]>("/api/reports", 5000, onError);
  const [edit, setEdit] = useState<Record<string, string>>({});
  const submit = async (r: Report) => {
    try {
      await postJSON(`/api/reports/${r.report_id}/submit`, { text: edit[r.report_id] ?? r.text });
      reload();
    } catch (e) {
      onError(`無法送出：${(e as Error).message}`);
    }
  };
  if (!data) return null;
  if (!data.length)
    return (
      <section className="card">
        <h2>沒有通報草稿</h2>
        <p className="lead">收款帳戶可疑、或 165 說明是詐騙手法時，結案會由 AI 草擬一份通報。</p>
      </section>
    );
  return (
    <section className="card">
      <h2>警示帳戶通報</h2>
      <p className="lead">AI 草擬、主管確認後送出。送出後內容不能再改。</p>
      <ul className="queue">
        {data.map((r) => (
          <li key={r.report_id} className={r.status}>
            <div className="q-head">
              <b>
                {r.payee.name}・{r.payee.account}
              </b>
              <span className="muted">
                {r.case_id}・{money(r.amount)}・{day(r.drafted_at)}
              </span>
              <span className={`pill ${r.status === "draft" ? "wait" : "off"}`}>{r.status === "draft" ? "草稿" : "已送出"}</span>
            </div>
            {r.status === "draft" ? (
              <>
                <textarea
                  className="ta"
                  aria-label={`${r.report_id} 內容`}
                  value={edit[r.report_id] ?? r.text}
                  onChange={(e) => setEdit({ ...edit, [r.report_id]: e.target.value })}
                />
                <div className="q-act">
                  <button type="button" className="btn btn-primary" onClick={() => submit(r)}>
                    確認送出
                  </button>
                </div>
              </>
            ) : (
              <pre className="q-pre">{r.text}</pre>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

function InsightsTab({ onError }: { onError: (m: string) => void }) {
  const { data } = usePoll<Insights>("/api/insights", 10000, onError);
  const [labels, setLabels] = useState<Record<string, string>>({});
  useEffect(() => {
    getJSON<{ patterns: Record<string, string> }>("/api/meta")
      .then((m) => setLabels(m.patterns ?? {}))
      .catch(() => {});
  }, []);
  if (!data) return null;
  const byCode: Record<string, Record<string, number>> = {};
  for (const p of data.patterns) (byCode[p.code] ??= {})[p.outcome] = p.cases;
  return (
    <>
      <section className="card">
        <h2>SOP 回饋</h2>
        <p className="lead">每次結案勾選「回饋案例庫」都會累積在這裡，用來調整 AI 的提示與提問順序。</p>
        <div className="stats">
          <div className="stat">
            <b>{data.cases.proposed}</b>
            <span>AI 提議開案</span>
          </div>
          <div className="stat">
            <b>{data.cases.opened}</b>
            <span>行員同意開案</span>
          </div>
          <div className="stat">
            <b>{data.cases.declined}</b>
            <span>行員不開案</span>
          </div>
          {data.transactions.map((t) => (
            <div className="stat" key={t.status}>
              <b>{t.n}</b>
              <span>交易{TX[t.status] ?? t.status}</span>
            </div>
          ))}
        </div>
      </section>
      <section className="card">
        <h2>AI 提議的採用率</h2>
        <table className="tbl">
          <thead>
            <tr>
              <th>提議</th>
              <th>次數</th>
              <th>採用</th>
              <th>拒絕</th>
            </tr>
          </thead>
          <tbody>
            {data.proposals.map((p) => (
              <tr key={p.tool}>
                <td>{p.tool}</td>
                <td>{p.proposed}</td>
                <td>{p.approved}</td>
                <td>{p.rejected}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="card">
        <h2>話術特徵與案件結果</h2>
        <table className="tbl">
          <thead>
            <tr>
              <th>特徵</th>
              {Object.values(PATTERN_OUTCOME).map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(byCode).map(([code, o]) => (
              <tr key={code}>
                <td>{labels[code] ?? code}</td>
                {Object.keys(PATTERN_OUTCOME).map((k) => (
                  <td key={k}>{o[k] ?? ""}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

export default function AdminApp() {
  const [tab, setTab] = useState<Tab>("counters");
  const [toasts, setToasts] = useState<{ id: number; msg: string }[]>([]);
  const onError = useCallback((msg: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, msg }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 2600);
  }, []);
  const { data: rows } = usePoll<CounterRow[]>("/api/counters", 2000, onError);
  const waiting = rows?.filter((r) => r.review === "pending").length ?? 0;
  const tabs: [Tab, string][] = [
    ["counters", waiting ? `櫃台（${waiting} 待覆核）` : "櫃台"],
    ["calls", "待撥電話"],
    ["followups", "電話關懷"],
    ["reports", "通報"],
    ["insights", "SOP 回饋"],
  ];
  return (
    <>
      <header className="topbar">
        <div className="logo">
          <span className="logo-mark">饒</span>饒炸165<small>主管</small>
        </div>
        <span className="demo-tag">模擬資料</span>
        <nav className="tabs" aria-label="主管功能">
          {tabs.map(([k, t]) => (
            <button type="button" key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
              {t}
            </button>
          ))}
        </nav>
        <div className="spacer" />
      </header>
      <main className="main center admin">
        <div className="admin-wrap">
          {tab === "counters" && rows && <Counters rows={rows} />}
          {tab === "calls" && rows && <PhoneTasks rows={rows} onError={onError} />}
          {tab === "followups" && <Followups onError={onError} />}
          {tab === "reports" && <Reports onError={onError} />}
          {tab === "insights" && <InsightsTab onError={onError} />}
        </div>
      </main>
      <Toasts items={toasts} />
    </>
  );
}
