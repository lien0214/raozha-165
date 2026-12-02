// 網頁版通話音訊：跟原生版（@speechmatics/expo-two-way-audio）同一組介面，用 Web Audio 實作。
// 麥克風 → 16 kHz mono PCM16（每 100 ms 一包）→ onMicrophoneData；收到的 PCM16 16 kHz 排進播放佇列。
// 做法跟行員網頁（apps/web/lib/call.ts、public/pcm-worklet.js）一樣。
// 注意：瀏覽器只有在 https 或 localhost 才給麥克風。

type MicListener = (ev: { data: Uint8Array }) => void;

const WORKLET = `
class Pcm16k extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.out = new Int16Array(1600); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    while (this.pos < ch.length) {
      const i = Math.floor(this.pos), f = this.pos - i, a = ch[i], b = i + 1 < ch.length ? ch[i + 1] : a;
      this.out[this.n++] = Math.max(-1, Math.min(1, a + (b - a) * f)) * 32767;
      if (this.n === this.out.length) {
        this.port.postMessage(this.out.buffer, [this.out.buffer]);
        this.out = new Int16Array(1600); this.n = 0;
      }
      this.pos += this.ratio;
    }
    this.pos -= ch.length;
    return true;
  }
}
registerProcessor("pcm-16k", Pcm16k);`;

const listeners = new Set<MicListener>();
let ctx: AudioContext | null = null;
let stream: MediaStream | null = null;
let node: AudioWorkletNode | null = null;
let recording = false;
let next = 0;

export const addExpoTwoWayAudioEventListener = (_event: string, cb: MicListener) => {
  listeners.add(cb);
  return { remove: () => listeners.delete(cb) };
};

export const requestMicrophonePermissionsAsync = async () => {
  if (!navigator.mediaDevices?.getUserMedia) return { granted: false }; // 不是 https／localhost
  try {
    stream ??= await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    return { granted: true };
  } catch {
    return { granted: false };
  }
};

export const initialize = async () => {
  if (ctx) return;
  ctx = new AudioContext();
  await ctx.resume(); // 「接聽」是使用者點擊，這時候才能開始出聲
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await ctx.audioWorklet.addModule(url);
  URL.revokeObjectURL(url);
  if (!stream) await requestMicrophonePermissionsAsync();
  if (!stream) return;
  node = new AudioWorkletNode(ctx, "pcm-16k");
  ctx.createMediaStreamSource(stream).connect(node);
  node.port.onmessage = (e) => {
    if (!recording) return;
    const data = new Uint8Array(e.data as ArrayBuffer);
    for (const cb of listeners) cb({ data });
  };
  next = 0;
};

export const toggleRecording = (on: boolean) => {
  recording = on;
};

export const playPCMData = (d: Uint8Array) => {
  if (!ctx) return;
  const pcm = new Int16Array(d.buffer, d.byteOffset, Math.floor(d.byteLength / 2));
  const buf = ctx.createBuffer(1, pcm.length, 16000);
  const ch = buf.getChannelData(0);
  for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(ctx.destination);
  const now = ctx.currentTime;
  if (next < now + 0.04 || next > now + 0.6) next = now + 0.08; // 小 jitter buffer；落後太多就重新對齊
  src.start(next);
  next += buf.duration;
};

export const tearDown = () => {
  recording = false;
  node?.disconnect();
  node = null;
  for (const t of stream?.getTracks() ?? []) t.stop();
  stream = null;
  void ctx?.close();
  ctx = null;
};
