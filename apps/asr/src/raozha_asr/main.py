from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import settings

state: dict = {"model": None}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.model_path:
        from faster_whisper import WhisperModel  # 延後 import：沒有模型時不需要 CUDA

        state["model"] = WhisperModel(settings.model_path, device=settings.device, compute_type=settings.compute_type)
    yield
    state["model"] = None


app = FastAPI(title="raozha-asr", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "asr", "model_loaded": state["model"] is not None}
