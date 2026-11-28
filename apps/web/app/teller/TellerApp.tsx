"use client";

/* 饒炸165 行員工作台（由 design/teller.html v0.1.0 移植）
   狀態在 lib/teller/engine.ts；這裡只負責畫面。客戶螢幕（/customer）透過 BroadcastChannel 同步。 */

import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";
import {
  ASK,
  CASES,
  CHOICES,
  COMPARE_ROWS,
  DECLINE_REASONS,
  DID,
  FOLLOWS,
  GOALS,
  GST,
  LESSONS,
  NEWS_SRC,
  NOTE_CHIPS,
  OUTCOMES,
  PATTERNS,
  SPK,
  TOOL_NAME,
} from "@/lib/teller/data";
import {
  type ActionName,
  customerView,
  dispatch,
  has,
  hhmm,
  hhmmss,
  init,
  instr,
  type LogEvent,
  matches,
  needChoice,
  nextTurnAvailable,
  pendingTools,
  queueBlockReason,
  type State,
  stripTags,
  type Toast,
} from "@/lib/teller/engine";
import { CHANNEL, type CustomerMsg, type TellerMsg } from "@/lib/teller/sync";

type Go = (name: ActionName, v?: string) => void;
const Ctx = createContext<{ S: State; go: Go } | null>(null);
const useT = () => useContext(Ctx) as { S: State; go: Go };

/* 劇本裡的 <mark> 是固定的示範內容（非使用者輸入），直接渲染 */
const Html = ({ html, as: Tag = "span" }: { html: string; as?: "span" | "p" }) => (
  <Tag dangerouslySetInnerHTML={{ __html: html }} />
);

function Btn({ a, v, className, disabled, children, style }: {
  a: ActionName;
  v?: string;
  className?: string;
  disabled?: boolean;
  children: ReactNode;
  style?: React.CSSProperties;
}) {
  const { go } = useT();
  return (
    <button type="button" className={className} disabled={disabled} style={style} onClick={() => go(a, v)}>
      {children}
    </button>
  );
}

/* ---------------- 共用框架 ---------------- */

function Demobar() {
  const { S } = useT();
  const ok = nextTurnAvailable(S);
  const live = S.phase === "listening" || S.phase === "sop";
  return (
    <div className="demobar">
      <span className="lbl">
        DEMO 控制列<small>模擬客戶端與外部事件・正式系統中不存在</small>
      </span>
      {S.phase === "consent" && (
        <>
          <Btn a="consentYes" className="dbtn hot">模擬：客戶按「同意錄音」</Btn>
          <Btn a="consentNo" className="dbtn">模擬：客戶按「不同意」</Btn>
        </>
      )}
      {live && (
        <Btn a="next" className={`dbtn ${ok ? "hot" : ""}`} disabled={!ok}>
          ▶ 播放下一句對話 <kbd>→</kbd>
        </Btn>
      )}
      {live && !ok && !S.modal && !needChoice(S) && <span className="wait">{queueBlockReason(S)}</span>}
      {needChoice(S) && !S.modal && (
        <>
          <span className="wait">模擬客戶回應：</span>
          {Object.entries(CHOICES).map(([k, c]) => (
            <Btn key={k} a="custChoice" v={k} className="dbtn hot">{c.btn}</Btn>
          ))}
        </>
      )}
      {S.push === "sent" && <Btn a="customerRead" className="dbtn hot">模擬：客戶按「我看完了」</Btn>}
      {S.review === "pending" && <Btn a="reviewDone" className="dbtn">模擬：主管完成覆核</Btn>}
      <div className="spacer" />
      <a className="dbtn" href="/customer" target="raozha-customer" rel="noopener">
        開客戶螢幕 ↗
      </a>
      <Btn a="reset" className="dbtn">↺ 重新開始</Btn>
    </div>
  );
}

function Topbar() {
  const { S } = useT();
  let pill: ReactNode;
  if (S.phase === "idle") pill = <span className="pill off">尚未開始服務</span>;
  else if (S.phase === "consent") pill = <span className="pill wait">等待客戶同意錄音</span>;
  else if (S.phase === "declined") pill = <span className="pill off">未錄音</span>;
  else if (S.phase === "closed") pill = <span className="pill off">服務已結束</span>;
  else if (!S.recording) pill = <span className="pill paused">錄音已暫停</span>;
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
      <span className="demo-tag">DEMO・模擬資料</span>
      <div className="spacer" />
      <span className="screenchip">
        客戶螢幕：<b>{S.screen}</b>
      </span>
      {pill}
      <div className="menuwrap">
        <Btn a="menu" className="btn btn-ghost topbtn">紀錄 ▾</Btn>
        {S.menu && (
          <div className="menu">
            <Btn a="openTools">
              AI 查詢的資料<span>{S.tools.filter((x) => x.auto).length}</span>
            </Btn>
            <Btn a="openLog">
              稽核紀錄<span>{S.events.length}</span>
            </Btn>
          </div>
        )}
      </div>
      <span className="who">櫃台 03・{hhmm(S.t)}</span>
    </header>
  );
}

