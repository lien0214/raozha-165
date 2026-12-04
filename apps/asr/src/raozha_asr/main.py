"""饒炸165 串流 ASR 服務（無狀態、不連資料庫）。

WS /ws/stream：client 送 16 kHz mono PCM16LE 二進位音訊；送文字 {"type":"end"} 表示結束。
server 回 {"type":"partial"|"final","text","audio_s","latency_s"}；有設 RAOZHA_ASR_EMOTION_URL 時，
定稿另外帶 "emotion": {"label","score"}（apps/emotion 的 emotion2vec+；失敗就不帶）。
"""

import asyncio
import json
import logging
import urllib.request
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from .config import settings
from .stream import SR, Stream, VadConfig

log = logging.getLogger("raozha.asr")
state: dict = {"transcribe": None, "model": None, "emotion": None}
lock = asyncio.Lock()  # 同一個模型：推論排隊


def fake_transcribe(audio: np.ndarray, final: bool) -> str:
    return f"（測試語音 {len(audio) / SR:.1f} 秒）" if final else "（說話中…）"


def make_emotion(url: str, timeout_s: float):
    """呼叫聲音情緒服務（POST 16 kHz PCM16）。任何錯誤都回 None：情緒只是旁路，不能拖垮 ASR。"""

    def run(audio: np.ndarray) -> dict | None:
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        req = urllib.request.Request(  # noqa: S310 — 只連設定好的內部位址（http://127.0.0.1）
            url.rstrip("/") + "/emotion", data=pcm, headers={"content-type": "application/octet-stream"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as r:  # noqa: S310
                d = json.loads(r.read())
            return {"label": str(d["label"]), "score": float(d["score"])}
        except Exception as e:  # noqa: BLE001
            log.debug("emotion failed: %s", e)
            return None

    return run


def max_tokens(seconds: float) -> int:
    """正常說話每秒約 4–6 個字；給到每秒 12 個 token＋緩衝，超過的多半是幻覺重複。"""
    return int(seconds * 12) + 16


def make_transcribe(model):
    def run(audio: np.ndarray, final: bool) -> str:
        segs, _ = model.transcribe(
            audio,
            language=settings.language,
            beam_size=5 if final else 1,
            vad_filter=final,  # 定稿時去掉靜音，避免幻覺字
            condition_on_previous_text=False,
            without_timestamps=True,
            # 限制輸出長度：少數片段會產生重複的幻覺輸出（暫定字幕 p95 3 秒，見 deployment-options.md）
            max_new_tokens=max_tokens(len(audio) / SR),
        )
        return "".join(s.text for s in segs)

    return run


def make_remote(endpoint: str, region: str):
    """SageMaker GPU 辨識：送一句 16 kHz PCM16，拿回文字。失敗就 raise（跟本機模型一樣，由 Stream 處理）。"""
    import boto3  # noqa: PLC0415 — 只有用 SageMaker 時才需要

    client = boto3.client("sagemaker-runtime", region_name=region)

    def run(audio: np.ndarray, final: bool) -> str:
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        r = client.invoke_endpoint(
            EndpointName=endpoint,
            ContentType="application/octet-stream",
            CustomAttributes=f"final={int(final)}",
            Body=pcm,
        )
        return json.loads(r["Body"].read())["text"]

    return run


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.sagemaker_endpoint:
        run = make_remote(settings.sagemaker_endpoint, settings.sagemaker_region)
        await asyncio.to_thread(run, np.zeros(SR, dtype=np.float32), True)  # 確認連得到
        state.update(model="sagemaker:" + settings.sagemaker_endpoint, transcribe=run)
        log.info("using SageMaker endpoint %s", settings.sagemaker_endpoint)
    elif settings.model_path:
        from faster_whisper import WhisperModel  # 延後 import：沒有模型時不需要 CUDA

        model = WhisperModel(
            settings.model_path,
            device=settings.device,
            compute_type=settings.compute_type,
            cpu_threads=settings.cpu_threads,
        )
        run = make_transcribe(model)
        await asyncio.to_thread(run, np.zeros(SR, dtype=np.float32), True)  # 暖機
        state.update(model=model, transcribe=run)
        log.info("model loaded: %s", settings.model_path)
    elif settings.fake:
        state["transcribe"] = fake_transcribe
        log.warning("RAOZHA_ASR_FAKE=1：使用假的辨識結果")
    if settings.emotion_url:
        state["emotion"] = make_emotion(settings.emotion_url, settings.emotion_timeout_s)
        log.info("emotion service: %s", settings.emotion_url)
    yield
    state.update(model=None, transcribe=None, emotion=None)


app = FastAPI(title="raozha-asr", version="0.2.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "asr",
        "model_loaded": state["model"] is not None,
        "mode": "model" if state["model"] is not None else "fake" if state["transcribe"] else "none",
        "emotion": bool(state["emotion"]),
    }


@app.websocket("/ws/stream")
async def stream(ws: WebSocket) -> None:
    await ws.accept()
    if state["transcribe"] is None:
        await ws.send_json({"type": "error", "msg": "no model loaded"})
        await ws.close(code=1011)
        return
    cfg = VadConfig(partial_every_s=settings.partial_every_s)
    s = Stream(state["transcribe"], ws.send_json, lock, cfg, emotion=state["emotion"])
    try:
        while True:
            m = await ws.receive()
            if m.get("bytes"):
                await s.feed(m["bytes"])
            elif m.get("text") and '"end"' in m["text"]:
                break
            elif m["type"] == "websocket.disconnect":
                return
        await s.close()
        await ws.send_json({"type": "closed"})
        await ws.close()
    except WebSocketDisconnect:
        pass
