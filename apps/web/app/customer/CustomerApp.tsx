"use client";

/* 饒炸165 客戶螢幕（高齡友善：大字、高對比、一屏一件事、不催促）
   畫面由 api 決定（WebSocket）；客戶能做的事：同意／不同意錄音、我看完了、說話（先用模擬麥克風）。 */

import { MicButton, MicInput, Toasts } from "@/components/common";
import { useMic } from "@/lib/mic";
import { useCounter, useCounterCode } from "@/lib/api";
import type { CustomerView } from "@/lib/types";

type Send = (cmd: string, args?: Record<string, unknown>) => void;

function Top() {
  return (
    <header className="top">
      <span className="logo-mark">饒</span>
      <span className="name">匯款安全小提醒</span>
      <div className="spacer" />
      <span className="speak">🔊 唸給我聽</span>
      <div className="seg">
        <small>語言</small>
        <div className="opts">
          <span className="on">華語</span>
          <span>台語</span>
        </div>
      </div>
      <div className="seg">
        <small>字</small>
        <div className="opts">
          <span>大</span>
          <span className="on">特大</span>
        </div>
      </div>
    </header>
  );
}

function Shield() {
  return (
    <svg className="shield" viewBox="0 0 88 88" aria-hidden="true">
      <path d="M44 6 L76 18 V42 C76 62 62 76 44 82 C26 76 12 62 12 42 V18 Z" fill="#fff" stroke="#b3000e" strokeWidth="4" />
      <path d="M30 44 L40 54 L59 34" fill="none" stroke="#1f6b45" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ReadBar({ send, help }: { send: Send; help?: React.ReactNode }) {
  return (
    <section className="bottom">
      <p className="help">
        {help ?? (
          <>
            有問題，<b>直接跟櫃台的行員說</b>就好。
            <br />
            要不要匯款，由您自己決定。
          </>
        )}
      </p>
      <button type="button" className="btn btn-primary" onClick={() => send("read")}>
        我看完了
      </button>
    </section>
  );
}

const Calm = ({ title, sub }: { title: React.ReactNode; sub?: React.ReactNode }) => (
  <main className="wrap single">
    <section className="lead">
      <Shield />
      <h1>{title}</h1>
      {sub && <p className="calm">{sub}</p>}
    </section>
  </main>
);

function Safety({ send }: { send: Send }) {
  return (
    <>
      <main className="wrap">
        <section className="lead">
          <Shield />
          <h1>
            真正的<em>檢察官、警察</em>，<br />
            不會要您匯款或交錢
          </h1>
          <p className="calm">
            也不會要您<b>保密</b>、不讓家人知道。
            <br />
            不用急，<b>我們陪您一起確認</b>。
          </p>
        </section>
        <section className="card">
          <h2>您可以這樣做</h2>
          <div className="item">
            <div className="ic phone">
              <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#8a4b00" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <path d="M7 3h10v18H7z" />
                <path d="M4 4l16 16" />
              </svg>
            </div>
            <div>
              <b>先把電話掛掉</b>
              <span className="desc">慢慢想，不用馬上回答對方</span>
            </div>
          </div>
          <div className="item">
            <div className="ic call">
              <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#1d4f7a" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
              </svg>
            </div>
            <div>
              <b>
                打 <span className="num">165</span> 問問看
              </b>
              <span className="desc">免費反詐騙專線，有專人幫您確認</span>
            </div>
          </div>
          <div className="item">
            <div className="ic family">
              <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#1f6b45" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <circle cx="8" cy="8" r="3" />
                <circle cx="17" cy="9" r="2.5" />
                <path d="M3 20c0-3 2.5-5 5-5s5 2 5 5M13 20c0-2.5 2-4 4-4s4 1.5 4 4" />
              </svg>
            </div>
            <div>
              <b>跟家人說一聲</b>
              <span className="desc">多一個人幫您看，比較放心</span>
            </div>
          </div>
        </section>
      </main>
      <ReadBar send={send} />
    </>
  );
}

function Screen({ v, send }: { v: CustomerView; send: Send }) {
  switch (v.screen) {
    case "consent":
      return (
        <>
          <Calm
            title={
              <>
                為了保障您的權益，
                <br />
                這次服務會<em>錄音</em>
              </>
            }
            sub={
              <>
                錄音只用在這次服務。
                <br />
                您可以<b>不同意</b>，不影響辦理業務。
              </>
            }
          />
          <section className="bottom">
            <p className="help">
              有問題，<b>直接跟櫃台的行員說</b>就好。
            </p>
            <button type="button" className="btn btn-outline big" onClick={() => send("consent", { yes: false })}>
              不同意
            </button>
            <button type="button" className="btn btn-primary" onClick={() => send("consent", { yes: true })}>
              同意錄音
            </button>
          </section>
        </>
      );
    case "safety":
      return <Safety send={send} />;
    case "case":
      return v.case ? (
        <>
          <main className="wrap single">
            <article className="story">
              <span className="kicker">別人也遇過・{v.case.type}</span>
              <h1>{v.case.title}</h1>
              {v.case.body.map((p) => (
                <p key={p}>{p}</p>
              ))}
              <div className="src">{v.case.src}</div>
            </article>
          </main>
          <ReadBar
            send={send}
            help={
              <>
                看看這個故事，<b>和您遇到的有沒有像的地方</b>。<br />
                有問題直接跟行員說就好。
              </>
            }
          />
        </>
      ) : null;
    case "compare":
      return (
        <>
          <main className="wrap single">
            <section className="card">
              <h2>一起比比看</h2>
              <table className="cmp">
                <thead>
                  <tr>
                    <th>您遇到的</th>
                    <th>真正的檢察官、警察</th>
                  </tr>
                </thead>
                <tbody>
                  {(v.rows ?? []).map(([a, b]) => (
                    <tr key={a}>
                      <td>{a}</td>
                      <td>{b}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </main>
          <ReadBar
            send={send}
            help={
              <>
                不確定的話，<b>可以打 165 問問看</b>。
              </>
            }
          />
        </>
      );
    case "calling":
      return (
        <Calm
          title={
            <>
              正在幫您打 <em>165</em>
            </>
          }
          sub={
            <>
              行員已經用櫃台電話撥通，<b>開擴音</b>陪您一起聽。
            </>
          }
        />
      );
    case "withdrawn":
      return (
        <Calm
          title="這筆交易已經取消"
          sub={
            <>
              您的錢還在帳戶裡。<b>謝謝您願意多確認一下。</b>
            </>
          }
        />
      );
    case "held":
      return (
        <Calm
          title="這筆交易先暫停"
          sub={
            <>
              不用急，<b>跟家人討論後</b>再決定也可以。
            </>
          }
        />
      );
    case "serving":
      return (
        <Calm
          title="行員正在為您服務"
          sub={
            <>
              有問題，<b>直接跟行員說</b>就好。
            </>
          }
        />
      );
    default:
      return <Calm title="歡迎光臨" sub={<>請稍候，行員馬上為您服務。</>} />;
  }
}

export default function CustomerApp() {
  const { view, connected, toasts, send, pushToast, live } = useCounter<CustomerView>("customer");
  const mic = useMic("customer", pushToast);
  const code = useCounterCode();
  const v: CustomerView = view ?? { screen: "standby", can_speak: false };
  return (
    <>
      <Top />
      <Screen v={v} send={send} />
      <footer className="foot">
        <span>這個畫面是櫃台行員給您看的・不會要您輸入密碼或驗證碼</span>
        <span className="demo-tag">模擬資料・櫃台 {code}</span>
      </footer>
      {v.can_speak && (
        <div className="mic-dock">
          <div className="mic-row">
            <MicButton state={mic.state} level={mic.level} onStart={mic.start} onStop={mic.stop} enabled big />
            {live.customer && <span className="mic-cap">{live.customer}…</span>}
          </div>
          <MicInput who="客戶" enabled onSay={(text) => send("say", { text })} />
        </div>
      )}
      {!connected && <div className="offline">尚未連上櫃台，重試中…</div>}
      <Toasts items={toasts} />
    </>
  );
}
