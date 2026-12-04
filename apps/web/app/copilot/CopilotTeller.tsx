"use client";

/* 雷神副駕（Thor Copilot）行員端：版面與樣式照組員 Annie 的介面原型（2026-12-03），
   資料與指令全部走我們的 api（teller_view＋WebSocket 指令），所以語音辨識（含台語）、SOP 引擎、
   跨裝置同步、錄音與事件記錄都是真的。原本的 /teller 不受影響。 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  counterCode,
  getJSON,
  money,
  postJSON,
  useCounter,
  useCounterCode,
} from "@/lib/api";
import { DEMO, DemoBar } from "@/lib/demo";
import { useMic } from "@/lib/mic";
import type {
  CustomerDetail,
  CustomerRow,
  CustomerView,
  TellerView,
  Turn,
} from "@/lib/types";

type Send = (cmd: string, args?: Record<string, unknown>) => void;

const WHO: Record<Turn["sp"], string> = {
  T: "行員",
  C: "客戶",
  S: "系統",
  X: "165 專員",
};
const CUE_ICON: Record<string, string> = {
  care: "👤",
  info: "✅",
  act: "✅",
  ban: "🚫",
};

export default function CopilotTeller() {
  const code = useCounterCode();
  const { view, send, toasts, pushToast, levels, live } =
    useCounter<TellerView>("teller");
  const cust = useCounter<CustomerView>("customer"); // 只用來送「客戶說的話」（手動補記）
  const mic = useMic("teller", pushToast);
  const [tab, setTab] = useState<"desk" | "intel">("desk");
  const [next, setNext] = useState(false); // 結案後按「下一位客戶」
  const sid = view?.session_id;
  useEffect(() => setNext(false), [sid]);

  const V = view;
  let body: React.ReactNode;
  if (tab === "intel") body = <Intel V={V} />;
  else if (!V || V.phase === "none" || (V.phase === "closed" && next))
    body = <Start onError={pushToast} />;
  else if (V.phase === "consent") body = <Consent />;
  else if (V.phase === "declined") body = <Declined send={send} />;
  else
    body = (
      <Service
        V={V}
        send={send}
        sayAsCustomer={(t) => cust.send("say", { text: t })}
        mic={mic}
        level={Math.max(mic.level, levels.customer ?? 0, levels.teller ?? 0)}
        partial={live.customer || live.teller || ""}
        onNext={() => setNext(true)}
      />
    );

  return (
    <div className="thorapp">
      <header>
        <div className="brand">
          雷神副駕<span>Thor Copilot</span>
        </div>
        <nav>
          {(
            [
              ["desk", "櫃台"],
              ["intel", "手法情報"],
            ] as const
          ).map(([k, t]) => (
            <button
              key={k}
              type="button"
              className={tab === k ? "on" : ""}
              onClick={() => setTab(k)}
            >
              {t}
            </button>
          ))}
        </nav>
        <div className="r">分行櫃台 {code}</div>
      </header>
      <main>
        {toasts.slice(-2).map((t) => (
          <div key={t.id} className="toast" role="status">
            {t.msg}
          </div>
        ))}
        {body}
      </main>
      <footer>展示用模擬資料・雷神訊號為模擬，尚未串接華南銀行系統</footer>
      {DEMO && <DemoBar who="teller" />}
    </div>
  );
}

/* ---------------------------------------------------------------- 開場：選客戶、開始關懷 */

