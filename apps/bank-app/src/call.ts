// 系統內通話（客戶端）：登入後一直開著 /api/mobile/{cid}/ws。
// 行員接單 → 收到 ringing → 客戶接聽 → 麥克風（16 kHz PCM16，iOS 有回音消除）↔ 行員。
// 音訊用 @speechmatics/expo-two-way-audio（原生模組，要用 development / release build，Expo Go 不行）。
import {
  addExpoTwoWayAudioEventListener,
  initialize,
  playPCMData,
  requestMicrophonePermissionsAsync,
  tearDown,
  toggleRecording,
} from "./audio";
import { Platform } from "react-native";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiUrl } from "./api";

export type CallState = "none" | "ringing" | "connected" | "ended";
export type CallInfo = { state: CallState; since?: number; ended_by?: string | null; counter?: string };

export function useCall(cid: string | null) {
  const [info, setInfo] = useState<CallInfo>({ state: "none" });
  const [muted, setMuted] = useState(false);
  const [err, setErr] = useState("");
  const ws = useRef<WebSocket | null>(null);
  const audioOn = useRef(false);
  const mutedRef = useRef(false);
  mutedRef.current = muted;

  const stopAudio = useCallback(() => {
    if (!audioOn.current) return;
    audioOn.current = false;
    try {
      toggleRecording(false);
      tearDown();
    } catch {}
  }, []);

  useEffect(() => {
    if (!cid) return;
    let closed = false;
    let retry: ReturnType<typeof setTimeout>;
    const open = () => {
      const s = new WebSocket(`${apiUrl().replace(/^http/, "ws")}/api/mobile/${cid}/ws`);
      s.binaryType = "arraybuffer";
      ws.current = s;
      s.onmessage = (e) => {
        if (typeof e.data !== "string") {
          if (audioOn.current) playPCMData(new Uint8Array(e.data as ArrayBuffer));
          return;
        }
        const m = JSON.parse(e.data);
        if (m.type !== "call") return;
        setInfo(m);
        if (m.state === "ended" || m.state === "none") stopAudio();
      };
      s.onclose = () => {
        if (!closed) retry = setTimeout(open, 1500);
      };
    };
    open();
    const sub = addExpoTwoWayAudioEventListener("onMicrophoneData", (ev) => {
      const s = ws.current;
      if (audioOn.current && !mutedRef.current && s?.readyState === WebSocket.OPEN) s.send(ev.data);
    });
    return () => {
      closed = true;
      clearTimeout(retry);
      sub.remove();
      ws.current?.close();
      ws.current = null;
      stopAudio();
      setInfo({ state: "none" });
    };
  }, [cid, stopAudio]);

  const answer = useCallback(async () => {
    setErr("");
    const p = await requestMicrophonePermissionsAsync();
    if (!p.granted) {
      setErr(
        Platform.OS === "web"
          ? "需要麥克風權限才能接聽：請在瀏覽器網址列允許麥克風（網址要是 https 或 localhost）"
          : "需要麥克風權限才能接聽：請到「設定 → 示範銀行」打開麥克風",
      );
      return;
    }
    await initialize();
    toggleRecording(true);
    audioOn.current = true;
    setMuted(false);
    ws.current?.send(JSON.stringify({ type: "answer" }));
  }, []);

  const hangup = useCallback(() => {
    ws.current?.send(JSON.stringify({ type: "hangup" }));
    stopAudio();
  }, [stopAudio]);

  const dismiss = useCallback(() => setInfo({ state: "none" }), []);

  return { info, muted, setMuted, answer, hangup, dismiss, err };
}
