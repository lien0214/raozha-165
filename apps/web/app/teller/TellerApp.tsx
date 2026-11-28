"use client";

/* 饒炸165 行員工作台：版面與互動沿用 design/teller.html v0.1.0，資料與判斷全部來自 api（WebSocket）。
   音訊先用「模擬麥克風」文字輸入代替：送出的文字就是 ASR 定稿的逐字稿。 */

import { createContext, type ReactNode, useContext, useEffect, useMemo, useRef, useState } from "react";
import { MicButton, MicInput, Toasts } from "@/components/common";
import { useMic } from "@/lib/mic";
import { counterCode, getJSON, hhmm, hhmmss, money, postJSON, type Presence, useCounter, useCounterCode } from "@/lib/api";
import type { CustomerDetail, CustomerRow, Match, Meta, Payee, TellerView } from "@/lib/types";

type Send = (cmd: string, args?: Record<string, unknown>) => void;
type ModalKind = "decline" | "goal" | "case" | "compare" | "tools" | "note" | "review" | "safety" | null;
interface UI {
  modal: ModalKind;
  goalKey: string | null;
  caseId: string | null;
  declineReason: string | null;
  speak: boolean;
  drawer: boolean;
  menu: boolean;
  closing: { outcome: string; reason: string; follows: string[] } | null;
  showDecide: boolean;
}
const UI0: UI = {
  modal: null,
  goalKey: null,
  caseId: null,
  declineReason: null,
  speak: false,
  drawer: false,
  menu: false,
  closing: null,
  showDecide: false,
};

interface CtxT {
  V: TellerView;
  send: Send;
  ui: UI;
  set: (p: Partial<UI>) => void;
  meta: Meta | null;
  live: Partial<Record<string, string>>;
  levels: Partial<Record<string, number>>;
  mic: ReturnType<typeof useMic>;
}
const Ctx = createContext<CtxT | null>(null);
const useT = () => useContext(Ctx) as CtxT;

/* api 已經 escape 過再加 <mark>，可以直接當 HTML */
const Html = ({ html }: { html: string }) => <p dangerouslySetInnerHTML={{ __html: html }} />;

const has = (V: TellerView, code: string) => V.patterns.some((p) => p.code === code);

function screenLabel(V: TellerView): string {
  if (V.phase === "consent") return "錄音與資料使用告知";
  if (V.phase === "closed") return "待機畫面";
  if (V.push?.state === "sent") return V.push.label;
  if (V.call === "calling") return "165 通話中（擴音）";
  if (V.decision === "withdraw") return "交易已撤回";
  if (V.decision === "hold" || V.review_result === "hold") return "交易暫緩";
  return "服務進行中";
}

/* ================================================================ 共用 */

function Topbar({ V, presence, connected }: { V: TellerView | null; presence: Presence; connected: boolean }) {
  const ctx = useContext(Ctx);
  const code = useCounterCode();
  let pill: ReactNode;
  if (!connected) pill = <span className="pill paused">未連線（重試中）</span>;
  else if (!V || V.phase === "none") pill = <span className="pill off">尚未開始服務</span>;
  else if (V.phase === "consent") pill = <span className="pill wait">等待客戶同意錄音</span>;
  else if (V.phase === "declined") pill = <span className="pill off">未錄音</span>;
  else if (V.phase === "closed") pill = <span className="pill off">服務已結束</span>;
  else if (!V.recording) pill = <span className="pill paused">錄音已暫停</span>;
  else
    pill = (
      <span className="pill rec">
        <i />聆聽中
      </span>
    );
  return (
    <header className="topbar">
      <div className="logo">
        <span className="logo-mark">饒</span>饒炸165<small>臨櫃關懷工作台</small>
      </div>
      <span className="demo-tag">模擬資料</span>
      <div className="spacer" />
      {V?.channel === "phone" ? (
        <span className="screenchip">📞 電話服務（客戶沒有螢幕）</span>
      ) : (
      <span className="screenchip">
        客戶螢幕：
        <b className={presence.customer ? "" : "muted"}>{presence.customer ? (V && V.phase !== "none" ? screenLabel(V) : "待機畫面") : "未連線"}</b>
      </span>
      )}
      {pill}
      {ctx && V && V.phase !== "none" && (
        <div className="menuwrap">
          <button type="button" className="btn btn-ghost topbtn" onClick={() => ctx.set({ menu: !ctx.ui.menu })}>
            紀錄 ▾
          </button>
          {ctx.ui.menu && (
            <div className="menu">
              <button type="button" onClick={() => ctx.set({ menu: false, modal: "tools" })}>
                AI 查詢的資料<span>{V.tools.filter((x) => x.auto).length}</span>
              </button>
              <button type="button" onClick={() => ctx.set({ menu: false, drawer: true })}>
                稽核紀錄<span>{V.events.length}</span>
              </button>
            </div>
          )}
        </div>
      )}
      <span className="who">
        櫃台 {code}
        {V?.t ? `・${hhmm(V.t)}` : ""}
      </span>
    </header>
  );
}

