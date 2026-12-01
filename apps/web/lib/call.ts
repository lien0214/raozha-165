"use client";

/* 系統內通話（行員端）：麥克風 → 16 kHz PCM16 → api → 客戶手機；客戶的聲音從同一條 WebSocket 回來播放。
   電話服務進行中才連線；逐字稿由 api 在客戶同意錄音後才送 ASR。建議行員戴耳機（避免回音）。 */

import { useCallback, useEffect, useRef, useState } from "react";
import { apiBase } from "./api";

export type CallState = "none" | "ringing" | "connected" | "ended";
export interface CallInfo {
  state: CallState;
  since?: number;
  ended_by?: string | null;
  customer_name?: string;
  asr?: "off" | "consent" | "connecting" | "on" | "down";
  reconnecting?: boolean; // 客戶 App 斷線、等重連
  desk?: "none" | "inviting" | "joined" | "left"; // 165 三方通話
}

export function useCall(code: string, active: boolean, onError?: (msg: string) => void) {
  const [info, setInfo] = useState<CallInfo>({ state: "none" });
  const [muted, setMuted] = useState(false);
  const [level, setLevel] = useState(0);
  const [peer, setPeer] = useState(0);
  const mutedRef = useRef(false);
  const ws = useRef<WebSocket | null>(null);

  useEffect(() => {
    mutedRef.current = muted;
  }, [muted]);

  useEffect(() => {
    if (!active || !code) return;
    let closed = false;
    let ctx: AudioContext | undefined;
    let stream: MediaStream | undefined;
    let node: AudioWorkletNode | undefined;
    let next = 0;
    let retry: ReturnType<typeof setTimeout>;

    const play = (buf: ArrayBuffer) => {
      if (!ctx) return;
      const pcm = new Int16Array(buf);
      const ab = ctx.createBuffer(1, pcm.length, 16000);
      const ch = ab.getChannelData(0);
      let pk = 0;
      for (let i = 0; i < pcm.length; i++) {
        ch[i] = pcm[i] / 32768;
        pk = Math.max(pk, Math.abs(ch[i]));
      }
      setPeer(pk);
      const src = ctx.createBufferSource();
      src.buffer = ab;
      src.connect(ctx.destination);
      const now = ctx.currentTime;
      if (next < now + 0.04 || next > now + 0.6) next = now + 0.08; // 小小的 jitter buffer；落後太多就重新對齊
      src.start(next);
      next += ab.duration;
    };

    const open = async () => {
      try {
        if (!ctx) {
          stream = await navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          });
          ctx = new AudioContext();
          await ctx.audioWorklet.addModule("/pcm-worklet.js");
          node = new AudioWorkletNode(ctx, "pcm-16k");
          ctx.createMediaStreamSource(stream).connect(node);
          node.port.onmessage = (e) => {
            setLevel(mutedRef.current ? 0 : e.data.peak);
            const s = ws.current;
            if (!mutedRef.current && s?.readyState === WebSocket.OPEN) s.send(e.data.pcm);
          };
        }
        if (closed) return;
        const s = new WebSocket(`${apiBase().replace(/^http/, "ws")}/api/counters/${code}/call`);
        s.binaryType = "arraybuffer";
        ws.current = s;
        s.onmessage = (e) => {
          if (typeof e.data !== "string") return play(e.data as ArrayBuffer);
          const m = JSON.parse(e.data);
          if (m.type === "call") setInfo(m);
        };
        s.onclose = () => {
          if (!closed) retry = setTimeout(open, 1000);
        };
      } catch (e) {
        onError?.(`無法開啟麥克風：${(e as Error).message}`);
      }
    };
    open();
    return () => {
      closed = true;
      clearTimeout(retry);
      ws.current?.close();
      ws.current = null;
      node?.disconnect();
      stream?.getTracks().forEach((t) => t.stop());
      ctx?.close().catch(() => {});
      setInfo({ state: "none" });
      setLevel(0);
      setPeer(0);
    };
  }, [active, code, onError]);

  const hangup = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ type: "hangup" }));
  }, []);

  const redial = useCallback(() => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({ type: "redial" }));
  }, []);

  return { info, muted, setMuted, level, peer, hangup, redial };
}
