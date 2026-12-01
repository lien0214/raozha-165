"""聲音情緒服務（ASR 的旁路）：POST /emotion，body 是 16 kHz mono PCM16LE，回 {"label","score","all"}。

- 模型：emotion2vec+ large（FunASR Model License v1.1：可使用、修改、分享，須標示來源並保留模型名稱）
- 只綁 127.0.0.1，給同一台機器上的 ASR 服務呼叫（RAOZHA_ASR_EMOTION_URL=http://127.0.0.1:8101）
- 結果只用來給行員「應對提示」，不做身分辨識、不判斷詐騙。設計見 docs/70-research/voice-emotion-stress.md
"""

from __future__ import annotations

import os
import threading

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

MODEL = os.environ.get("RAOZHA_EMOTION_MODEL", "emotion2vec/emotion2vec_plus_large")
SR = 16_000
state: dict = {"model": None}
lock = threading.Lock()
app = FastAPI(title="raozha-emotion", version="0.1.0")


def model():
    if state["model"] is None:
        from funasr import AutoModel  # 延後 import：測試時不需要

        state["model"] = AutoModel(model=MODEL, hub="hf", device=os.environ.get("RAOZHA_EMOTION_DEVICE", "cuda:0"), disable_update=True)
    return state["model"]


def classify(audio: np.ndarray) -> dict:
    with lock:
        r = model().generate(audio, granularity="utterance", extract_embedding=False)[0]
    labels = [lb.split("/")[-1] for lb in r["labels"]]  # 「生气/angry」→ angry
    scores = [float(x) for x in r["scores"]]
    k = max(range(len(scores)), key=scores.__getitem__)
    return {"label": labels[k], "score": round(scores[k], 3), "all": {lb: round(s, 3) for lb, s in zip(labels, scores)}}


@app.on_event("startup")
def warmup() -> None:
    if os.environ.get("RAOZHA_EMOTION_LAZY") != "1":
        classify(np.zeros(SR, dtype=np.float32))


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "emotion", "model": MODEL, "loaded": state["model"] is not None}


@app.post("/emotion")
async def emotion(req: Request):
    body = await req.body()
    if len(body) < SR // 5 * 2:  # 少於 0.2 秒
        return JSONResponse({"error": "audio too short"}, status_code=400)
    audio = np.frombuffer(body[: len(body) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    return classify(audio)
