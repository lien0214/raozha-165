"""串流切句：收 16 kHz PCM16 音訊 → 依停頓切句 → 講話中出暫定字幕、講完出定稿。

- VAD：能量門檻＋自適應背景噪音（每 30 ms 一格）。定稿時再交給 faster-whisper 的 vad_filter 去掉靜音，避免幻覺字。
- 推論在 thread pool 裡跑，不卡 event loop；同一個模型用鎖排隊（兩條串流＝行員＋客戶，排隊成本很小）。
- 跟 Taiwan-Tongues 官方服務的差別：不固定每 3.2 秒切一刀，而是等說話停頓才定稿；講話中另外出暫定字幕。
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

SR = 16_000
FRAME = 480  # 30 ms


@dataclass
class VadConfig:
    start_frames: int = 3  # 連續幾格有聲音才算開始說話（90 ms）
    end_silence_ms: int = 700  # 停頓多久算一句講完
    max_segment_s: float = 15.0  # 太長就強制切
    min_segment_s: float = 0.3  # 太短（咳嗽、雜音）丟掉
    partial_every_s: float = 1.0
    ratio: float = 3.0  # 高於背景噪音幾倍算有聲音
    floor: float = 0.004  # 最低門檻（RMS，float32 -1..1）


Transcribe = Callable[[np.ndarray, bool], str]  # (audio float32, final) -> text
Emotion = Callable[[np.ndarray], dict | None]  # (audio float32) -> {"label", "score"} 或 None（失敗、沒開）


@dataclass
class Segmenter:
    """純邏輯（不碰網路、不碰模型），方便測試。feed() 回傳要做的事件。"""

    cfg: VadConfig = field(default_factory=VadConfig)
    noise: float = 0.01
    speaking: bool = False
    loud_run: int = 0
    silent_ms: int = 0
    voiced_ms: int = 0  # 這句裡真的有聲音的時間（不含前導與結尾停頓）
    buf: list[np.ndarray] = field(default_factory=list)
    pre: list[np.ndarray] = field(default_factory=list)  # 開始前一點點，避免切掉字頭
    pending: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float32))
    since_partial: float = 0.0

    def seg_seconds(self) -> float:
        return sum(len(b) for b in self.buf) / SR

    def audio(self) -> np.ndarray:
        return np.concatenate(self.buf) if self.buf else np.zeros(0, dtype=np.float32)

    def feed(self, pcm16: bytes) -> list[tuple[str, np.ndarray]]:
        """回傳 [("partial"|"final", audio)]。"""
        x = np.frombuffer(pcm16, dtype="<i2").astype(np.float32) / 32768.0
        self.pending = np.concatenate([self.pending, x])
        out: list[tuple[str, np.ndarray]] = []
        c = self.cfg
        while len(self.pending) >= FRAME:
            f, self.pending = self.pending[:FRAME], self.pending[FRAME:]
            rms = float(np.sqrt(np.mean(f * f)))
            loud = rms > max(c.floor, self.noise * c.ratio)
            if not self.speaking:
                self.noise = 0.95 * self.noise + 0.05 * rms if not loud else self.noise
                self.pre = (self.pre + [f])[-10:]  # 300 ms
                self.loud_run = self.loud_run + 1 if loud else 0
                if self.loud_run >= c.start_frames:
                    self.speaking, self.buf, self.silent_ms, self.since_partial = True, list(self.pre), 0, 0.0
                    self.voiced_ms = 30 * c.start_frames
                continue
            self.buf.append(f)
            self.silent_ms = 0 if loud else self.silent_ms + 30
            self.voiced_ms += 30 if loud else 0
            self.since_partial += 0.03
            seg = self.seg_seconds()
            if self.silent_ms >= c.end_silence_ms or seg >= c.max_segment_s:
                if self.voiced_ms >= c.min_segment_s * 1000 or seg >= c.max_segment_s:
                    out.append(("final", self.audio()))
                self.speaking, self.buf, self.pre, self.loud_run = False, [], [], 0
            elif c.partial_every_s > 0 and self.since_partial >= c.partial_every_s:
                self.since_partial = 0.0
                out.append(("partial", self.audio()))
        return out

    def flush(self) -> list[tuple[str, np.ndarray]]:
        if self.speaking and self.voiced_ms >= self.cfg.min_segment_s * 1000:
            a = self.audio()
            self.speaking, self.buf = False, []
            return [("final", a)]
        return []


class Stream:
    """一條連線：把 Segmenter 的事件交給模型，結果用 send() 回傳。"""

    def __init__(
        self,
        transcribe: Transcribe,
        send,
        lock: asyncio.Lock,
        cfg: VadConfig | None = None,
        emotion: Emotion | None = None,
    ):
        self.seg = Segmenter(cfg or VadConfig())
        self.transcribe = transcribe
        self.emotion = emotion
        self.send = send
        self.lock = lock
        self.partial_busy = False
        self.tasks: set[asyncio.Task] = set()

    async def feed(self, pcm16: bytes) -> None:
        for kind, audio in self.seg.feed(pcm16):
            await self._handle(kind, audio)

    async def close(self) -> None:
        for kind, audio in self.seg.flush():
            await self._handle(kind, audio)
        if self.tasks:
            await asyncio.gather(*self.tasks)

    async def _handle(self, kind: str, audio: np.ndarray) -> None:
        if kind == "partial":
            if self.partial_busy:  # 上一個暫定字幕還沒算完就跳過，不要排隊
                return
            self.partial_busy = True
            t = asyncio.create_task(self._run("partial", audio))
        else:
            t = asyncio.create_task(self._run("final", audio))
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        if kind == "final":
            await t  # 定稿依序送出

    async def _run(self, kind: str, audio: np.ndarray) -> None:
        t0 = time.perf_counter()
        try:
            async with self.lock:
                text = await asyncio.to_thread(self.transcribe, audio, kind == "final")
        finally:
            if kind == "partial":
                self.partial_busy = False
        text = (text or "").strip()
        if not text:
            return
        msg = {
            "type": kind,
            "text": text,
            "audio_s": round(len(audio) / SR, 2),
            "latency_s": round(time.perf_counter() - t0, 3),
        }
        if kind == "final" and self.emotion is not None:
            emo = await asyncio.to_thread(self.emotion, audio)  # 旁路：失敗回 None，不影響定稿
            if emo:
                msg["emotion"] = emo
        await self.send(msg)
