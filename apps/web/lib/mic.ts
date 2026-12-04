"use client";

/* 麥克風收音：getUserMedia → AudioWorklet（16 kHz PCM16）→ api 的 /audio WebSocket → ASR。
   需要安全來源（localhost 或 https）才能用麥克風。 */

import { useCallback, useEffect, useRef, useState } from "react";
import { apiBase, counterCode, type Role } from "./api";

export type MicState = "off" | "starting" | "on" | "error";

const DEMO = process.env.NEXT_PUBLIC_DEMO === "1";

/* 展示模式（GitHub Pages）沒有 api：收音按鈕不做事 */
function useDemoMic() {
  return { state: "idle" as const, level: 0, start: () => {}, stop: () => {} };
}

export const useMic: typeof realUseMic = DEMO
  ? (useDemoMic as never)
  : realUseMic;

function realUseMic(
  role: Exclude<Role, "supervisor">,
  onError?: (msg: string) => void,
) {
  const [state, setState] = useState<MicState>("off");
  const [level, setLevel] = useState(0);
  const parts = useRef<{
    ctx?: AudioContext;
    stream?: MediaStream;
    ws?: WebSocket;
    node?: AudioWorkletNode;
  }>({});

  const stop = useCallback(() => {
    const p = parts.current;
    try {
      if (p.ws?.readyState === WebSocket.OPEN)
        p.ws.send(JSON.stringify({ type: "end" }));
    } catch {}
    p.node?.disconnect();
    p.stream?.getTracks().forEach((t) => t.stop());
    p.ctx?.close().catch(() => {});
    setTimeout(() => p.ws?.close(), 3000); // 等最後一句定稿
    parts.current = {};
    setState("off");
    setLevel(0);
  }, []);

  const start = useCallback(async () => {
    if (parts.current.ws) return;
    setState("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      const ctx = new AudioContext();
      await ctx.audioWorklet.addModule("/pcm-worklet.js");
      const src = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, "pcm-16k");
      const ws = new WebSocket(
        `${apiBase().replace(/^http/, "ws")}/api/counters/${counterCode()}/audio?role=${role}`,
      );
      ws.binaryType = "arraybuffer";
      parts.current = { ctx, stream, ws, node };
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        if (m.type === "ready") setState("on");
        if (m.type === "error") {
          onError?.(m.msg);
          stop();
          setState("error");
        }
      };
      ws.onclose = () => {
        if (parts.current.ws === ws) stop();
      };
      node.port.onmessage = (e) => {
        setLevel(e.data.peak);
        if (ws.readyState === WebSocket.OPEN) ws.send(e.data.pcm);
      };
      src.connect(node);
    } catch (e) {
      onError?.(`無法開啟麥克風：${(e as Error).message}`);
      stop();
      setState("error");
    }
  }, [role, onError, stop]);

  useEffect(() => stop, [stop]);
  return { state, level, start, stop };
}