function CaseStrip() {
  const { V, set } = useT();
  const cur = V.phase === "sop" ? V.instr?.goal : null;
  return (
    <section className="case">
      <div className="kv">
        <span>案件</span>
        <b>{V.case_id || <span className="muted">尚未開案</span>}</b>
      </div>
      <div className="kv">
        <span>客戶</span>
        <b>
          {V.customer.name}・{V.customer.age} 歲
        </b>
      </div>
      <div className="kv amount">
        <span>
          {V.channel === "phone" ? "📞 電話・" : "臨櫃"}
          {V.txn.type === "transfer" ? "匯出" : "提領現金"}
        </span>
        <b>{money(V.txn.amount)}</b>
      </div>
      {V.review && <span className="review-chip">主管覆核{V.review === "pending" ? "中" : "完成"}</span>}
      {V.goals.length > 0 && (
        <div className="goals">
          {V.goals.map((g) => (
            <button
              type="button"
              key={g.key}
              className={`gl ${g.st} ${g.key === cur ? "cur" : ""}`}
              title={g.ev}
              onClick={() => set({ modal: "goal", goalKey: g.key })}
            >
              <span className="n">{g.st === "ok" ? "✓" : g.st === "doubt" ? "!" : ""}</span>
              {g.label}
              {g.reopen && <small>重新確認</small>}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

const Bottombar = ({ left, right }: { left?: ReactNode; right?: ReactNode }) =>
  left || right ? (
    <footer className="bottombar">
      {left}
      <div className="spacer" />
      {right}
    </footer>
  ) : null;

/* 真的音量：行員自己的麥克風（本機）＋客戶的麥克風（api 轉送）。沒有人說話時是平的。 */
function Wave({ on, level }: { on: boolean; level: number }) {
  const v = on ? Math.min(1, level * 2.5) : 0;
  return (
    <span className={`wave ${on ? "on" : ""}`} aria-hidden="true" title={on ? "麥克風音量" : "錄音已暫停"}>
      {Array.from({ length: 32 }, (_, i) => (
        <i key={i} style={{ height: `${12 + v * (40 + ((i * 53) % 60))}%` }} />
      ))}
    </span>
  );
}

function TranscriptPanel() {
  const { V, send, set, live: cap, mic, levels } = useT();
  const ref = useRef<HTMLDivElement>(null);
  const n = V.turns.length;
  const capT = cap.teller ?? "";
  const capC = cap.customer ?? "";
  useEffect(() => {
    if (ref.current && n + capT.length + capC.length >= 0) ref.current.scrollTop = ref.current.scrollHeight;
  }, [n, capT, capC]);
  const live = V.phase === "listening" || V.phase === "sop";
  return (
    <section className="panel tx">
      <div className="tx-head">
        <b>逐字稿</b>
        {live && (
          <>
            <Wave on={V.recording} level={Math.max(mic.level, levels.customer ?? 0)} />
            <button type="button" className="link" onClick={() => send("toggle_rec")}>
              {V.recording ? "暫停" : "恢復錄音"}
            </button>
          </>
        )}
        <div className="spacer" />
        <MicButton state={mic.state} level={mic.level} onStart={mic.start} onStop={mic.stop} enabled={live && V.recording} />
        {live && (
          <button type="button" className="link" onClick={() => set({ modal: "note" })}>
            ＋記錄觀察
          </button>
        )}
      </div>
      <div className="tx-body" ref={ref}>
        {V.turns.length ? (
          V.turns.map((x) => (
            <div key={x.id} className={`turn ${x.sp === "C" ? "c" : x.sp === "T" ? "old" : "x"} ${x.ban ? "ban" : ""}`}>
              <span className="sp">
                {x.who}
                {x.ai && (
                  <span className="aitag" title="AI 已理解這句話（LLM）">
                    ✦
                  </span>
                )}
              </span>
              <div>
                <Html html={x.html} />
                {x.ban && <div className="ban-note">建議避免說「詐騙」</div>}
                {x.did && <div className="didtag">✓ {x.did}</div>}
              </div>
              <span className="t">{hhmmss(x.t)}</span>
            </div>
          ))
        ) : (
          <p className="empty">尚無對話。開麥克風直接說，或用下方的文字輸入。</p>
        )}
        {[
          ["行員", capT, "old"],
          ["客戶", capC, "c"],
        ]
          .filter(([, t]) => t)
          .map(([who, t, cls]) => (
            <div key={who} className={`turn ${cls} partial`}>
              <span className="sp">{who}</span>
              <p className="live">{t}…</p>
              <span className="t">辨識中</span>
            </div>
          ))}
      </div>
      <MicInput
        who="行員"
        enabled={live && V.recording}
        onSay={(text) => send("say", { text })}
        hint={!live ? "客戶同意錄音後才會開始聆聽" : "錄音已暫停"}
      />
    </section>
  );
}

function FindPanel() {
  const { V, send } = useT();
  return (
    <section className="panel find">
      <h3>案件重點</h3>
      <div className={`status ${V.status[0]}`}>
        <i />
        {V.status[1]}
      </div>
      {V.declines.length > 0 && !V.case_id && V.phase === "listening" && (
        <button type="button" className="btn btn-outline" style={{ height: 34, fontSize: 13, justifySelf: "start" }} onClick={() => send("accept_case")}>
          改為開案
        </button>
      )}
      <p className="summary">{V.summary}</p>
      <dl className="facts2">
        {V.facts.map(([a, b, c], i) => (
          <Fact key={i} dt={a} dd={b} cls={c} />
        ))}
      </dl>
    </section>
  );
}
const Fact = ({ dt, dd, cls }: { dt: string; dd: ReactNode; cls?: string }) => (
  <>
    <dt>{dt}</dt>
    <dd className={cls}>{dd}</dd>
  </>
);

function CuePanel() {
  const { V } = useT();
  return (
    <section className="panel guide">
      <div className="guide-head">
        <b>AI 提示</b>
        <span className="auto">✦ 依對話自動更新</span>
      </div>
      {V.cues.length ? (
        V.cues.map((c) => (
          <div key={c.key} className={`g ${c.cls}`}>
            <span className="tag">{c.tag}</span>
            <p>{c.text}</p>
          </div>
        ))
      ) : (
        <p className="empty">出現線索時，提示會出現在這裡。</p>
      )}
    </section>
  );
}

function CasesPanel() {
  const { V, set } = useT();
  return (
    <section className="panel cases">
      <div className="guide-head">
        <b>相似案例</b>
        <span className="auto">{V.matches.length ? `${V.matches.length} 則` : ""}</span>
      </div>
      {V.matches.length ? (
        V.matches.map((c, i) => (
          <button type="button" key={c.id} className={`citem ${i === 0 ? "top" : ""}`} onClick={() => set({ modal: "case", caseId: c.id })}>
            <span className="cmeta">
              <span className="ktype">{c.type}</span>
              {c.date}
              {c.counter_intercept && <span className="cshown">行員攔阻</span>}
              {c.shown && <span className="cshown">已給客戶看</span>}
              <span className="score">
                符合 {c.hit.length}/{c.total}
              </span>
            </span>
            <b>{c.title}</b>
          </button>
        ))
      ) : (
        <p className="empty">對話中出現特徵時，相似的新聞案例會列在這裡。</p>
      )}
    </section>
  );
}
const RightCol = () => (
  <div className="col right">
    <FindPanel />
    <CasesPanel />
  </div>
);

const Waiting = ({ t }: { t: string }) => (
  <div className="waiting-line">
    <span className="dots">
      <i />
      <i />
      <i />
    </span>
    {t}
  </div>
);
function Hero({ title, body, foot, eyebrow }: { title: ReactNode; body?: ReactNode; foot?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <section className="panel donow">
      <div className="eyebrow">{eyebrow || "現在做"}</div>
      <h1>{title}</h1>
      {body}
      {foot && <div className="donow-foot">{foot}</div>}
    </section>
  );
}

function DecideOpts() {
  const { V, send } = useT();
  const o: [string, string][] = [
    ["withdraw", "撤回交易"],
    ["hold", "暫緩，回家跟家人討論"],
    ["review", "客戶仍要辦理 → 主管覆核"],
  ];
  const rec = V.decision_signal ? { withdraw: "withdraw", hold: "hold", insist: "review" }[V.decision_signal] : null;
  return (
    <div className="opts">
      {o.map(([v, t]) => (
        <button type="button" key={v} className={`opt ${v === rec ? "rec" : ""}`} onClick={() => send("decide", { decision: v })}>
          {v === rec && <small>符合客戶說法</small>}
          <b>{t}</b>
        </button>
      ))}
    </div>
  );
}

function DoNow() {
  const { V, send, set, ui } = useT();
  const tc = V.pending_tool;
  // 客戶已表態、還沒決定交易時，先處理交易；看案例、對照表這類提議往後排（撥 165、通知家人仍優先）
  const deferTool = tc && V.decision_signal && !V.decision && (tc.name === "show_customer_case" || tc.name === "show_customer_comparison");
  if (tc && !deferTool) {
    const preview = tc.name === "show_customer_case" || tc.name === "show_customer_comparison";
    return (
      <section className="panel donow ask">
        <div className="eyebrow">✦ AI 想幫你做</div>
        <h1>{tc.title}</h1>
        <p className="why">{tc.why}</p>
        <div className="donow-foot">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              preview
                ? set(tc.name === "show_customer_case" ? { modal: "case", caseId: tc.case_id ?? null } : { modal: "compare" })
                : send("approve_tool", { tool_id: tc.id })
            }
          >
            {tc.btn}
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => send("reject_tool", { tool_id: tc.id })}>
            不要
          </button>
        </div>
      </section>
    );
  }
  const i = V.instr;
  if (!i) return null;
  const goal = V.goals.find((g) => g.key === i.goal)?.label;
  const eb = (
    <>
      現在做<span className="eg">{goal}</span>
    </>
  );
  if (V.push?.state === "sent") return <Hero title="等客戶看完畫面" body={<Waiting t={`客戶正在看${V.push.label}`} />} eyebrow={eb} />;
  if (V.decision) {
    const fin = {
      withdraw: "交易已撤回",
      hold: "交易已暫緩",
      review: V.review === "done" ? (V.review_result === "hold" ? "主管已暫緩交易" : "主管同意依客戶意願辦理") : "已送主管覆核",
    }[V.decision];
    return (
      <Hero
        title={fin}
        eyebrow={eb}
        body={V.review === "pending" ? <Waiting t="等待主管回覆（主管開 /admin 覆核）" /> : null}
        foot={
          <button type="button" className="btn btn-primary" onClick={() => set({ closing: { ...V.close_draft } })}>
            前往結案 →
          </button>
        }
      />
    );
  }
  if (i.mode === "decide" || ui.showDecide) return <Hero title="依客戶的決定處理這筆交易" eyebrow={eb} body={<DecideOpts />} />;
  if (i.mode === "call")
    return (
      <Hero
        title={i.title}
        eyebrow={eb}
        body={
          <>
            <Waiting t="擴音通話中" />
            <small className="field-hint" style={{ marginTop: 10 }}>
              聽完 165 專員的說明後，記錄結果：
            </small>
            <div className="opts" style={{ marginTop: 6 }}>
              <button type="button" className="opt" onClick={() => send("call_result", { result: "fraud" })}>
                <b>165：這是常見詐騙手法</b>
              </button>
              <button type="button" className="opt" onClick={() => send("call_result", { result: "clear" })}>
                <b>165：查無相關通報</b>
              </button>
            </div>
          </>
        }
      />
    );
  return (
    <Hero
      title={i.title}
      eyebrow={eb}
      body={
        <>
          {i.done && <div className="didline">✓ 已做到：{i.done}</div>}
          {i.mode === "listen" ? <Waiting t="等待客戶回應" /> : <div className="voicehint">🎙 直接跟客戶說，AI 會從對話判斷</div>}
          {i.asks.length > 0 && (
            <div className="asknext">
              <small>可以接著問</small>
              {i.asks.map((x) => (
                <span key={x} className={x === i.suggested ? "suggested" : ""} title={x === i.suggested ? "AI 依剛剛的對話改寫" : "SOP 標準問法"}>
                  {x === i.suggested ? "✦ " : ""}「{x}」
                </span>
              ))}
            </div>
          )}
          <button type="button" className="link" style={{ marginTop: 10 }} onClick={() => set({ showDecide: true })}>
            客戶已經決定了？直接處理交易 ›
          </button>
        </>
      }
    />
  );
}

/* ================================================================ 開始服務：選客戶、輸入交易 */

const STATUS: Record<string, string> = { alert: "警示帳戶", suspicious: "疑似人頭", normal: "" };

function Intake({ onError }: { onError: (m: string) => void }) {
  const [rows, setRows] = useState<CustomerRow[]>([]);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<CustomerDetail | null>(null);
  const [type, setType] = useState<"transfer" | "withdrawal">("transfer");
  const [channel, setChannel] = useState<"counter" | "phone">("counter");
  const [amount, setAmount] = useState("800000");
  const [source, setSource] = useState<"savings" | "time_deposit">("savings");
  const [payee, setPayee] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getJSON<CustomerRow[]>("/api/customers")
      .then(setRows)
      .catch((e) => onError(`讀不到客戶資料：${e.message}`));
  }, [onError]);
  const shown = useMemo(() => rows.filter((r) => !q || r.name.includes(q) || r.id.includes(q.toUpperCase())).slice(0, 60), [rows, q]);

  const pick = async (id: string) => {
    const d = await getJSON<CustomerDetail>(`/api/customers/${id}`);
    setSel(d);
    setPayee("");
    const td = d.accounts.find((a) => a.type === "time_deposit");
    setSource(td ? "time_deposit" : "savings");
    // 預設金額：80 萬，但不超過這位客戶可用的錢（以萬元為單位）
    const avail = (d.accounts.find((a) => a.type === "savings")?.balance ?? 0) + (td?.balance ?? 0);
    setAmount(String(Math.max(10_000, Math.min(800_000, Math.floor(avail / 10_000) * 10_000))));
  };
  const fam = sel?.payees?.filter((p) => p.kind === "relative") ?? [];
  const others = sel?.payees?.filter((p) => p.kind === "counterparty") ?? [];
  const label = (p: Payee) =>
    `${p.relation ? `${p.relation}・` : ""}${p.name}　${p.account}${STATUS[p.status] ? `（${STATUS[p.status]}）` : ""}${p.times ? `・往來 ${p.times} 次` : "・首次往來"}`;
  const amt = Number(amount);
  const bal = (t: string) => sel?.accounts.find((a) => a.type === t)?.balance ?? 0;
  const available = bal("savings") + (source === "time_deposit" ? bal("time_deposit") : 0);
  const short = !!sel && amt > available;
  const ok = sel && amt > 0 && !short && (type === "withdrawal" || payee);

  const start = async () => {
    if (!sel || !ok) return;
    setBusy(true);
    try {
      await postJSON(`/api/counters/${counterCode()}/sessions`, {
        customer_id: sel.id,
        txn: { type, amount: amt, source, payee_id: type === "transfer" ? payee : null },
        channel,
      });
    } catch (e) {
      onError(`無法開始服務：${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="main center">
      <div className="idle-wrap intake">
        <section className="card">
          <h2>下一位客戶</h2>
          <p className="lead">從模擬客戶中選一位（年長的排前面）。</p>
          <input className="inp search" placeholder="搜尋姓名或編號" value={q} onChange={(e) => setQ(e.target.value)} aria-label="搜尋客戶" />
          <div className="picker" role="listbox" aria-label="客戶">
            {shown.map((r) => (
              <button
                type="button"
                role="option"
                aria-selected={sel?.id === r.id}
                key={r.id}
                className={`prow ${sel?.id === r.id ? "on" : ""}`}
                onClick={() => pick(r.id)}
              >
                <b>{r.name}</b>
                <span>{r.age} 歲</span>
                <span className="muted">{r.area}</span>
                {r.lives_alone && <span className="tagx">獨居</span>}
              </button>
            ))}
          </div>
        </section>
        <section className="card">
          {!sel ? (
            <p className="empty">先在左邊選一位客戶。</p>
          ) : (
            <>
              <h2>
                {sel.name}（{sel.age} 歲）
              </h2>
              <p className="lead">
                {sel.area}
                {sel.lives_alone ? "・獨居" : ""}
                {sel.designated ? `・指定聯絡人：${sel.designated.relation} ${sel.designated.name}` : "・未登記指定聯絡人"}
              </p>
              <div className="form">
                <div className="field">
                  <label htmlFor="tchannel">服務管道</label>
                  <select id="tchannel" className="inp" value={channel} onChange={(e) => setChannel(e.target.value as "counter" | "phone")}>
                    <option value="counter">臨櫃（客戶在櫃台）</option>
                    <option value="phone">電話（網銀交易攔下後撥電勸阻）</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="ttype">交易類型</label>
                  <select id="ttype" className="inp" value={type} onChange={(e) => setType(e.target.value as "transfer" | "withdrawal")}>
                    <option value="transfer">臨櫃匯出</option>
                    <option value="withdrawal">臨櫃提領現金</option>
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="tamount">金額</label>
                  <input id="tamount" className="inp" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))} />
                  <small className={short ? "field-err" : "field-hint"}>
                    {short ? "餘額不足・" : ""}可用 {money(available)}
                  </small>
                </div>
                <div className="field">
                  <label htmlFor="tsource">資金來源</label>
                  <select id="tsource" className="inp" value={source} onChange={(e) => setSource(e.target.value as "savings" | "time_deposit")}>
                    <option value="savings">活期存款</option>
                    {sel.accounts.some((a) => a.type === "time_deposit") && <option value="time_deposit">今日提前解約定存</option>}
                  </select>
                </div>
                {type === "transfer" && (
                  <div className="field">
                    <label htmlFor="tpayee">收款帳戶</label>
                    <select id="tpayee" className="inp" value={payee} onChange={(e) => setPayee(e.target.value)}>
                      <option value="">請選擇</option>
                      {fam.length > 0 && (
                        <optgroup label="客戶的家人">
                          {fam.map((p) => (
                            <option key={p.id} value={p.id}>
                              {label(p)}
                            </option>
                          ))}
                        </optgroup>
                      )}
                      <optgroup label="其他收款帳戶">
                        {others.map((p) => (
                          <option key={p.id} value={p.id}>
                            {label(p)}
                          </option>
                        ))}
                      </optgroup>
                    </select>
                  </div>
                )}
              </div>
              <div className="actions">
                <button type="button" className="btn btn-primary" disabled={!ok || busy} onClick={start}>
                  開始臨櫃服務
                </button>
              </div>
              <p className="muted-note">
                {channel === "phone"
                  ? "開始後，請先向客戶念錄音告知，再記錄客戶的口頭回答。同意後 AI 才會開始聆聽通話。"
                  : "開始後，客戶螢幕會先詢問是否同意錄音。同意後 AI 才會開始聆聽。"}
              </p>
            </>
          )}
        </section>
      </div>
    </main>
  );
}

/* ================================================================ 各階段 */

function Signals() {
  const { V } = useT();
  return (
    <section className="card">
      <h2>需要留意的交易訊號</h2>
      <div className="sig-list">
        {V.txn.signals.length ? (
          V.txn.signals.map((s) => (
            <div key={s.code} className="sig-row">
              <span className="dot" />
              {s.label}
            </div>
          ))
        ) : (
          <div className="sig-row">沒有特別的交易訊號</div>
        )}
      </div>
      <p className="muted-note">只是交易訊號，不代表詐騙。</p>
    </section>
  );
}

function VConsent() {
  const { V, send } = useT();
  const phone = V.channel === "phone";
  return (
    <main className="main center">
      <div className="consent-wrap">
        <section className="card">
          <div className="waiting">
            <span className="dots">
              <i />
              <i />
              <i />
            </span>
            {phone ? "請念以下告知，再記錄客戶的口頭回答" : "等待客戶在螢幕上確認"}
          </div>
          <div className="script">
            「{V.customer.name.slice(0, 1)}
            {V.customer.gender === "M" ? "先生" : "小姐"}，大額交易我們都會多確認一下。錄音只用在這次服務，是為了保護您的錢。不想錄音也沒關係，一樣可以辦。」
          </div>
          {phone && (
            <div className="actions">
              <button type="button" className="btn btn-outline" onClick={() => send("verbal_consent", { yes: false })}>
                客戶不同意
              </button>
              <button type="button" className="btn btn-primary" onClick={() => send("verbal_consent", { yes: true })}>
                客戶口頭同意錄音
              </button>
            </div>
          )}
        </section>
        <Signals />
      </div>
    </main>
  );
}

function VDeclined() {
  const { V, send, set, meta } = useT();
  return (
    <main className="main center">
      <div style={{ width: "100%", maxWidth: 820 }}>
        <section className="card">
          <h2>客戶未同意錄音</h2>
          <p className="lead">AI 不會聆聽，請依一般流程關懷與辦理。客戶改變心意時可以重新詢問。</p>
          <h5 className="h5">辦理結果</h5>
          <div className="opts">
            {["nc_done", "nc_hold", "nc_sup"].map((o) => (
              <button type="button" key={o} className="opt" onClick={() => set({ closing: { ...V.close_draft, outcome: o } })}>
                <b>{meta?.outcomes[o]}</b>
              </button>
            ))}
          </div>
          <div className="actions">
            <button type="button" className="btn btn-outline" onClick={() => send("reask_consent")}>
              重新詢問客戶
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}

function Timeline({ evts }: { evts: TellerView["events"] }) {
  return (
    <ul className="tl">
      {evts.map((e, i) => (
        <li key={i}>
          <span>{hhmmss(e.t)}</span>
          <div>
            <code>{e.type}</code>
            {e.text}
          </div>
        </li>
      ))}
    </ul>
  );
}

function VClose() {
  const { V, send, set, ui, meta } = useT();
  const f = ui.closing;
  if (!f) return null;
  const outs = V.case_id ? ["withdrew", "held", "escalated", "safe", "unresolved"] : ["nc_done", "nc_hold", "nc_sup"];
  const upd = (p: Partial<NonNullable<UI["closing"]>>) => set({ closing: { ...f, ...p } });
  return (
    <main className="main center">
      <div className="close-wrap">
        <section className="card">
          <h2>{V.case_id ? "確認結果與理由" : "結束服務（未開案）"}</h2>
          <p className="lead">會寫入稽核紀錄。不需要標記「確定詐騙」。</p>
          <div style={{ display: "grid", gap: 8 }} role="radiogroup">
            {outs.map((o) => (
              <div
                key={o}
                role="radio"
                aria-checked={f.outcome === o}
                tabIndex={0}
                className={`radio ${f.outcome === o ? "on" : ""}`}
                onClick={() => upd({ outcome: o })}
                onKeyDown={(e) => e.key === "Enter" && upd({ outcome: o })}
              >
                <i />
                <div>
                  <b>{meta?.outcomes[o]}</b>
                </div>
              </div>
            ))}
          </div>
          <h5 className="h5">{V.case_id ? "結案理由（AI 草擬，可修改）" : "理由（可修改）"}</h5>
          <textarea className="ta" aria-label="結案理由" value={f.reason} onChange={(e) => upd({ reason: e.target.value })} />
          {V.case_id && meta && (
            <>
              <h5 className="h5">後續動作（可取消）</h5>
              <div className="follow">
                {Object.entries(meta.follows).map(([k, t]) => {
                  const on = f.follows.includes(k);
                  return (
                    <div
                      key={k}
                      role="checkbox"
                      aria-checked={on}
                      tabIndex={0}
                      className={`fitem ${on ? "on" : ""}`}
                      onClick={() => upd({ follows: on ? f.follows.filter((x) => x !== k) : [...f.follows, k] })}
                      onKeyDown={(e) => e.key === "Enter" && upd({ follows: on ? f.follows.filter((x) => x !== k) : [...f.follows, k] })}
                    >
                      <span className="box">{on ? "✓" : ""}</span>
                      <div>
                        <b>{t}</b>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
          <div className="actions">
            <button type="button" className="btn btn-outline" onClick={() => set({ closing: null })}>
              返回
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={!f.reason.trim()}
              onClick={() => send("close", { outcome: f.outcome, reason: f.reason, follows: f.follows })}
            >
              {V.case_id ? "確認結案" : "確認結束"}
            </button>
          </div>
        </section>
        <section className="card">
          {V.case_id ? (
            <>
              <h2>這次對話中的特徵</h2>
              <p className="lead">服務中的提示只有一句話，依據整理在這裡。</p>
              <dl className="facts2 wide">
                {V.patterns.map((p) => (
                  <Fact key={p.code} dt={p.src} dd={p.label} />
                ))}
              </dl>
            </>
          ) : V.declines.length ? (
            <>
              <h2>不開案紀錄</h2>
              <p className="lead">行員有權不開案；AI 的提議與行員理由都會保留。</p>
              <dl className="facts2 wide">
                {V.declines.map((x, i) => (
                  <Fact key={i} dt={`第 ${i + 1} 次提議`} dd={x} />
                ))}
              </dl>
            </>
          ) : (
            <>
              <h2>{V.phase === "declined" ? "未錄音" : "未開案"}</h2>
              <p className="lead">{V.phase === "declined" ? "客戶未同意錄音，本次沒有任何 AI 分析。" : "AI 沒有提出開案。"}</p>
            </>
          )}
          <button type="button" className="link more" onClick={() => set({ drawer: true })}>
            完整時間軸（{V.events.length} 筆）›
          </button>
        </section>
      </div>
    </main>
  );
}

function VClosed({ onNext }: { onNext: () => void }) {
  const { V, set } = useT();
  const mins = Math.max(1, Math.round((V.t - V.started_at) / 60));
  return (
    <main className="main center">
      <div style={{ width: "100%", maxWidth: 860 }}>
        <section className="card">
          <div className="status ok" style={{ marginBottom: 12 }}>
            <i />
            {V.case_id ? "已結案" : "服務已結束"}
          </div>
          <h2>
            {V.case_id || "未開案"}：{V.outcome_label}
          </h2>
          <p className="lead">
            交易結果：<b>{{ posted: "已入帳", cancelled: "已撤回，款項未動", held: "暫緩，款項未動", pending: "未處理" }[V.txn_status]}</b>
            。客戶螢幕已回到待機畫面。
          </p>
          <div className="stats">
            <div className="stat">
              <b>{mins} 分</b>
              <span>服務時間</span>
            </div>
            <div className="stat">
              <b>{V.tools.filter((x) => x.auto).length}</b>
              <span>AI 自動查詢</span>
            </div>
            <div className="stat">
              <b>{V.events.length}</b>
              <span>稽核紀錄</span>
            </div>
          </div>
          <div className="script" style={{ fontSize: 14 }}>
            {V.close_reason}
          </div>
          {V.case_id && (
            <>
              <h5 className="h5">已執行的後續動作</h5>
              <ul className="donelist">
                {V.done_follows.length ? V.done_follows.map((f) => <li key={f}>✓ {f}</li>) : <li className="empty">無</li>}
              </ul>
            </>
          )}
          <div className="actions">
            <button type="button" className="btn btn-outline" onClick={() => set({ drawer: true })}>
              查看稽核紀錄
            </button>
            <button type="button" className="btn btn-primary" onClick={onNext}>
              開始下一位客戶
            </button>
          </div>
        </section>
      </div>
    </main>
  );
}

/* ================================================================ 視窗 */

function Speak() {
  const { ui, set } = useT();
  return (
    <label className="spk">
      <input type="checkbox" checked={ui.speak} onChange={() => set({ speak: !ui.speak })} /> 同時用客戶的語言唸給他聽
    </label>
  );
}

function ProposalModal() {
  const { V, send, set } = useT();
  return (
    <div className="scrim">
      <div className="modal" role="dialog" aria-modal="true">
        <h2>AI {V.proposal.n > 1 ? "再次" : ""}建議開案</h2>
        <p className="lead">AI 不會自行開案，由你決定。</p>
        <div className="sec">
          {(V.proposal.quotes ?? []).map((q, i) => (
            <div key={i} className="quote">
              「{q.text}」<span>客戶・{hhmmss(q.t)}</span>
            </div>
          ))}
        </div>
        <div className="sec">
          <div className="sigs" style={{ flexWrap: "wrap" }}>
            {V.patterns
              .filter((p) => p.src === "對話")
              .map((p) => (
                <span key={p.code} className="sig">
                  {p.label}
                </span>
              ))}
            {V.proposal.signals.map((s) => (
              <span key={s} className="sig">
                {s}
              </span>
            ))}
          </div>
        </div>
        <div className="foot">
          <button type="button" className="btn btn-outline" onClick={() => set({ modal: "decline", declineReason: null })}>
            不開案
          </button>
          <button type="button" className="btn btn-primary" onClick={() => send("accept_case")}>
            同意開案
          </button>
        </div>
      </div>
    </div>
  );
}

function Modal() {
  const { V, send, ui, set, meta } = useT();
  const close = () => set({ modal: null, speak: false });
  let h: ReactNode = null;
  if (ui.modal === "decline")
    h = (
      <>
        <h2>不開案的理由</h2>
        <div className="chipset">
          {meta?.decline_reasons.map((r) => (
            <button type="button" key={r} className={`chipbtn ${ui.declineReason === r ? "on" : ""}`} onClick={() => set({ declineReason: r })}>
              {r}
            </button>
          ))}
        </div>
        <div className="foot">
          <button type="button" className="btn btn-ghost" onClick={close}>
            返回
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={!ui.declineReason}
            onClick={() => {
              send("decline_case", { reason: ui.declineReason });
              close();
            }}
          >
            確認不開案
          </button>
        </div>
      </>
    );
  if (ui.modal === "goal") {
    const g = V.goals.find((x) => x.key === ui.goalKey);
    if (g)
      h = (
        <>
          <h2>
            {g.label}：{{ todo: "未確認", doubt: "有疑點", ok: "已確認" }[g.st]}
          </h2>
          <p className="lead">AI 依對話判斷。判斷錯了可以直接改。</p>
          <ul className="tl">
            {g.hist.length ? (
              g.hist
                .slice()
                .reverse()
                .map((x, i) => (
                  <li key={i}>
                    <span>{hhmmss(x.t)}</span>
                    <div>
                      <b className={`gs ${x.st}`}>{{ todo: "未確認", doubt: "有疑點", ok: "已確認" }[x.st]}</b>
                      {x.ev}
                      {x.by === "teller" ? "（行員）" : ""}
                    </div>
                  </li>
                ))
            ) : (
              <li className="empty">還沒有相關對話</li>
            )}
          </ul>
          <div className="foot">
            <button type="button" className="btn btn-ghost" onClick={close}>
              關閉
            </button>
            {g.st !== "doubt" && (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => {
                  send("set_goal", { goal: g.key, st: "doubt" });
                  close();
                }}
              >
                改為有疑點
              </button>
            )}
            {g.st !== "ok" && (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  send("set_goal", { goal: g.key, st: "ok" });
                  close();
                }}
              >
                改為已確認
              </button>
            )}
          </div>
        </>
      );
  }
  if (ui.modal === "case") {
    const c: Match | undefined = V.matches.find((x) => x.id === ui.caseId);
    const reading = V.push?.state === "sent";
    if (c)
      h = (
        <>
          <h2>相似案例</h2>
          <p className="lead">符合本案 {c.hit.length} 個特徵：{c.hit_labels.join("、")}</p>
          <article className="news">
            <div className="nmeta">
              <span className="ktype">{c.type}</span>
              {c.date}
            </div>
            <h4>{c.title}</h4>
            {c.body.map((x) => (
              <p key={x}>{x}</p>
            ))}
            <div className="src-note">
              {c.src ?? meta?.news_src}
              {c.url && (
                <>
                  {"・"}
                  <a href={c.url} target="_blank" rel="noreferrer">
                    原文
                  </a>
                </>
              )}
            </div>
          </article>
          <div className="foot">
            <Speak />
            <button type="button" className="btn btn-ghost" onClick={close}>
              取消
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={reading || !(V.phase === "listening" || V.phase === "sop")}
              onClick={() => {
                send("show_case", { case_id: c.id, speak: ui.speak });
                close();
              }}
            >
              {V.pending_tool?.case_id === c.id ? "核准，給客戶看" : "給客戶看"}
            </button>
          </div>
        </>
      );
  }
  if (ui.modal === "compare")
    h = (
      <>
        <h2>客戶會看到這張對照表</h2>
        <div className="cpreview">
          <span className="ck">一起比比看</span>
          <table className="cmp">
            <tbody>
              <tr>
                <th>您遇到的</th>
                <th>真正的檢察官、警察</th>
              </tr>
              {meta?.compare_rows.map(([a, b]) => (
                <tr key={a}>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="foot">
          <Speak />
          <button type="button" className="btn btn-ghost" onClick={close}>
            取消
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              if (V.pending_tool) send("approve_tool", { tool_id: V.pending_tool.id, speak: ui.speak });
              close();
            }}
          >
            核准並顯示
          </button>
        </div>
      </>
    );
  if (ui.modal === "safety")
    h = (
      <>
        <h2>客戶會看到這個畫面</h2>
        <div className="preview">
          <h4>
            真正的<em>檢察官、警察</em>，<br />
            不會要您匯款或交錢
          </h4>
          <p>也不會要您保密、不讓家人知道。不用急，我們陪您一起確認。</p>
          <ul>
            <li>① 先把電話掛掉</li>
            <li>② 打 165 問問看</li>
            <li>③ 跟家人說一聲</li>
          </ul>
          <div className="pbtn">我看完了</div>
        </div>
        <div className="foot">
          <Speak />
          <button type="button" className="btn btn-ghost" onClick={close}>
            取消
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              send("push_safety", { speak: ui.speak });
              close();
            }}
          >
            推送
          </button>
        </div>
      </>
    );
  if (ui.modal === "tools")
    h = (
      <>
        <h2>AI 查詢的資料</h2>
        <p className="lead">唯讀查詢，全部為模擬資料。</p>
        <dl className="facts2 wide">
          {V.tools
            .filter((x) => x.auto)
            .map((x) => (
              <Fact
                key={x.id}
                dt={x.name}
                dd={
                  <>
                    {x.res}
                    <small>{hhmmss(x.t)}</small>
                  </>
                }
              />
            ))}
        </dl>
        <div className="foot">
          <button type="button" className="btn btn-primary" onClick={close}>
            關閉
          </button>
        </div>
      </>
    );
  if (ui.modal === "note")
    h = (
      <>
        <h2>記錄行員觀察</h2>
        <p className="lead">現場看到、但錄音聽不到的情況。</p>
        <div className="chipset">
          {meta?.note_chips.map((n) => (
            <button
              type="button"
              key={n}
              className={`chipbtn ${V.notes.includes(n) ? "on" : ""}`}
              disabled={V.notes.includes(n)}
              onClick={() => {
                send("add_note", { text: n });
                close();
              }}
            >
              {n}
            </button>
          ))}
        </div>
        <div className="foot">
          <button type="button" className="btn btn-ghost" onClick={close}>
            關閉
          </button>
        </div>
      </>
    );
  if (ui.modal === "review")
    h = (
      <>
        <h2>請求主管覆核</h2>
        <div className="script" style={{ fontSize: 14 }}>
          {V.summary}
        </div>
        <p className="lead" style={{ margin: "10px 0 0" }}>
          主管在 /admin 會看到摘要與最近的對話。
        </p>
        <div className="foot">
          <button type="button" className="btn btn-ghost" onClick={close}>
            取消
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              send("request_review");
              close();
            }}
          >
            送出
          </button>
        </div>
      </>
    );
  if (!h) return null;
  return (
    <div className="scrim" onClick={(e) => e.target === e.currentTarget && close()}>
      <div className={`modal ${ui.modal === "case" ? "wide" : ""}`} role="dialog" aria-modal="true">
        {h}
      </div>
    </div>
  );
}

function Drawer() {
  const { V, ui, set } = useT();
  if (!ui.drawer) return null;
  return (
    <aside className="drawer">
      <header>
        <b>稽核紀錄（{V.events.length}）</b>
        <button type="button" className="btn btn-outline" onClick={() => set({ drawer: false })}>
          關閉
        </button>
      </header>
      <Timeline evts={V.events.slice().reverse()} />
    </aside>
  );
}

/* ================================================================ 入口 */

export default function TellerApp() {
  const { view, presence, connected, toasts, send, pushToast, live: captions, levels } = useCounter<TellerView>("teller");
  const mic = useMic("teller", pushToast);
  const [ui, setUI] = useState<UI>(UI0);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [next, setNext] = useState(false); // 結案後按「開始下一位」
  const set = (p: Partial<UI>) => setUI((u) => ({ ...u, ...p }));

  useEffect(() => {
    getJSON<Meta>("/api/meta")
      .then(setMeta)
      .catch(() => {});
  }, []);
  const sid = view && view.phase !== "none" ? view.session_id : null;
  useEffect(() => {
    setUI(UI0);
    setNext(false);
  }, [sid]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setUI((u) => ({ ...u, modal: null, drawer: false, menu: false }));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const V = view && view.phase !== "none" && !(view.phase === "closed" && next) ? view : null;
  if (!V)
    return (
      <>
        <Topbar V={null} presence={presence} connected={connected} />
        {connected ? <Intake onError={(m) => pushToast(m)} /> : <main className="main center"><p className="empty">連線到 api 中…</p></main>}
        <Toasts items={toasts} />
      </>
    );

  const live = V.phase === "listening" || V.phase === "sop";
  let body: ReactNode;
  if (ui.closing && V.phase !== "closed") body = <VClose />;
  else if (V.phase === "consent") body = <VConsent />;
  else if (V.phase === "declined") body = <VDeclined />;
  else if (V.phase === "listening")
    body = (
      <main className="main two">
        <TranscriptPanel />
        <RightCol />
      </main>
    );
  else if (V.phase === "sop")
    body = (
      <main className="main">
        <div className="col">
          <DoNow />
          <TranscriptPanel />
        </div>
        <CuePanel />
        <RightCol />
      </main>
    );
  else body = <VClosed onNext={() => setNext(true)} />;

  return (
    <Ctx.Provider value={{ V, send, ui, set, meta, live: captions, levels, mic }}>
      <Topbar V={V} presence={presence} connected={connected} />
      <CaseStrip />
      {body}
      {!ui.closing && V.phase === "consent" && (
        <Bottombar
          right={
            <span className="muted-note">
              {V.channel === "phone"
                ? "電話服務：客戶沒有螢幕，請口頭告知"
                : presence.customer
                  ? "客戶螢幕已顯示錄音告知"
                  : "客戶螢幕未連線：請在另一個瀏覽器開 /customer"}
            </span>
          }
        />
      )}
      {!ui.closing && V.phase === "listening" && (
        <Bottombar
          right={
            <button type="button" className="btn btn-outline" onClick={() => set({ closing: { ...V.close_draft } })}>
              不開案，完成服務
            </button>
          }
        />
      )}
      {!ui.closing && V.phase === "sop" && (
        <Bottombar
          left={
            <>
              <button type="button" className="btn btn-outline" disabled={!!V.review} onClick={() => set({ modal: "review" })}>
                請求主管覆核
              </button>
              <button type="button" className="btn btn-outline" disabled={V.push?.state === "sent"} onClick={() => set({ modal: "safety" })}>
                推送安全提醒給客戶
              </button>
            </>
          }
          right={
            <button type="button" className="btn btn-ghost" onClick={() => set({ closing: { ...V.close_draft } })}>
              直接結案
            </button>
          }
        />
      )}
      {live && V.proposal.open && !ui.modal && <ProposalModal />}
      <Modal />
      <Drawer />
      <Toasts items={toasts} />
    </Ctx.Provider>
  );
}
