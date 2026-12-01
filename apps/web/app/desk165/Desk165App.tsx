"use client";

/* 165 反詐騙專線的「模擬席位」（示範用，不是真的 165）。
   電話關懷時，行員核准「邀 165 加入」→ 這裡收到邀請 → 接聽後跟客戶、行員三方通話；
   專員的話也會進逐字稿。說明完記下結果（常見詐騙手法／查無相關通報），行員畫面會同步。 */

import { useCallback, useEffect, useRef, useState } from "react";
import { apiBase } from "@/lib/api";
import "./desk165.css";

interface Brief {
  summary?: string;
  amount?: string;
  doubts?: string[];
  customer?: string;
  call_result?: string | null;
}
interface DeskCall {
  counter: string;
  state: string;
  desk: string;
  since?: number;
  customer_name?: string;
  brief: Brief;
}

const TIPS = [
  "檢察官、警察不會用電話辦案，也不會要民眾匯款或交付現金。",
  "沒有「監管帳戶」「安全帳戶」這種東西。",
  "要求保密、不能告訴家人，是常見的手法。",
  "先不要匯，掛電話後打給家人，或直接到警察局確認。",
];

export default function Desk165App() {
  const [calls, setCalls] = useState<DeskCall[]>([]);
  const [joined, setJoined] = useState<string | null>(null);
  const [online, setOnline] = useState(false);
  const [muted, setMuted] = useState(false);
  const [level, setLevel] = useState(0);
  const [err, setErr] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const ws = useRef<WebSocket | null>(null);
  const mutedRef = useRef(false);
  const audio = useRef<{ ctx: AudioContext; stream: MediaStream; node: AudioWorkletNode; next: number } | null>(null);
  mutedRef.current = muted;

  const stopAudio = useCallback(() => {
    const a = audio.current;
    audio.current = null;
    if (!a) return;
    a.node.disconnect();
    a.stream.getTracks().forEach((t) => t.stop());
    a.ctx.close().catch(() => {});
    setLevel(0);
  }, []);

  const startAudio = useCallback(async () => {
    if (audio.current) return;
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    const ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/pcm-worklet.js");
    const node = new AudioWorkletNode(ctx, "pcm-16k");
    ctx.createMediaStreamSource(stream).connect(node);
    node.port.onmessage = (e) => {
      setLevel(mutedRef.current ? 0 : e.data.peak);
      const s = ws.current;
      if (!mutedRef.current && s?.readyState === WebSocket.OPEN) s.send(e.data.pcm);
    };
    audio.current = { ctx, stream, node, next: 0 };
  }, []);

  const play = useCallback((buf: ArrayBuffer) => {
    const a = audio.current;
    if (!a) return;
    const pcm = new Int16Array(buf);
    const ab = a.ctx.createBuffer(1, pcm.length, 16000);
    const ch = ab.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const src = a.ctx.createBufferSource();
    src.buffer = ab;
    src.connect(a.ctx.destination);
    const now = a.ctx.currentTime;
    if (a.next < now + 0.04 || a.next > now + 0.6) a.next = now + 0.08;
    src.start(a.next);
    a.next += ab.duration;
  }, []);

  useEffect(() => {
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    const open = () => {
      const s = new WebSocket(`${apiBase().replace(/^http/, "ws")}/api/desk165/ws`);
      s.binaryType = "arraybuffer";
      ws.current = s;
      s.onopen = () => setOnline(true);
      s.onmessage = (e) => {
        if (typeof e.data !== "string") return play(e.data as ArrayBuffer);
        const m = JSON.parse(e.data);
        if (m.type === "desk") {
          setCalls(m.calls);
          setJoined(m.joined);
          if (!m.joined) stopAudio();
        } else if (m.type === "error") setErr(m.msg);
      };
      s.onclose = () => {
        setOnline(false);
        if (!closed) retry = setTimeout(open, 1000);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(retry);
      ws.current?.close();
      stopAudio();
    };
  }, [play, stopAudio]);

  const send = (m: Record<string, unknown>) => ws.current?.readyState === WebSocket.OPEN && ws.current.send(JSON.stringify(m));
  const join = async (code: string) => {
    setErr("");
    setSent(null);
    try {
      await startAudio();
      send({ type: "join", counter: code });
    } catch (e) {
      setErr(`無法開啟麥克風：${(e as Error).message}`);
    }
  };
  const result = (code: string, r: "fraud" | "clear") => {
    send({ type: "result", counter: code, result: r });
    setSent(r);
  };

  const mine = calls.find((c) => c.counter === joined);
  const waiting = calls.filter((c) => c.desk === "inviting");

  return (
    <div className="desk">
      <header className="dk-top">
        <div className="dk-mark">165</div>
        <div>
          <b>反詐騙諮詢專線・專員席位</b>
          <small>模擬席位，僅供示範（不是真的 165 專線）</small>
        </div>
        <span className={`dk-on ${online ? "on" : ""}`}>{online ? "席位上線" : "連線中…"}</span>
      </header>

      <main className="dk-main">
        {err && <p className="dk-err">{err}</p>}
        {mine ? (
          <section className="dk-card live">
            <div className="dk-eyebrow">通話中・櫃台 {mine.counter}</div>
            <h1>{mine.brief.customer || mine.customer_name}</h1>
            <p className="dk-sum">{mine.brief.summary}</p>
            {!!mine.brief.doubts?.length && (
              <div className="dk-doubts">
                {mine.brief.doubts.map((d) => (
                  <span key={d}>{d}</span>
                ))}
              </div>
            )}
            <div className="dk-lv" aria-label="您的音量">
              <i style={{ width: `${Math.min(100, level * 160)}%` }} />
            </div>
            <h2>可以這樣說明</h2>
            <ul className="dk-tips">
              {TIPS.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
            <h2>說明結果</h2>
            <div className="dk-row">
              <button type="button" className={`dk-btn ${sent === "fraud" ? "on" : ""}`} onClick={() => result(mine.counter, "fraud")}>
                這是常見詐騙手法
              </button>
              <button type="button" className={`dk-btn ${sent === "clear" ? "on" : ""}`} onClick={() => result(mine.counter, "clear")}>
                查無相關通報
              </button>
            </div>
            {(sent || mine.brief.call_result) && <p className="dk-ok">已記錄，行員畫面會同步。</p>}
            <div className="dk-row end">
              <button type="button" className="dk-btn ghost" onClick={() => setMuted(!muted)} aria-pressed={muted}>
                {muted ? "取消靜音" : "靜音"}
              </button>
              <button type="button" className="dk-btn leave" onClick={() => send({ type: "leave" })}>
                離開通話
              </button>
            </div>
          </section>
        ) : waiting.length ? (
          waiting.map((c) => (
            <section key={c.counter} className="dk-card ring">
              <div className="dk-eyebrow">銀行邀請加入通話・櫃台 {c.counter}</div>
              <h1>{c.brief.customer || c.customer_name}</h1>
              <p className="dk-sum">
                {c.brief.amount}・{c.brief.summary}
              </p>
              {!!c.brief.doubts?.length && (
                <div className="dk-doubts">
                  {c.brief.doubts.map((d) => (
                    <span key={d}>{d}</span>
                  ))}
                </div>
              )}
              <button type="button" className="dk-btn primary" onClick={() => join(c.counter)}>
                接聽，加入三方通話
              </button>
            </section>
          ))
        ) : (
          <section className="dk-card idle">
            <h1>等待銀行邀請</h1>
            <p className="dk-sum">行員在電話關懷時核准「邀 165 專員加入」，邀請會出現在這裡。建議戴耳機。</p>
          </section>
        )}
      </main>
    </div>
  );
}
