"""SageMaker 推論容器：GPU 上的 Breeze-ASR-26。只做「一句音訊 → 文字」，切句仍在 apps/asr（CPU 機器）。

GET /ping；POST /invocations，body = 16 kHz mono PCM16LE，CustomAttributes: final=1/0 → {"text", "infer_s"}
"""

import os
import time

import numpy as np
from fastapi import FastAPI, Request
from faster_whisper import WhisperModel

model = WhisperModel(os.environ.get("MODEL_PATH", "/opt/ml/breeze-26"), device="cuda",
                     compute_type=os.environ.get("COMPUTE_TYPE", "int8_float16"))
model.transcribe(np.zeros(16000, dtype=np.float32), language="zh")  # 暖機
app = FastAPI()


@app.get("/ping")
def ping():
    return {"ok": True}


@app.post("/invocations")
async def invocations(req: Request):
    body = await req.body()
    audio = np.frombuffer(body[: len(body) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    final = "final=0" not in req.headers.get("x-amzn-sagemaker-custom-attributes", "")
    t = time.time()
    segs, _ = model.transcribe(audio, language="zh", beam_size=5 if final else 1, vad_filter=final,
                               condition_on_previous_text=False, without_timestamps=True,
                               max_new_tokens=int(len(audio) / 16000 * 12) + 16)
    text = "".join(s.text for s in segs)
    return {"text": text, "infer_s": round(time.time() - t, 3)}