function Start({ onError }: { onError: (m: string) => void }) {
  const [rows, setRows] = useState<CustomerRow[]>([]);
  const [sel, setSel] = useState<CustomerDetail | null>(null);
  const [type, setType] = useState<"withdrawal" | "transfer">("withdrawal");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getJSON<CustomerRow[]>("/api/customers")
      .then((r) => setRows(r.filter((x) => x.age >= 65)))
      .catch((e) => onError(`讀不到客戶資料：${e.message}`));
  }, [onError]);
  const pick = useCallback(
    async (id: string) =>
      setSel(await getJSON<CustomerDetail>(`/api/customers/${id}`)),
    [],
  );
  useEffect(() => {
    const first = rows.find((r) => r.has_time_deposit) ?? rows[0];
    if (first && !sel) pick(first.id);
  }, [rows, sel, pick]);

  const bal = (t: string) =>
    sel?.accounts.find((a) => a.type === t)?.balance ?? 0;
  const td = bal("time_deposit") > 0;
  const avail = bal("savings") + bal("time_deposit");
  const amount = Math.max(
    10_000,
    Math.min(480_000, Math.floor(avail / 10_000) * 10_000),
  );
  const mule =
    sel?.payees?.find((p) => p.status === "alert") ??
    sel?.payees?.find((p) => p.kind === "counterparty");

  const start = async () => {
    if (!sel) return;
    setBusy(true);
    try {
      await postJSON(`/api/counters/${counterCode()}/sessions`, {
        customer_id: sel.id,
        txn: {
          type,
          amount,
          source: td ? "time_deposit" : "savings",
          payee_id: type === "transfer" ? mule?.id : null,
        },
        channel: "counter",
      });
    } catch (e) {
      onError(`無法開始服務：${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card hero">
      <span className="bolt">⚡ 雷神：待關懷</span>
      <h1>
        {sel
          ? `${sel.name}・${type === "withdrawal" ? "臨櫃提領現金" : "臨櫃轉帳"} ${money(amount)}`
          : "讀取客戶中…"}
      </h1>
      {sel && (
        <div className="facts">
          <div className="fact">
            <b>{sel.age} 歲</b>
            {sel.lives_alone ? "獨居長輩" : "長輩客戶"}
          </div>
          <div className="fact">
            <b>{td ? "定存" : "活存"}</b>
            {td ? "今天要解約定存" : "從活存支付"}
          </div>
          <div className="fact">
            <b>{sel.designated ? sel.designated.relation : "未登記"}</b>
            銀行登記的家人
          </div>
        </div>
      )}
      <div
        className="row"
        style={{ justifyContent: "center", marginBottom: 18 }}
      >
        <select
          aria-label="客戶"
          value={sel?.id ?? ""}
          onChange={(e) => pick(e.target.value)}
          style={{
            padding: "8px 12px",
            borderRadius: 12,
            border: "1px solid var(--line)",
          }}
        >
          {rows.slice(0, 80).map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}（{r.age} 歲）
            </option>
          ))}
        </select>
        <select
          aria-label="交易"
          value={type}
          onChange={(e) => setType(e.target.value as "withdrawal" | "transfer")}
          style={{
            padding: "8px 12px",
            borderRadius: 12,
            border: "1px solid var(--line)",
          }}
        >
          <option value="withdrawal">臨櫃提領現金</option>
          <option value="transfer">臨櫃轉帳</option>
        </select>
      </div>
      <button
        type="button"
        className="pri"
        onClick={start}
        disabled={!sel || busy}
        style={{ fontSize: 17, padding: "13px 40px" }}
      >
        開始關懷
      </button>
    </div>
  );
}

function Consent() {
  return (
    <div className="card hero">
      <span className="chip amber">等待客戶回覆</span>
      <h1>客戶正在確認是否同意錄音</h1>
      <p className="muted">可以這樣說：「不想錄音也沒關係，一樣可以辦。」</p>
    </div>
  );
}

function Declined({ send }: { send: Send }) {
  return (
    <div className="card hero">
      <span className="chip amber">客戶未同意錄音</span>
      <h1>不錄音，一樣可以辦</h1>
      <p className="muted">需要的話，可以再問一次客戶。</p>
      <button
        type="button"
        style={{ marginTop: 16 }}
        onClick={() => send("reask_consent")}
      >
        再問一次
      </button>
    </div>
  );
}

/* ---------------------------------------------------------------- 服務中 */

function Service({
  V,
  send,
  sayAsCustomer,
  mic,
  level,
  partial,
  onNext,
}: {
  V: TellerView;
  send: Send;
  sayAsCustomer: (t: string) => void;
  mic: ReturnType<typeof useMic>;
  level: number;
  partial: string;
  onNext: () => void;
}) {
  const [pass, setPass] = useState(false); // 「查證無虞」：還沒結案前的本機狀態
  const done = !!V.decision || pass || V.phase === "closed";
  return (
    <>
      <CaseBar V={V} />
      <div className="grid">
        <div className="col">
          {done ? (
            <Outcome
              V={V}
              send={send}
              pass={pass}
              onBack={() => setPass(false)}
              onNext={onNext}
            />
          ) : (
            <NowCard V={V} send={send} />
          )}
          <Talk
            V={V}
            send={send}
            sayAsCustomer={sayAsCustomer}
            mic={mic}
            level={level}
            partial={partial}
            done={done}
          />
        </div>
        <div className="col">
          <Progress V={V} pass={pass} />
          <MatchCard V={V} send={send} done={done} />
          {!done && <SimilarCard V={V} />}
          {done ? <Feedback V={V} /> : <Habit V={V} />}
        </div>
      </div>
      {!done && <Dock V={V} send={send} onPass={() => setPass(true)} />}
    </>
  );
}

const txLabel = (V: TellerView) =>
  V.txn.type === "withdrawal"
    ? "臨櫃提領現金"
    : `臨櫃轉帳${V.txn.payee ? `給 ${V.txn.payee.name}` : ""}`;

function CaseBar({ V }: { V: TellerView }) {
  const sig = V.txn.signals;
  return (
    <div className="card case">
      <div>
        <div className="name">
          {V.customer.name}　<span className="muted">{V.customer.age} 歲</span>
        </div>
        <div className="muted">{txLabel(V)}</div>
      </div>
      <div className="amt">{money(V.txn.amount)}</div>
      <div className="thor">
        <span className="bolt">
          ⚡ 雷神：{sig.length >= 2 ? "高風險" : sig.length ? "留意" : "一般"}
        </span>
        {sig.slice(0, 4).map((s) => (
          <span key={s.code} className="chip red">
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}

const wavering = (V: TellerView) =>
  V.decision_signal === "withdraw" || V.decision_signal === "hold";

function NowCard({ V, send }: { V: TellerView; send: Send }) {
  const [k, setK] = useState(0);
  const i = V.instr;
  const asks = useMemo(() => {
    const a = [...(i?.suggested ? [i.suggested] : []), ...(i?.asks ?? [])];
    return a.filter((x, n) => a.indexOf(x) === n);
  }, [i]);
  useEffect(() => setK(0), [i?.goal]);
  const w = wavering(V);
  const verb = V.txn.type === "withdrawal" ? "領" : "轉";
  const q = w
    ? `謝謝您願意多確認。這筆錢今天要不要先不${verb}？`
    : asks[k % Math.max(1, asks.length)] ||
      i?.title ||
      "請問這筆錢要做什麼用的呢？";
  const hints = w
    ? ["💚 客戶開始動搖", "✅ 肯定他願意確認", "🚫 不追問對錯"]
    : [
        ...(i?.note ? [`👤 ${i.note}`] : []),
        ...V.cues
          .slice(0, 3)
          .map(
            (c) => `${CUE_ICON[c.cls] ?? "✅"} ${c.text.replace(/。$/, "")}`,
          ),
      ].slice(0, 3);
  const stepTitle = i?.mode === "step" && !w ? i.title : null;
  return (
    <div className={`card now ${w ? "ok" : ""}`}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span className="k">
          {stepTitle ? "現在可以這樣做" : "現在可以這樣說"}
        </span>
        {!w && asks.length > 1 && (
          <button
            type="button"
            className="link"
            onClick={() => setK((x) => x + 1)}
          >
            換一句
          </button>
        )}
      </div>
      <div className="q">「{stepTitle ?? q}」</div>
      <div className="row">
        {hints.length ? (
          hints.map((h) => (
            <span key={h} className="hint">
              {h}
            </span>
          ))
        ) : (
          <span className="muted">聽客戶怎麼說</span>
        )}
        {i?.mode === "do" && i.slot && (
          <button
            type="button"
            className="link"
            onClick={() => send("slot", { slot: i.slot, st: "skip" })}
          >
            這項不適用
          </button>
        )}
      </div>
    </div>
  );
}

function Wave({ level, on }: { level: number; on: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const lv = useRef(0);
  lv.current = level;
  useEffect(() => {
    let raf = 0;
    const draw = (now: number) => {
      const c = ref.current;
      if (c) {
        const w = c.clientWidth,
          h = c.clientHeight,
          r = devicePixelRatio || 1;
        if (c.width !== w * r) {
          c.width = w * r;
          c.height = h * r;
        }
        const g = c.getContext("2d");
        if (g) {
          g.setTransform(r, 0, 0, r, 0, 0);
          g.clearRect(0, 0, w, h);
          const n = Math.floor(w / 7);
          const loud = Math.min(1, lv.current * 2.5);
          for (let j = 0; j < n; j++) {
            const base =
              Math.abs(
                Math.sin(now / 170 + j * 0.55) * Math.sin(now / 410 + j * 0.21),
              ) *
              (0.35 + 0.65 * Math.sin((Math.PI * j) / n));
            const v = on ? base * (0.28 + 0.72 * loud) : 0;
            const bh = Math.max(3, v * h);
            g.fillStyle = !on ? "#cfd4de" : loud > 0.08 ? "#5b4bd6" : "#b4abf0";
            g.beginPath();
            if (g.roundRect) g.roundRect(j * 7, (h - bh) / 2, 4, bh, 2);
            else g.rect(j * 7, (h - bh) / 2, 4, bh);
            g.fill();
          }
        }
      }
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [on]);
  return <canvas ref={ref} />;
}

function Talk({
  V,
  send,
  sayAsCustomer,
  mic,
  level,
  partial,
  done,
}: {
  V: TellerView;
  send: Send;
  sayAsCustomer: (t: string) => void;
  mic: ReturnType<typeof useMic>;
  level: number;
  partial: string;
  done: boolean;
}) {
  const [draft, setDraft] = useState("");
  const [who, setWho] = useState<"C" | "T">("C");
  const log = useRef<HTMLDivElement>(null);
  const seen = useRef(0);
  const n = V.turns.length;
  const fresh = n > seen.current;
  useEffect(() => {
    seen.current = n;
    if (log.current) log.current.scrollTop = 1e6;
  }, [n]);
  const rec = V.recording && V.phase !== "closed";
  const on = mic.state === "on";
  const submit = () => {
    const t = draft.trim();
    if (!t) return;
    if (who === "C") sayAsCustomer(t);
    else send("say", { text: t });
    setDraft("");
  };
  return (
    <div className="card">
      <div className="live">
        <span className={`state ${rec ? "on" : ""}`}>
          <i />
          {rec ? (on ? "聆聽中" : "錄音中") : "未錄音"}
        </span>
        <Wave level={level} on={rec && !done} />
        {rec && !done && (
          <button
            type="button"
            className={on ? "pri" : ""}
            onClick={on ? mic.stop : mic.start}
          >
            {on ? "停止收音" : mic.state === "starting" ? "連線中…" : "🎙 收音"}
          </button>
        )}
      </div>
      <div className="log" ref={log}>
        {V.turns.length ? (
          V.turns.map((t, j) => (
            <div
              key={t.id}
              className={`ln ${t.sp === "T" ? "me" : ""} ${fresh && j === n - 1 ? "new" : ""}`}
            >
              <div className="bub">
                <b>{WHO[t.sp]}</b>
                <span dangerouslySetInnerHTML={{ __html: t.html }} />
                {t.sp === "C" && t.html.includes('class="good"') && (
                  <>
                    {" "}
                    <span className="chip ok">開始動搖</span>
                  </>
                )}
              </div>
            </div>
          ))
        ) : (
          <p className="muted" style={{ textAlign: "center", marginTop: 50 }}>
            對話會即時出現在這裡
            <br />
            <mark>黃色</mark> 要留意　<mark className="turn">綠色</mark>{" "}
            客戶動搖
          </p>
        )}
      </div>
      <Pipeline V={V} />
      <div className="muted">{partial}</div>
      {!done && (
        <div className="row" style={{ marginTop: 6, flexWrap: "nowrap" }}>
          <button
            type="button"
            className="link"
            onClick={() => setWho((x) => (x === "C" ? "T" : "C"))}
            title="切換是誰說的"
          >
            {who === "C" ? "客戶說" : "行員說"}
          </button>
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) submit();
            }}
            placeholder={
              rec
                ? "手動補記，按 Enter"
                : "客戶未同意錄音，請在此記錄客戶說法，按 Enter"
            }
          />
        </div>
      )}
    </div>
  );
}

function Progress({ V, pass }: { V: TellerView; pass: boolean }) {
  const purpose = V.slots.some((s) => s.id === "purpose" && s.st === "known");
  const broke = V.doubts.length > 0;
  const waved = wavering(V) || V.decision === "withdraw";
  const done = !!V.decision || pass || V.txn_status !== "pending";
  const end =
    pass || V.txn_status === "posted"
      ? "查證辦理"
      : V.decision === "review"
        ? "主管覆核"
        : "停止付款";
  const steps: [string, boolean, boolean][] = [
    ["說明用途", purpose, false],
    ["出現破綻", broke, false],
    ["開始動搖", waved, true],
    [end, done, V.decision !== "review"],
  ];
  const conv = V.patterns.filter(
    (p) => p.src === "對話" || p.src === "行員觀察",
  ).length;
  const txn = V.txn.signals.length;
  return (
    <div className="card">
      <b>對話進展</b>
      <div className="steps">
        {steps.map(([t, on, good]) => (
          <div
            key={t}
            className={`step ${on ? "on" : ""} ${good ? "good" : ""}`}
          >
            <i>{on ? "✓" : ""}</i>
            {t}
          </div>
        ))}
      </div>
      <div className="meter">
        <span>⚡ 交易</span>
        <div className="bar">
          <i style={{ width: `${Math.min(100, txn * 30)}%` }} />
        </div>
        <span>{txn >= 2 ? "高" : txn ? "留意" : "—"}</span>
      </div>
      <div className="meter">
        <span>💬 對話</span>
        <div className="bar">
          <i style={{ width: `${Math.min(100, conv * 25)}%` }} />
        </div>
        <span>{conv >= 2 ? "高" : conv ? "留意" : "—"}</span>
      </div>
    </div>
  );
}

const OUTCOME_LABEL: Record<string, string> = {
  withdraw: "最後撤回交易",
  hold: "最後暫緩交易",
  insist: "最後照常辦理",
};

/** 對話 RAG：客戶剛說的話，在過去的示範對話裡最像哪一刻、那時行員接著怎麼問。 */
function SimilarCard({ V }: { V: TellerView }) {
  const hits = V.similar_turns ?? [];
  if (!hits.length) return null;
  return (
    <div className="card">
      <b>類似對話</b>
      <p className="muted" style={{ margin: "2px 0 8px" }}>
        依客戶剛說的話，從示範對話庫找到最像的時刻（模擬對話，僅供參考）
      </p>
      {hits.map((h) => (
        <div
          key={h.id}
          style={{ borderTop: "1px solid #e5e7eb", padding: "8px 0" }}
        >
          <div className="row" style={{ gap: 6, alignItems: "center" }}>
            <span className={`chip${h.group === "正常" ? "" : " amber"}`}>
              {h.group === "正常" ? "正常交易" : h.group}
            </span>
            <span className="muted" style={{ fontSize: 13 }}>
              {OUTCOME_LABEL[h.outcome] ?? ""}
              {h.cos != null ? `・相似度 ${Math.round(h.cos * 100)}%` : ""}
            </span>
          </div>
          <p style={{ margin: "6px 0 2px" }}>客戶：「{h.customer}」</p>
          {h.next_q && (
            <p style={{ margin: 0 }}>
              <b>行員接著問：</b>「{h.next_q}」
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

/* Annie 介面的「分析流程」：每一格都是這一句實際的結果（不是示意動畫） */
const strip = (h: string) =>
  h
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">");

function lastCustomer(V: TellerView) {
  return [...V.turns].reverse().find((t) => t.sp === "C");
}

/** 最新一句客戶的話讓第一名案例多比中了特徵 */
function justHit(V: TellerView) {
  const last = lastCustomer(V);
  return (
    !!last &&
    !!V.matches[0] &&
    V.patterns.length > 0 &&
    /class="risk/.test(last.html)
  );
}

function Pipeline({ V }: { V: TellerView }) {
  const last = lastCustomer(V);
  const [t0, setT0] = useState(0);
  useEffect(() => setT0(performance.now()), [last?.id, last?.html]);
  if (!last) return null;
  const words = [
    ...last.html.matchAll(/<mark class="risk[^"]*"[^>]*>(.*?)<\/mark>/g),
  ].map((m) => strip(m[1]));
  const top = V.matches[0];
  const steps: [string, string, boolean][] = [
    [
      "① 語音辨識",
      last.source === "mic"
        ? "語音轉文字"
        : last.source === "phone"
          ? "電話語音轉文字"
          : "手動補記",
      false,
    ],
    ["② 擷取關鍵詞", [...new Set(words)].join("、") || "—", words.length > 0],
    [
      "③ 比對案例庫",
      top
        ? `命中：${top.type}`
        : V.doubts.length
          ? "部分相符，續聽"
          : "尚無相符",
      !!top,
    ],
    [
      "④ 下一句",
      last.html.includes('class="good"')
        ? "改為肯定客戶"
        : V.instr?.suggested
          ? "AI 已改寫"
          : "建議已更新",
      false,
    ],
  ];
  const run = t0 > 0 && performance.now() - t0 < 2500;
  return (
    <div className={`aiflow ${run ? "run" : ""}`}>
      {steps.map(([k, v, hot], i) => (
        <span
          key={k}
          className={hot ? "hot" : ""}
          style={{ animationDelay: `${i * 0.35}s` }}
        >
          <b>{k}</b>
          <em>{v}</em>
        </span>
      ))}
    </div>
  );
}

/** Annie 介面的「案例庫比對」：RAG 檢索出的前幾筆，第一名標出來 */
function CaseList({ V }: { V: TellerView }) {
  const rows = V.matches.slice(0, 4);
  const id = rows[0]?.id ?? "";
  const [at, setAt] = useState(0);
  useEffect(() => setAt(performance.now()), [id]);
  if (!rows.length) return null;
  const run = id && performance.now() - at < 2500;
  return (
    <div className={`db ${run ? "run" : ""}`}>
      <div className="muted">案例庫比對</div>
      {rows.map((c, i) => (
        <div
          key={c.id}
          className={`case-row ${i === 0 ? "hit" : ""}`}
          style={{ animationDelay: `${i * 0.18}s` }}
        >
          <span>{c.title}</span>
          <b>
            {i === 0 ? "✓ " : ""}
            {c.date || c.type}
          </b>
        </div>
      ))}
    </div>
  );
}

function MatchCard({
  V,
  send,
  done,
}: {
  V: TellerView;
  send: Send;
  done: boolean;
}) {
  const m = V.matches[0];
  if (!m)
    return (
      <div className="card">
        <b>手法比對</b>
        <p className="muted">
          聆聽中・
          {V.doubts.length ? `已有 ${V.doubts.length} 個疑點` : "還沒有疑點"}
        </p>
        <CaseList V={V} />
      </div>
    );
  const tool =
    V.pending_tool &&
    ["show_customer_case", "show_customer_comparison"].includes(
      V.pending_tool.name,
    )
      ? V.pending_tool
      : null;
  const sent = V.push?.state === "sent";
  const read = V.push?.state === "read";
  const show = () =>
    tool
      ? send("approve_tool", { tool_id: tool.id })
      : send("show_case", { case_id: m.id });
  const caseStep = V.steps.find((s) => s.id === "case");
  return (
    <div className="card match">
      <span className="chip amber">疑似手法</span>
      {justHit(V) && (
        <>
          {" "}
          <span className="chip red">🔥 剛比中</span>
        </>
      )}
      <h2>{m.type}</h2>
      <div className="row">
        {(m.hit_labels.length ? m.hit_labels : V.doubts)
          .slice(0, 5)
          .map((h) => (
            <span key={h} className="chip amber">
              {h}
            </span>
          ))}
      </div>
      <CaseList V={V} />
      <details>
        <summary>手法說明・相似案例（{m.src ?? "虛構示範案例"}）</summary>
        <p>
          <b>{m.title}</b>
        </p>
        {m.body.map((p) => (
          <p key={p}>{p}</p>
        ))}
      </details>
      {!done && (
        <div className="row" style={{ marginTop: 10 }}>
          <button
            type="button"
            className="dark"
            onClick={show}
            disabled={sent || caseStep?.st === "done"}
          >
            {sent
              ? "客戶正在看"
              : read || caseStep?.st === "done"
                ? "✓ 客戶已看過"
                : "給客戶看提醒"}
          </button>
          {caseStep?.st === "todo" && !sent && (
            <button
              type="button"
              className="link"
              onClick={() => send("step", { step: "case", result: "skip" })}
            >
              不符合
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function Habit({ V }: { V: TellerView }) {
  const b = V.txn.baseline;
  const bars: [string, number][] = [
    ["平常", b.p95 || 0],
    ["最高", b.max || 0],
    ["本次", V.txn.amount],
  ];
  const top = Math.max(...bars.map((x) => x[1]), 1);
  const times = V.txn.amount / Math.max(1, b.p95 || b.max || 1);
  return (
    <div className="card">
      <b>{V.txn.type === "withdrawal" ? "提領習慣" : "轉帳習慣"}</b>{" "}
      <span className="muted">
        平常約 {Math.round((b.p95 || b.max || 0) / 10_000)} 萬・本次約{" "}
        {times >= 1.5 ? `${Math.round(times)} 倍` : "相當"}
      </span>
      <div className="chart">
        {bars.map(([k, v]) => (
          <div key={k} className={k === "本次" ? "cur" : ""}>
            <i style={{ height: Math.max(4, (v / top) * 46) }} />
            {k}
          </div>
        ))}
      </div>
    </div>
  );
}

function Dock({
  V,
  send,
  onPass,
}: {
  V: TellerView;
  send: Send;
  onPass: () => void;
}) {
  const fam =
    V.customer.designated ?? V.customer.relatives.find((r) => r.phone) ?? null;
  const [want, setWant] = useState<"family" | "call165" | null>(null);
  const famStep = V.steps.find((s) => s.id === "family");
  const s165 = V.steps.find((s) => s.id === "call165");
  // 想直接打給家人／165：前面的步驟先記為略過，等系統提議撥號後自動核准
  // （不能只看 pending_tool：同時有別的提議時，它不一定排第一）
  const dialName = (step: "family" | "call165") =>
    step === "family" ? "dial_family_speaker" : "dial_165_speaker";
  const pendingDial = (step: "family" | "call165") =>
    V.tools.find((t) => t.name === dialName(step) && t.status === "pending");
  useEffect(() => {
    if (!want) return;
    const t = pendingDial(want);
    if (t) {
      send("approve_tool", { tool_id: t.id });
      setWant(null);
    }
  });
  const go = (step: "family" | "call165") => {
    const t = pendingDial(step);
    if (t) return send("approve_tool", { tool_id: t.id });
    // 資料還沒問完也能直接打：剩下的先記為不適用，系統才會提議撥號
    if (V.instr?.stage === "gather") send("skip_rest", {});
    for (const s of V.steps) {
      if (s.id === step) break;
      if (s.st === "todo") send("step", { step: s.id, result: "skip" });
    }
    setWant(step);
  };
  const famCalling =
    V.instr?.step === "family" && V.instr.title.includes("在線上");
  if (famCalling || V.call === "calling") {
    const opts: [string, () => void][] = famCalling
      ? [
          [
            "家人：沒有這件事",
            () => send("step", { step: "family", result: "denied" }),
          ],
          [
            "家人：確認屬實",
            () => send("step", { step: "family", result: "confirmed" }),
          ],
          [
            "未接通",
            () => send("step", { step: "family", result: "unreachable" }),
          ],
        ]
      : [
          ["常見詐騙手法", () => send("call_result", { result: "fraud" })],
          ["查無通報", () => send("call_result", { result: "clear" })],
        ];
    return (
      <div className="card dock">
        <span className="chip solid">
          {famCalling
            ? `📞 ${fam?.relation ?? "家人"} ${fam?.name ?? ""}`
            : "📞 165"}{" "}
          通話中
        </span>
        <span className="muted">掛斷後記錄結果</span>
        <span className="sp" />
        {opts.map(([t, f]) => (
          <button key={t} type="button" onClick={f}>
            {t}
          </button>
        ))}
      </div>
    );
  }
  const res = (s?: { st: string; res: string }) =>
    s && s.st !== "todo" && s.st !== "na" ? (
      <span className={`chip ${s.st === "skipped" ? "amber" : "ok"}`}>
        {s.res || (s.st === "skipped" ? "略過" : "完成")}
      </span>
    ) : null;
  return (
    <div className="card dock">
      {fam && (
        <button
          type="button"
          onClick={() => go("family")}
          disabled={!!famStep && famStep.st !== "todo"}
        >
          📞 {fam.relation} {fam.name} {res(famStep)}
        </button>
      )}
      <button
        type="button"
        onClick={() => go("call165")}
        disabled={!!s165 && s165.st !== "todo"}
      >
        📞 165 {res(s165)}
      </button>
      <span className="sp" />
      <button type="button" className="link" onClick={onPass}>
        查證無虞
      </button>
      <button
        type="button"
        onClick={() => send("decide", { decision: "review" })}
      >
        主管覆核
      </button>
      <button
        type="button"
        onClick={() => send("decide", { decision: "hold" })}
      >
        暫緩
      </button>
      <button
        type="button"
        className="pri"
        onClick={() => send("decide", { decision: "withdraw" })}
      >
        {V.txn.type === "withdrawal" ? "客戶取消提領" : "客戶取消轉帳"}
      </button>
    </div>
  );
}

function Outcome({
  V,
  send,
  pass,
  onBack,
  onNext,
}: {
  V: TellerView;
  send: Send;
  pass: boolean;
  onBack: () => void;
  onNext: () => void;
}) {
  const closed = V.phase === "closed";
  const draft = pass
    ? {
        outcome: V.doubts.length ? "safe" : "nc_done",
        reason: "行員查證後無疑慮，依客戶意願辦理。",
        follows: [],
      }
    : V.close_draft;
  const [text, setText] = useState(draft.reason);
  useEffect(() => setText(draft.reason), [draft.reason]);
  const head = closed
    ? V.outcome_label || "已結案"
    : pass
      ? "查證後辦理"
      : {
          withdraw: V.txn.type === "withdrawal" ? "提領已取消" : "轉帳已取消",
          hold: "交易已暫緩",
          review: "等待主管覆核",
        }[V.decision ?? "hold"];
  const safe = pass || V.txn_status === "posted";
  return (
    <div className="card now ok">
      <span className="k">{closed ? "已結案" : "確認結案"}</span>
      <div className="q">{head}</div>
      <textarea
        rows={3}
        value={closed ? V.close_reason || text : text}
        disabled={closed}
        onChange={(e) => setText(e.target.value)}
      />
      {!safe && (
        <div className="row" style={{ marginTop: 8 }}>
          <span className="hint">📅 3 天後電話關懷</span>
          <span className="hint">🔔 72 小時跨通路提醒</span>
        </div>
      )}
      <div className="row" style={{ marginTop: 10 }}>
        {closed ? (
          <button type="button" className="dark" onClick={onNext}>
            下一位客戶
          </button>
        ) : (
          <>
            <button
              type="button"
              className="pri"
              onClick={() =>
                send("close", {
                  outcome: draft.outcome,
                  reason: text,
                  follows: draft.follows,
                })
              }
            >
              確認結案
            </button>
            {pass && (
              <button type="button" onClick={onBack}>
                返回
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function Feedback({ V }: { V: TellerView }) {
  const [fed, setFed] = useState(false);
  const closed = V.phase === "closed";
  const label =
    V.outcome_label ||
    { withdraw: "攔阻：客戶取消", hold: "暫緩觀察", review: "待主管覆核" }[
      V.decision ?? "hold"
    ] ||
    "查證無虞";
  const conv = V.patterns
    .filter((p) => p.src === "對話" || p.src === "行員觀察")
    .map((p) => p.label);
  return (
    <div className="card">
      <b>⚡ 回寫雷神</b>
      <dl>
        <dt>結果</dt>
        <dd>{label}</dd>
        <dt>手法</dt>
        <dd>{V.matches[0]?.type ?? "未比中"}</dd>
        <dt>特徵</dt>
        <dd>{conv.length ? conv.join("、") : "—"}</dd>
      </dl>
      <p className="muted">只送標籤，不送錄音與逐字稿</p>
      <button
        type="button"
        className="dark"
        style={{ marginTop: 8, width: "100%" }}
        disabled={!closed || fed}
        onClick={() => setFed(true)}
      >
        {fed ? "✓ 已送出（模擬）" : closed ? "送出回饋" : "結案後可送出"}
      </button>
    </div>
  );
}

/* ---------------------------------------------------------------- 手法情報（SOP 與話術特徵） */

function Intel({ V }: { V: TellerView | null }) {
  return (
    <>
      <div className="flow">
        <div className="card node">
          <b>⚡ 雷神模型</b>
          <span className="muted">看交易與帳戶：誰需要關懷</span>
        </div>
        <div className="arrow">→</div>
        <div className="card node">
          <b>💬 雷神副駕</b>
          <span className="muted">看櫃台對話：下一句怎麼問</span>
        </div>
        <div className="arrow">→</div>
        <div className="card node">
          <b>↩︎ 回寫標籤</b>
          <span className="muted">攔阻或誤警，供模型調整</span>
        </div>
      </div>
      <div className="intel">
        {(V?.matches?.length ? V.matches : []).slice(0, 6).map((m) => (
          <div key={m.id} className="card">
            <span className="chip">使用中</span>
            <h3 style={{ marginTop: 8 }}>{m.type}</h3>
            {(m.date || m.src) && (
              <div style={{ marginTop: 6 }}>
                <span className="chip red">
                  🔥{" "}
                  {[m.date, m.src?.split("・")[0]].filter(Boolean).join("・")}
                </span>
              </div>
            )}
            <div className="quote">{m.title}</div>
            <div className="row">
              {m.hit_labels.map((h) => (
                <span key={h} className="chip amber">
                  {h}
                </span>
              ))}
            </div>
          </div>
        ))}
        {!V?.matches?.length && (
          <div className="card">
            <p className="muted">
              手法情報會依目前案件列出相似的手法（SOP 檔案 counter-care.v3.yaml
              與話術特徵目錄）。開始一筆服務後這裡會出現比中的手法。
            </p>
          </div>
        )}
      </div>
    </>
  );
}
