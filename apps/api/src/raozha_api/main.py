import logging

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import repo
from . import rules as R
from .asr import SPEAKER, bridge
from .config import settings
from .hub import ROLES, Conflict, hub
from .session import CommandError

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="raozha-api", version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health() -> dict:
    """基礎健康檢查；不含機密資訊。"""
    return {"status": "ok", "service": "api"}


# ---------------------------------------------------------------- 客戶（模擬資料）


@app.get("/api/customers")
def customers(q: str = "") -> list[dict]:
    return repo.list_customers(q)


@app.get("/api/customers/{customer_id}")
def customer(customer_id: str) -> dict:
    c = repo.get_customer(customer_id)
    if not c:
        raise HTTPException(404, "customer not found")
    return {**c, "payees": repo.payee_options(customer_id)}


@app.get("/api/meta")
def meta() -> dict:
    """前端用的固定選項。"""
    return {
        "decline_reasons": R.DECLINE_REASONS,
        "note_chips": list(R.NOTE_CHIPS),
        "outcomes": R.OUTCOMES,
        "follows": {k: v[1] for k, v in R.FOLLOWS.items()},
        "compare_rows": R.COMPARE_ROWS,
        "news_src": R.NEWS_SRC,
    }


# ---------------------------------------------------------------- 櫃台 session


class TxnIn(BaseModel):
    type: str = Field(pattern="^(transfer|withdrawal)$")
    amount: float = Field(gt=0, le=100_000_000)
    source: str = Field("savings", pattern="^(savings|time_deposit)$")
    payee_id: str | None = None


class StartIn(BaseModel):
    customer_id: str
    txn: TxnIn


@app.post("/api/counters/{code}/sessions", status_code=201)
async def start_session(code: str, body: StartIn) -> dict:
    try:
        return await hub.start(code, body.customer_id, body.txn.model_dump())
    except Conflict as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.get("/api/counters/{code}")
async def counter_state(code: str) -> dict:
    c = await hub.counter(code)
    return {"presence": hub.presence(c), **hub.views(c)}


@app.websocket("/api/counters/{code}/ws")
async def counter_ws(ws: WebSocket, code: str, role: str = Query(...)) -> None:
    origin = ws.headers.get("origin")
    if role not in ROLES or (origin and origin not in settings.cors_origins):
        await ws.close(code=1008)
        return
    await ws.accept()
    c = await hub.join(code, role, ws)
    try:
        while True:
            msg = await ws.receive_json()
            name, args = msg.get("cmd"), msg.get("args") or {}
            if not isinstance(name, str) or not isinstance(args, dict):
                await ws.send_json({"type": "error", "msg": "bad message"})
                continue
            try:
                await hub.command(code, role, name, args)
            except CommandError as e:
                await ws.send_json({"type": "error", "msg": str(e)})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(c, role, ws)


@app.websocket("/api/counters/{code}/audio")
async def counter_audio(ws: WebSocket, code: str, role: str = Query(...)) -> None:
    """瀏覽器麥克風：16 kHz mono PCM16LE 二進位音訊；文字 {"type":"end"} 結束。"""
    origin = ws.headers.get("origin")
    if role not in SPEAKER or (origin and origin not in settings.cors_origins):
        await ws.close(code=1008)
        return
    await ws.accept()
    await hub.counter(code)
    await bridge(hub, code, role, ws)
    await ws.close()