function CaseStrip() {
  const { S } = useT();
  const cur = S.phase === "sop" ? instr(S)[0] : null;
  const showGoals = S.caseId && S.goals && (S.phase === "sop" || S.phase === "close");
  return (
    <section className="case">
      <div className="kv">
        <span>案件</span>
        <b>{S.caseId || <span className="muted">尚未開案</span>}</b>
      </div>
      <div className="kv">
        <span>客戶</span>
        <b>林○○・78 歲</b>
      </div>
      <div className="kv amount">
        <span>臨櫃匯出</span>
        <b>NT$ 800,000</b>
      </div>
      {S.review && <span className="review-chip">主管覆核{S.review === "pending" ? "中" : "完成"}</span>}
      {showGoals && S.goals && (
        <div className="goals">
          {GOALS.map(([k, n]) => {
            const g = S.goals?.[k];
            if (!g) return null;
            return (
              <Btn key={k} a="goal" v={k} className={`gl ${g.st} ${k === cur ? "cur" : ""} ${S.newGoal.has(k) ? "new" : ""}`}>
                <span className="n">{g.st === "ok" ? "✓" : g.st === "doubt" ? "!" : ""}</span>
                {n}
                {g.reopen && <small>重新確認</small>}
              </Btn>
            );
          })}
        </div>
      )}
    </section>
  );
}

function Bottombar({ left, right }: { left?: ReactNode; right?: ReactNode }) {
  if (!left && !right) return null;
  return (
    <footer className="bottombar">
      {left}
      <div className="spacer" />
      {right}
    </footer>
  );
}

function Wave() {
  const { S } = useT();
  const on = S.recording && (S.phase === "listening" || S.phase === "sop");
  return (
    <span className={`wave ${on ? "on" : ""}`} aria-hidden="true">
      {Array.from({ length: 32 }, (_, i) => (
        <i key={i} style={{ "--d": `${((i * 37) % 100) / 100}s`, "--h": `${35 + ((i * 53) % 65)}%` } as React.CSSProperties} />
      ))}
    </span>
  );
}

function TranscriptPanel() {
  const { S } = useT();
  const ref = useRef<HTMLDivElement>(null);
  const n = S.turns.length;
  useEffect(() => {
    if (ref.current && n >= 0) ref.current.scrollTop = ref.current.scrollHeight;
  }, [n]);
  const recOn = S.phase === "listening" || S.phase === "sop";
  return (
    <section className="panel tx">
      <div className="tx-head">
        <b>逐字稿</b>
        {recOn && (
          <>
            <Wave />
            <Btn a="toggleRec" className="link">{S.recording ? "暫停" : "恢復錄音"}</Btn>
          </>
        )}
        <div className="spacer" />
        {recOn && <Btn a="note" className="link">＋記錄觀察</Btn>}
      </div>
      <div className="tx-body" ref={ref}>
        {S.turns.length ? (
          S.turns.map((x, i) => (
            <div
              key={i}
              className={`turn ${x.sp === "C" ? "c" : x.sp === "X" || x.sp === "S" ? "x" : "old"} ${x.fx === "banned" ? "ban" : ""} ${x.isNew ? "new" : ""}`}
            >
              <span className="sp">{SPK[x.sp]}</span>
              <div>
                <Html as="p" html={x.html} />
                {x.fx === "banned" && <div className="ban-note">建議避免說「詐騙」</div>}
                {x.did && <div className="didtag">✓ {DID[x.did]}</div>}
              </div>
              <span className="t">{hhmmss(x.t)}</span>
            </div>
          ))
        ) : (
          <p className="empty">尚無對話。按上方「播放下一句對話」或鍵盤 → 模擬對話。</p>
        )}
        {S.recording && (
          <div className="turn">
            <span className="sp" />
            <p className="live">聆聽中…</p>
            <span className="t" />
          </div>
        )}
      </div>
    </section>
  );
}

