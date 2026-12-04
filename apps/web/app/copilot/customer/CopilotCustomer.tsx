"use client";

/* 雷神副駕（Thor Copilot）客戶端：版面照組員 Annie 的介面原型，畫面狀態來自 api 的 customer_view。
   客戶看得到的字不出現「詐騙」「被騙」（SOP 規定，避免客戶覺得被指控）。 */

import { useCounter } from "@/lib/api";
import { DEMO, DemoBar } from "@/lib/demo";
import type { CustomerView } from "@/lib/types";

export default function CopilotCustomer() {
  const { view, send } = useCounter<CustomerView>("customer");
  const v = view ?? { screen: "standby" as const, can_speak: false };
  const on = v.screen !== "standby" && v.screen !== "consent";

  let h: React.ReactNode;
  switch (v.screen) {
    case "consent":
      h = (
        <>
          <h1>這次服務可以錄音嗎？</h1>
          <div className="box">
            <p>
              用途：協助行員確認這筆交易，保護您的存款。
              <br />
              不同意也一樣可以辦理，同意後也能隨時停止。
            </p>
          </div>
          <div className="row">
            <button
              type="button"
              className="pri"
              onClick={() => send("consent", { yes: true })}
            >
              同意錄音
            </button>
            <button
              type="button"
              onClick={() => send("consent", { yes: false })}
            >
              不同意，繼續辦理
            </button>
          </div>
        </>
      );
      break;
    case "case":
      h = (
        <>
          <h1>
            最近有人遇到類似的情況，
            <br />
            請您看一看
          </h1>
          <ol>
            {(v.case?.body ?? []).slice(0, 4).map((x) => (
              <li key={x}>{x}</li>
            ))}
          </ol>
          <div className="row">
            <button type="button" className="pri" onClick={() => send("read")}>
              我看完了
            </button>
            <button
              type="button"
              onClick={() => speak((v.case?.body ?? []).join(""))}
            >
              唸給我聽
            </button>
          </div>
        </>
      );
      break;
    case "compare":
      h = (
        <>
          <h1>請您比比看</h1>
          <ol>
            {(v.rows ?? []).map(([a, b]) => (
              <li key={a}>
                {a}：{b}
              </li>
            ))}
          </ol>
          <div className="row">
            <button type="button" className="pri" onClick={() => send("read")}>
              我看完了
            </button>
          </div>
        </>
      );
      break;
    case "safety":
      h = (
        <>
          <h1>請您看一看</h1>
          <ol>
            <li>檢察官和警察不會要您匯款或交付現金。</li>
            <li>要求保密，就是最需要找人確認的時候。</li>
            <li>有疑問，請撥打 165。</li>
          </ol>
          <div className="row">
            <button type="button" className="pri" onClick={() => send("read")}>
              我看完了
            </button>
          </div>
        </>
      );
      break;
    case "calling":
    case "family_call":
      h = (
        <>
          <h1>
            正在幫您打給
            {v.screen === "family_call" ? (v.relation ?? "家人") : " 165"}
          </h1>
          <p>行員用櫃台電話撥打，開擴音陪您一起聽。</p>
        </>
      );
      break;
    case "withdrawn":
      h = (
        <>
          <h1>這筆交易已經取消</h1>
          <p>您的錢還在帳戶裡。謝謝您願意多確認一下。</p>
        </>
      );
      break;
    case "held":
      h = (
        <>
          <h1>這筆交易先暫停</h1>
          <p>您的錢還在帳戶裡，和家人討論後再決定。</p>
        </>
      );
      break;
    case "serving":
      h = (
        <>
          <h1>行員正在為您服務</h1>
          <div className="box">
            <div>{v.customer_name ? `${v.customer_name} 您好` : "您好"}</div>
            <p>我們陪您一起確認這筆交易，慢慢來，不用急。</p>
          </div>
        </>
      );
      break;
    default:
      h = (
        <>
          <h1>歡迎光臨</h1>
          <p>請稍候，行員馬上為您服務。</p>
        </>
      );
  }

  return (
    <div className="thor-c">
      <header>雷神副駕・客戶服務螢幕</header>
      <div>
        {on &&
          (v.can_speak ? (
            <div className="rec">
              <span>
                <i />
                錄音中
              </span>
            </div>
          ) : (
            <div className="off">目前沒有錄音</div>
          ))}
      </div>
      <main>{h}</main>
      <footer>展示用模擬資料</footer>
      {DEMO && <DemoBar who="customer" />}
    </div>
  );
}

function speak(text: string) {
  try {
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "zh-TW";
    u.rate = 0.9;
    speechSynthesis.speak(u);
  } catch {}
}
