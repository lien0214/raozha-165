"""向量服務（RAG 用）：文字 → BAAI/bge-m3 dense 向量（1024 維、已正規化）。

跑在有 GPU 的機器（開發用 ryan5080 GPU 1），只綁 127.0.0.1；api 透過 tunnel 連 /embed。
新聞有著作權，向量一律在本地算，不送雲端服務。

    POST /embed {"texts": ["...", ...]}  → {"model", "dim", "vectors": [[...], ...]}（一次最多 64 句）
    GET  /health
"""

from __future__ import annotations

import os

import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from transformers import AutoModel, AutoTokenizer

MODEL = os.environ.get("RAOZHA_EMBED_MODEL", "BAAI/bge-m3")
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

tok = AutoTokenizer.from_pretrained(MODEL)
model = AutoModel.from_pretrained(MODEL, torch_dtype=torch.float16 if DEVICE == "cuda" else torch.float32).to(DEVICE).eval()
app = FastAPI(title="raozha-embed")


class EmbedIn(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=64)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "embed", "model": MODEL, "device": DEVICE}


@app.post("/embed")
def embed(x: EmbedIn) -> dict:
    if any(len(t) > 8000 for t in x.texts):
        raise HTTPException(413, "text too long")
    with torch.no_grad():
        b = tok(x.texts, padding=True, truncation=True, max_length=512, return_tensors="pt").to(DEVICE)
        cls = model(**b).last_hidden_state[:, 0]  # bge-m3 的 dense 向量 = [CLS]，再做 L2 正規化
        v = torch.nn.functional.normalize(cls.float(), dim=-1)
    return {"model": MODEL, "dim": v.shape[1], "vectors": v.cpu().tolist()}