/* 右欄：案件重點（只放結論與關鍵事實） */
function FindPanel() {
  const { S } = useT();
  let st: [string, string];
  if (S.review === "done" && S.decision === "review") st = ["ok", "主管覆核後暫緩交易"];
  else if (has(S, "decide"))
    st = S.choice === "insist" ? ["warn", "客戶仍要匯款"] : ["ok", S.choice === "hold" ? "客戶想先回家問家人" : "客戶決定今日不匯款"];
  else if (S.caseId) st = ["warn", "疑似假冒檢警・尚未確認"];
  else if (S.modal === "proposal" && S.declines) st = ["warn", "AI 再次提議開案・等你決定"];
  else if (S.proposalDeclined) st = ["muted", has(S, "ready") ? `已記錄不開案（${S.declines} 次）` : "已記錄不開案・AI 持續聆聽"];
  else if (has(S, "authority")) st = ["warn", "AI 提議開案・等你決定"];
  else st = ["muted", "AI 聆聽中・尚無具體線索"];
  const summary = has(S, "safeacct")
    ? "客戶接到自稱地檢署檢察官的電話，被要求把錢轉到「監管帳戶」，並對家人保密。"
    : has(S, "authority")
      ? "客戶說要匯給外孫買房，但提到「檢察官說案子還在查」，不能告訴外孫。"
      : "客戶要匯 80 萬到首次往來的帳戶，資金來自今日解約的定存。";
  const facts: [string, string, string][] = [];
  if (has(S, "safeacct")) facts.push(["用途說法", "外孫買房 → 監管帳戶", "flag"]);
  if (has(S, "safeacct")) facts.push(["來電號碼", "37 筆詐騙回報・非官方", "flag"]);
  if (has(S, "urgent")) facts.push(["對方要求", "今天一定要匯・帳戶由對方指定", "flag"]);
  if (has(S, "payee1")) facts.push(["收款戶名", has(S, "reopen") ? "王○明・說法改變過" : "王○明・說是法院委託", "flag"]);
  if (has(S, "grandson")) facts.push(["外孫", "不認識王○明・沒有買房", "flag"]);
  facts.push(["收款帳戶", "開戶 21 天・7 日內 6 人匯入", "flag"]);
  facts.push(["資金來源", "今日解約定存", ""]);
  if (has(S, "call165")) facts.push(["165 專員", "說明為常見假檢警手法", "ok"]);
  for (const n of S.notes) facts.push(["行員觀察", n, ""]);
  return (
    <section className="panel find">
      <h3>案件重點</h3>
      <div className={`status ${st[0]}`}>
        <i />
        {st[1]}
      </div>
      {S.proposalDeclined && !S.caseId && (
        <Btn a="manualOpen" className="btn btn-outline" style={{ height: 34, fontSize: 13, justifySelf: "start" }}>
          改為開案
        </Btn>
      )}
      <p className="summary">{summary}</p>
      <dl className="facts2">
        {facts.map(([a, b, c], i) => (
          <FactRow key={i} dt={a} dd={b} cls={c} />
        ))}
      </dl>
    </section>
  );
}
const FactRow = ({ dt, dd, cls }: { dt: string; dd: ReactNode; cls?: string }) => (
  <>
    <dt>{dt}</dt>
    <dd className={cls}>{dd}</dd>
  </>
);

/* 中欄：AI 提示（只有標題，最新在上） */
function CuePanel() {
  const { S } = useT();
  const c: [string, string, string, string][] = [];
  if (has(S, "authority")) c.push(["care", "care", "關懷", "客戶可能正承受壓力，先別急著反駁"]);
  if (has(S, "safeacct")) c.push(["hangup", "act", "行動", "請客戶先掛掉電話，專心辦手續"]);
  if (has(S, "safeacct")) c.push(["info", "info", "資訊", "檢警不會要民眾匯款到「監管帳戶」"]);
  if (has(S, "banned")) c.push(["banned", "ban", "提醒", "避免說「詐騙」"]);
  if (has(S, "prewarned")) c.push(["prewarned", "act", "行動", "改用提問，讓客戶自己發現矛盾"]);
  return (
    <section className="panel guide">
      <div className="guide-head">
        <b>AI 提示</b>
        <span className="auto">✦ 依對話自動更新</span>
      </div>
      {c.length ? (
        c
          .reverse()
          .map(([k, cls, tag, t]) => (
            <div key={k} className={`g ${cls} ${S.newGuide.has(k) ? "new" : ""}`}>
              <span className="tag">{tag}</span>
              <p>{t}</p>
            </div>
          ))
      ) : (
        <p className="empty">出現線索時，提示會出現在這裡。</p>
      )}
    </section>
  );
}

/* 右下：相似案例清單，點開看新聞全文 */
function CasesPanel() {
  const { S } = useT();
  const m = matches(S);
  const shown = S.tools
    .filter((x) => x.name === "show_customer_case" && x.status === "ok")
    .map((x) => x.args.match(/case_id=([\w-]+)/)?.[1]);
  return (
    <section className="panel cases">
      <div className="guide-head">
        <b>相似案例</b>
        <span className="auto">{m.length ? `${m.length} 則` : ""}</span>
      </div>
      {m.length ? (
        m.map((c, i) => (
          <Btn key={c.id} a="previewCase" v={c.id} className={`citem ${i === 0 ? "top" : ""}`}>
            <span className="cmeta">
              <span className="ktype">{c.type}</span>
              {c.date}
              {shown.includes(c.id) && <span className="cshown">已給客戶看</span>}
              <span className="score">
                符合 {c.hit.length}/{c.p.length}
              </span>
            </span>
            <b>{c.title}</b>
          </Btn>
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

/* 左上：Do Now，畫面上唯一需要行員操作的地方 */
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

function DoNow() {
  const { S } = useT();
  const tc = pendingTools(S)[0];
  if (tc) {
    const [t, why, btn] = ASK[tc.name];
    return (
      <section className="panel donow ask">
        <div className="eyebrow">✦ AI 想幫你做</div>
        <h1>{t}</h1>
        <p className="why">{why}</p>
        <div className="donow-foot">
          <Btn a="approveTool" v={tc.id} className="btn btn-primary">{btn}</Btn>
          <Btn a="rejectTool" v={tc.id} className="btn btn-ghost">不要</Btn>
        </div>
      </section>
    );
  }
  const [gk, title, mode] = instr(S);
  const eb = (
    <>
      現在做<span className="eg">{GOALS.find((x) => x[0] === gk)?.[1]}</span>
    </>
  );
  const done = S.lastDid && S.didAge <= 1 ? <div className="didline">✓ 已做到：{DID[S.lastDid]}</div> : null;
  const ask =
    S.ask && mode !== "decide" ? (
      <div className="asknext">
        <small>可以接著問</small>
        {S.ask.map((x) => (
          <span key={x}>「{x}」</span>
        ))}
      </div>
    ) : null;
  if (S.push === "sent") return <Hero title="等客戶看完畫面" body={<Waiting t={`客戶正在看${S.pushItem}`} />} eyebrow={eb} />;
  if (mode !== "decide")
    return (
      <Hero
        title={title}
        eyebrow={eb}
        body={
          <>
            {done}
            {mode === "listen" ? (
              <Waiting t={S.dialed && !has(S, "call165") ? "擴音通話中" : "等待客戶回應"} />
            ) : (
              <div className="voicehint">🎙 直接跟客戶說，AI 會從對話判斷</div>
            )}
            {ask}
          </>
        }
      />
    );
  if (!S.decision) {
    const o: [string, string][] = [
      ["withdraw", "撤回交易"],
      ["hold", "暫緩，回家跟家人討論"],
      ["review", "客戶仍要匯款 → 主管覆核"],
    ];
    const rec = S.choice ? { withdraw: "withdraw", hold: "hold", insist: "review" }[S.choice] : null;
    return (
      <Hero
        title="依客戶的決定處理這筆交易"
        eyebrow={eb}
        body={
          <div className="opts">
            {o.map(([v, t]) => (
              <Btn key={v} a="decide" v={v} className={`opt ${v === rec ? "rec" : ""}`}>
                {v === rec && <small>符合客戶說法</small>}
                <b>{t}</b>
              </Btn>
            ))}
          </div>
        }
      />
    );
  }
  const fin = {
    withdraw: "交易已撤回",
    hold: "交易已暫緩",
    review: S.review === "done" ? "主管已暫緩交易，客戶同意等女兒來" : "已送主管覆核",
  }[S.decision];
  return (
    <Hero
      title={fin}
      eyebrow={eb}
      body={S.review === "pending" ? <Waiting t="等待主管回覆" /> : null}
      foot={<Btn a="toClose" className="btn btn-primary">前往結案 →</Btn>}
    />
  );
}

/* ---------------- 各階段畫面 ---------------- */

function VIdle() {
  const sig = ["首次往來收款人", "今日提前解約定存", "金額為 3 年內最高", "收款帳戶開戶 21 天，7 日內 6 人匯入"];
  return (
    <main className="main center">
      <div className="idle-wrap">
        <section className="card">
          <h2>下一位：林○○（78 歲）</h2>
          <p className="lead">交易資料已輸入。開始後，客戶螢幕會先詢問是否同意錄音。</p>
          <div className="form">
            {[
              ["交易類型", "臨櫃匯出（跨行）"],
              ["金額", "NT$ 800,000"],
              ["收款帳戶", "某銀行 ***-***-4417"],
              ["資金來源", "今日提前解約定存"],
            ].map(([l, v]) => (
              <div key={l} className="field">
                <label>{l}</label>
                <div className="inp">{v}</div>
              </div>
            ))}
          </div>
          <div className="actions">
            <Btn a="start" className="btn btn-primary">開始臨櫃服務</Btn>
          </div>
        </section>
        <section className="card">
          <h2>需要留意的交易訊號</h2>
          <div className="sig-list">
            {sig.map((s) => (
              <div key={s} className="sig-row">
                <span className="dot" />
                {s}
              </div>
            ))}
          </div>
          <p className="muted-note">只是交易訊號，不代表詐騙。客戶同意錄音後 AI 才會開始聆聽。</p>
        </section>
      </div>
    </main>
  );
}

function VConsent() {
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
            等待客戶在螢幕上確認
          </div>
          <div className="mini">
            <div className="mt">客戶螢幕</div>
            <h4>
              為了保障您的權益，
              <br />
              這次服務會錄音
            </h4>
            <p>錄音只用在這次服務。您可以不同意，不影響辦理業務。</p>
            <div className="mbtns">
              <span className="yes">同意錄音</span>
              <span className="no">不同意</span>
            </div>
          </div>
        </section>
        <section className="card">
          <h2>客戶有疑問時可以這樣說</h2>
          <div className="script">
            「林伯伯，大額匯款我們都會多確認一下。錄音只用在這次服務，是為了保護您的錢。不想錄音也沒關係，一樣可以辦。」
          </div>
        </section>
      </div>
    </main>
  );
}

function VDeclined() {
  return (
    <main className="main center">
      <div style={{ width: "100%", maxWidth: 820 }}>
        <section className="card">
          <h2>客戶未同意錄音</h2>
          <p className="lead">AI 不會聆聽，請依一般流程關懷與辦理。客戶改變心意時可以重新詢問。</p>
          <h5 className="h5">辦理結果</h5>
          <div className="opts">
            {OUTCOMES.filter((o) => o.nc).map((o) => (
              <Btn key={o.id} a="finishNoCase" v={o.id} className="opt">
                <b>{o.t}</b>
              </Btn>
            ))}
          </div>
          <div className="actions">
            <Btn a="reask" className="btn btn-outline">重新詢問客戶</Btn>
          </div>
        </section>
      </div>
    </main>
  );
}

function VListening() {
  return (
    <main className="main two">
      <TranscriptPanel />
      <RightCol />
    </main>
  );
}
function ListeningBottom() {
  const { S } = useT();
  if (!S.proposalDeclined) return null;
  const ready = has(S, "ready");
  return (
    <Bottombar
      right={
        <>
          {ready && (
            <>
              <Btn a="finishNoCase" v="nc_sup" className="btn btn-outline">轉主管處理</Btn>
              <Btn a="finishNoCase" v="nc_hold" className="btn btn-outline">暫緩交易</Btn>
            </>
          )}
          <Btn a="finishNoCase" v="nc_done" className={`btn ${ready ? "btn-primary" : "btn-outline"}`}>
            完成匯款・結束服務
          </Btn>
        </>
      }
    />
  );
}

function VSop() {
  return (
    <main className="main">
      <div className="col">
        <DoNow />
        <TranscriptPanel />
      </div>
      <CuePanel />
      <RightCol />
    </main>
  );
}

function Timeline({ evts }: { evts: LogEvent[] }) {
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
  const { S, go } = useT();
  return (
    <main className="main center">
      <div className="close-wrap">
        <section className="card">
          <h2>{S.caseId ? "確認結果與理由" : "結束服務（未開案）"}</h2>
          <p className="lead">會寫入稽核紀錄。不需要標記「確定詐騙」。</p>
          <div style={{ display: "grid", gap: 8 }}>
            {OUTCOMES.filter((o) => !o.nc === !!S.caseId).map((o) => (
              <div
                key={o.id}
                role="radio"
                aria-checked={S.outcome === o.id}
                tabIndex={0}
                className={`radio ${S.outcome === o.id ? "on" : ""}`}
                onClick={() => go("pickOutcome", o.id)}
                onKeyDown={(e) => e.key === "Enter" && go("pickOutcome", o.id)}
              >
                <i />
                <div>
                  <b>{o.t}</b>
                </div>
              </div>
            ))}
          </div>
          <h5 className="h5">{S.caseId ? "結案理由（AI 草擬，可修改）" : "理由（可修改）"}</h5>
          <textarea className="ta" aria-label="結案理由" value={S.closeReason} onChange={(e) => go("editClose", e.target.value)} />
          {S.caseId && (
            <>
              <h5 className="h5">後續動作（可取消）</h5>
              <div className="follow">
                {FOLLOWS.map((f) => (
                  <div
                    key={f.k}
                    role="checkbox"
                    aria-checked={S.follow[f.k]}
                    tabIndex={0}
                    className={`fitem ${S.follow[f.k] ? "on" : ""}`}
                    onClick={() => go("toggleFollow", f.k)}
                    onKeyDown={(e) => e.key === "Enter" && go("toggleFollow", f.k)}
                  >
                    <span className="box">{S.follow[f.k] ? "✓" : ""}</span>
                    <div>
                      <b>{f.t}</b>
                      {f.draft && (
                        <details onClick={(e) => e.stopPropagation()}>
                          <summary>查看草稿</summary>
                          <pre>{f.draft}</pre>
                        </details>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
          <div className="actions">
            <Btn a="backToSop" className="btn btn-outline">返回</Btn>
            <Btn a="confirmClose" className="btn btn-primary">{S.caseId ? "確認結案" : "確認結束"}</Btn>
          </div>
        </section>
        <section className="card">
          {S.caseId ? (
            <>
              <h2>這個案子的重點</h2>
              <p className="lead">服務中的提示只有一句話，原因整理在這裡。</p>
              <div className="edu">
                {LESSONS.map(([a, b], i) => (
                  <div key={a}>
                    <span>{i + 1}</span>
                    <b>{a}</b>
                    <p>{b}</p>
                  </div>
                ))}
              </div>
            </>
          ) : S.declines ? (
            <>
              <h2>不開案紀錄</h2>
              <p className="lead">行員有權不開案；AI 的提議與行員理由都會保留。</p>
              <dl className="facts2 wide">
                {S.declineReasons.map((x, i) => (
                  <FactRow key={i} dt={`第 ${i + 1} 次提議`} dd={x} />
                ))}
              </dl>
              <p className="muted-note" style={{ marginTop: 14 }}>
                之後若有相同收款帳戶的交易，AI 會再次提示。
              </p>
            </>
          ) : (
            <>
              <h2>未錄音</h2>
              <p className="lead">客戶未同意錄音，本次沒有任何 AI 分析。</p>
            </>
          )}
          <Btn a="drawer" className="link more">完整時間軸（{S.events.length} 筆）›</Btn>
        </section>
      </div>
    </main>
  );
}

function VClosed() {
  const { S } = useT();
  const o = OUTCOMES.find((x) => x.id === S.outcome);
  const mins = Math.round(((S.events.at(-1)?.t ?? 0) - (S.events[0]?.t ?? 0)) / 60);
  return (
    <main className="main center">
      <div style={{ width: "100%", maxWidth: 860 }}>
        <section className="card">
          <div className="status ok" style={{ marginBottom: 12 }}>
            <i />
            {S.caseId ? "已結案" : "服務已結束"}
          </div>
          <h2>
            {S.caseId || "未開案"}：{o?.t}
          </h2>
          <p className="lead">模擬案例，非真實交易攔阻。客戶螢幕已回到待機畫面。</p>
          <div className="stats">
            <div className="stat">
              <b>{mins} 分</b>
              <span>服務時間</span>
            </div>
            <div className="stat">
              <b>{S.tools.filter((x) => x.auto).length}</b>
              <span>AI 自動查詢</span>
            </div>
            <div className="stat">
              <b>{S.events.length}</b>
              <span>稽核紀錄</span>
            </div>
          </div>
          <div className="script" style={{ fontSize: 14 }}>
            {S.closeReason}
          </div>
          {S.caseId && (
            <>
              <h5 className="h5">已執行的後續動作</h5>
              <ul className="donelist">
                {S.doneFollows.length ? S.doneFollows.map((f) => <li key={f.k}>✓ {f.t}</li>) : <li className="empty">無</li>}
              </ul>
            </>
          )}
          <div className="actions">
            <Btn a="drawer" className="btn btn-outline">查看稽核紀錄</Btn>
            <Btn a="reset" className="btn btn-primary">開始下一位客戶</Btn>
          </div>
        </section>
      </div>
    </main>
  );
}

/* ---------------- 視窗與抽屜 ---------------- */

function Speak() {
  const { S, go } = useT();
  return (
    <label className="spk">
      <input type="checkbox" checked={S.speak} onChange={() => go("toggleSpeak")} /> 同時用台語唸給客戶聽
    </label>
  );
}

function Modal() {
  const { S } = useT();
  if (!S.modal) return null;
  let h: ReactNode = null;
  if (S.modal === "proposal") {
    const q = S.turns.filter((x) => x.fx === "authority" || x.fx === "urgent");
    h = (
      <>
        <h2>AI {S.declines ? "再次" : ""}建議開案：疑似假冒檢警</h2>
        <p className="lead">AI 不會自行開案，由你決定。</p>
        <div className="sec">
          {q.map((x, i) => (
            <div key={i} className="quote">
              「{stripTags(x.html)}」<span>客戶・{hhmmss(x.t)}</span>
            </div>
          ))}
        </div>
        <div className="sec">
          <div className="sigs" style={{ flexWrap: "wrap" }}>
            <span className="sig">首次往來收款人</span>
            <span className="sig">今日解約定存</span>
            <span className="sig">收款帳戶 7 日內 6 人匯入</span>
          </div>
        </div>
        <div className="foot">
          <Btn a="declineCase" className="btn btn-outline">不開案</Btn>
          <Btn a="acceptCase" className="btn btn-primary">同意開案</Btn>
        </div>
      </>
    );
  }
  if (S.modal === "decline")
    h = (
      <>
        <h2>不開案的理由</h2>
        <div className="chipset">
          {DECLINE_REASONS.map((r) => (
            <Btn key={r} a="pickDecline" v={r} className={`chipbtn ${S.declineReason === r ? "on" : ""}`}>
              {r}
            </Btn>
          ))}
        </div>
        <div className="foot">
          <Btn a="backToProposal" className="btn btn-ghost">返回</Btn>
          <Btn a="confirmDecline" className="btn btn-primary" disabled={!S.declineReason}>確認不開案</Btn>
        </div>
      </>
    );
  if (S.modal === "push")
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
          <Btn a="closeModal" className="btn btn-ghost">取消</Btn>
          <Btn a="confirmPush" className="btn btn-primary">推送</Btn>
        </div>
      </>
    );
  if (S.modal === "goal" && S.goalKey && S.goals) {
    const n = GOALS.find((x) => x[0] === S.goalKey)?.[1];
    const g = S.goals[S.goalKey];
    h = (
      <>
        <h2>
          {n}：{GST[g.st]}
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
                    <b className={`gs ${x.st}`}>{GST[x.st]}</b>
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
          <Btn a="closeModal" className="btn btn-ghost">關閉</Btn>
          {g.st !== "doubt" && <Btn a="goalSet" v="doubt" className="btn btn-outline">改為有疑點</Btn>}
          {g.st !== "ok" && <Btn a="goalSet" v="ok" className="btn btn-primary">改為已確認</Btn>}
        </div>
      </>
    );
  }
  if (S.modal === "case") {
    const c = CASES.find((x) => x.id === S.pushCase);
    const tc = pendingTools(S).find((x) => x.name === "show_customer_case");
    const hit = matches(S).find((x) => x.id === c?.id)?.hit ?? [];
    if (c)
      h = (
        <>
          <h2>相似案例</h2>
          <p className="lead">{hit.length ? `符合本案 ${hit.length} 個特徵：${hit.map((x) => PATTERNS[x].t).join("、")}` : ""}</p>
          <article className="news">
            <div className="nmeta">
              <span className="ktype">{c.type}</span>
              {c.date}
            </div>
            <h4>{c.title}</h4>
            {c.body.map((x) => (
              <p key={x}>{x}</p>
            ))}
            <div className="src-note">{NEWS_SRC}</div>
          </article>
          <div className="foot">
            <Speak />
            <Btn a="closeModal" className="btn btn-ghost">取消</Btn>
            <Btn a="confirmCase" className="btn btn-primary">{tc && tc.caseId === c.id ? "核准，給客戶看" : "給客戶看"}</Btn>
          </div>
        </>
      );
  }
  if (S.modal === "compare")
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
              {COMPARE_ROWS.map(([a, b]) => (
                <tr key={a}>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="tip">不確定的話，可以打 165 問問看。</div>
        </div>
        <div className="foot">
          <Speak />
          <Btn a="closeModal" className="btn btn-ghost">取消</Btn>
          <Btn a="confirmCompare" className="btn btn-primary">核准並顯示</Btn>
        </div>
      </>
    );
  if (S.modal === "tools")
    h = (
      <>
        <h2>AI 查詢的資料</h2>
        <p className="lead">唯讀查詢，全部為模擬資料。</p>
        <dl className="facts2 wide">
          {S.tools
            .filter((x) => x.auto)
            .map((x) => (
              <FactRow
                key={x.id}
                dt={TOOL_NAME[x.name] || x.name}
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
          <Btn a="closeModal" className="btn btn-primary">關閉</Btn>
        </div>
      </>
    );
  if (S.modal === "note")
    h = (
      <>
        <h2>記錄行員觀察</h2>
        <p className="lead">現場看到、但錄音聽不到的情況。</p>
        <div className="chipset">
          {NOTE_CHIPS.map((n) => (
            <Btn key={n} a="addNote" v={n} className={`chipbtn ${S.notes.includes(n) ? "on" : ""}`}>
              {n}
            </Btn>
          ))}
        </div>
        <div className="foot">
          <Btn a="closeModal" className="btn btn-ghost">關閉</Btn>
        </div>
      </>
    );
  if (S.modal === "review")
    h = (
      <>
        <h2>請求主管覆核</h2>
        <div className="script" style={{ fontSize: 14 }}>
          疑似假冒檢警：客戶被要求把錢轉到「監管帳戶」並對家人保密，用途說法前後不一致。來電號碼有 37 筆詐騙回報；收款帳戶開戶 21 天、7 日內 6 人匯入。
        </div>
        <p className="lead" style={{ margin: "10px 0 0" }}>
          摘要由 AI 整理，主管也會看到完整對話。
        </p>
        <div className="foot">
          <Btn a="closeModal" className="btn btn-ghost">取消</Btn>
          <Btn a="sendReview" className="btn btn-primary">送出</Btn>
        </div>
      </>
    );
  return (
    <div className="scrim">
      <div className={`modal ${S.modal === "case" ? "wide" : ""}`} role="dialog" aria-modal="true">
        {h}
      </div>
    </div>
  );
}

function Drawer() {
  const { S } = useT();
  if (!S.drawer) return null;
  return (
    <aside className="drawer">
      <header>
        <b>稽核紀錄（{S.events.length}）</b>
        <Btn a="drawer" className="btn btn-outline">關閉</Btn>
      </header>
      {S.events.length ? (
        <Timeline evts={S.events.slice().reverse()} />
      ) : (
        <p className="empty" style={{ padding: 22 }}>
          尚無紀錄
        </p>
      )}
    </aside>
  );
}

function Toasts({ items }: { items: Toast[] }) {
  return (
    <div className="toasts">
      {items.map((t) => (
        <div key={t.id} className="toast">
          {t.msg}
          {t.code && <code>{t.code}</code>}
        </div>
      ))}
    </div>
  );
}

/* ---------------- 入口 ---------------- */

export default function TellerApp() {
  const [S, setS] = useState<State>(init);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const chan = useRef<BroadcastChannel | null>(null);

  const latest = useRef(S);
  latest.current = S;
  const go = useCallback<Go>((name, v) => setS((prev) => dispatch(prev, name, v)), []);

  /* toast：新的加進來，2.6 秒後消失 */
  useEffect(() => {
    if (!S.toasts.length) return;
    const add = S.toasts;
    setToasts((t) => [...t, ...add]);
    const timer = setTimeout(() => setToasts((t) => t.filter((x) => !add.some((a) => a.id === x.id))), 2600);
    return () => clearTimeout(timer);
  }, [S.toasts]);

  /* 客戶螢幕同步 */
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const c = new BroadcastChannel(CHANNEL);
    chan.current = c;
    c.onmessage = (e: MessageEvent<CustomerMsg>) => {
      const m = e.data;
      if (m.type === "action") go(m.name);
      if (m.type === "hello") c.postMessage({ type: "view", view: customerView(latest.current) } satisfies TellerMsg);
    };
    return () => c.close();
  }, [go]);
  useEffect(() => {
    chan.current?.postMessage({ type: "view", view: customerView(S) } satisfies TellerMsg);
  });

  /* 鍵盤：→ 或 n 播下一句；Esc 關閉視窗 */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).matches("textarea, input")) return;
      if (e.key === "ArrowRight" || e.key === "n") {
        e.preventDefault();
        go("next");
      }
      if (e.key === "Escape") go("escape");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  /* 點選單外面就關掉選單 */
  useEffect(() => {
    if (!S.menu) return;
    const onClick = (e: MouseEvent) => {
      if (!(e.target as HTMLElement).closest(".menuwrap")) go("closeMenu");
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, [S.menu, go]);

  const view = {
    idle: <VIdle />,
    consent: <VConsent />,
    declined: <VDeclined />,
    listening: <VListening />,
    sop: <VSop />,
    close: <VClose />,
    closed: <VClosed />,
  }[S.phase];
  const showCase = S.phase !== "idle";

  return (
    <Ctx.Provider value={{ S, go }}>
      <Demobar />
      <Topbar />
      {showCase && <CaseStrip />}
      {view}
      {S.phase === "consent" && <Bottombar left={<Btn a="reset" className="btn btn-outline">取消服務</Btn>} />}
      {S.phase === "listening" && <ListeningBottom />}
      {S.phase === "sop" && (
        <Bottombar left={<Btn a="review" className="btn btn-outline" disabled={!!S.review}>請求主管覆核</Btn>} />
      )}
      <Modal />
      <Drawer />
      <Toasts items={toasts} />
    </Ctx.Provider>
  );
}
