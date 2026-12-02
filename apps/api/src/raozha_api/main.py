import asyncio
import logging
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl

from fastapi import FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import calls, mobile, recordings, repo, telephony
from . import rules as R
from .asr import SPEAKER, bridge
from .config import settings
from .dispatch import dispatcher
from .hub import ROLES, TELLER_ID, Conflict, hub
from .session import CommandError

logging.basicConfig(level=logging.INFO)


def wire(h) -> None:
    """派單與通話都掛在同一個 hub 上（測試換 hub 時也呼叫這個）。"""
    dispatcher.hub = h
    calls.calls.hub = h
    h.offer_for = dispatcher.offer_for
    h.on_conference = calls.calls.invite_desk
    h.on_turn = calls.calls.customer_turn

    async def on_closed(code: str) -> None:
        await calls.calls.session_closed(code)  # 掛斷電話
        c = h.counters.get(code)
        if c and c.session:
            await archive_session(c.session.S)  # 封存錄音與逐字稿

    h.on_closed = on_closed


async def archive_session(S) -> None:
    """結案後封存（不擋住服務；失敗只記 log）。"""
    try:
        res = await asyncio.to_thread(recordings.archive, S.id, list(S.events))
        await asyncio.to_thread(repo.insert_event, "recording.archived", S.customer.get("id", ""), None, S.id, res)
        logging.getLogger("raozha.recordings").info(
            "archived %s: %d files, s3=%d", S.id, len(res["files"]), len(res["s3"])
        )
    except Exception:  # noqa: BLE001
        logging.getLogger("raozha.recordings").exception("archive failed for %s", S.id)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    wire(hub)
    task = asyncio.create_task(dispatcher.run())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="raozha-api", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(mobile.router)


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
        "patterns": {k: v[0] for k, v in R.PATTERNS.items()},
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
    channel: str = Field("counter", pattern="^(counter|phone)$")  # 臨櫃，或電話（網銀攔下後撥電勸阻）


@app.post("/api/counters/{code}/sessions", status_code=201)
async def start_session(code: str, body: StartIn) -> dict:
    try:
        return await hub.start(code, body.customer_id, body.txn.model_dump(), body.channel)
    except Conflict as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.get("/api/counters")
async def counters() -> list[dict]:
    """主管端：所有櫃台的狀態（固定 01–08）。"""
    return await hub.overview()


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


@app.websocket("/api/counters/{code}/call")
async def counter_call(ws: WebSocket, code: str) -> None:
    """行員端的系統內通話：送麥克風音訊、收客戶的聲音（16 kHz PCM16 二進位）；文字 {"type":"hangup"} 掛斷。"""
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        await ws.close(code=1008)
        return
    await ws.accept()
    await calls.calls.teller_ws(code, ws)


@app.get("/api/sessions/{session_id}/transcript")
def session_transcript(session_id: str, format: str = Query("json", pattern="^(json|txt)$")):
    """逐字稿匯出：每句的說話者、文字、聲音情緒、客戶情緒判斷（txt 版每句前面加情緒標記）。"""
    events = repo.load_session_events(session_id)
    if not events:
        raise HTTPException(404, "session not found")
    tr = recordings.transcript(events)
    if format == "txt":
        return Response(recordings.tagged_text(tr), media_type="text/plain; charset=utf-8")
    return tr


@app.websocket("/api/desk165/ws")
async def desk165(ws: WebSocket) -> None:
    """165 反詐騙專線的模擬席位（三方通話）：收邀請、接聽、說話、記下說明結果。只用於示範。"""
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        await ws.close(code=1008)
        return
    await ws.accept()
    await calls.calls.desk_ws(ws)


# ---------------------------------------------------------------- 服務之後的工作


@app.get("/api/transactions")
def transactions(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    """臨櫃交易的最後狀態（入帳／撤回／暫緩）。"""
    return repo.list_transactions(limit)


@app.get("/api/followups")
def followups(status: str | None = Query(None, pattern="^(open|done)$")) -> list[dict]:
    return repo.list_followups(status)


class FollowupDoneIn(BaseModel):
    result: str = Field(pattern="^(reached_safe|reached_concern|no_answer)$")
    note: str = Field("", max_length=500)


@app.post("/api/followups/{followup_id}/complete")
def complete_followup(followup_id: str, body: FollowupDoneIn) -> dict:
    f = repo.get_followup(followup_id)
    if not f:
        raise HTTPException(404, "followup not found")
    if f["status"] == "done":
        raise HTTPException(409, "already completed")
    repo.insert_event(
        "followup.completed",
        f["user_id"],
        TELLER_ID,
        f["session_id"],
        {"followup_id": followup_id, "result": body.result, "note": body.note.strip()},
    )
    return repo.get_followup(followup_id)


@app.get("/api/reports")
def reports(status: str | None = Query(None, pattern="^(draft|submitted)$")) -> list[dict]:
    return repo.list_reports(status)


class ReportSubmitIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


@app.post("/api/reports/{report_id}/submit")
def submit_report(report_id: str, body: ReportSubmitIn) -> dict:
    """主管確認後送出。目前只記錄「已送出」與最終內容；之後在這裡接 165／警政的通報管道。"""
    r = repo.get_report(report_id)
    if not r:
        raise HTTPException(404, "report not found")
    if r["status"] == "submitted":
        raise HTTPException(409, "already submitted")
    repo.insert_event(
        "report.submitted",
        r["user_id"],
        repo.SUPERVISOR_ID,
        r["session_id"],
        {"report_id": report_id, "text": body.text},
    )
    return repo.get_report(report_id)


@app.get("/api/notifications")
def notifications(limit: int = Query(50, ge=1, le=500)) -> list[dict]:
    """通知記錄（「模擬家人手機」頁讀這裡）。"""
    return repo.list_notifications(limit)


@app.get("/api/insights")
def insights() -> dict:
    """SOP 回饋：話術特徵與結果、AI 提議的採用率、開案率、交易結果。"""
    return repo.insights()


# ---------------------------------------------------------------- 電話端口（Twilio）


@app.post("/api/telephony/twilio/voice")
async def twilio_voice(request: Request) -> Response:
    """Twilio 來電 webhook：回 TwiML（串流雙方聲音＋轉接行員）。必須通過 Twilio 簽章驗證。"""
    params = dict(parse_qsl((await request.body()).decode(), keep_blank_values=True))
    q = f"?{request.url.query}" if request.url.query else ""
    url = settings.public_url.rstrip("/") + request.url.path + q
    if not telephony.valid_signature(url, params, request.headers.get("x-twilio-signature", "")):
        raise HTTPException(403, "bad signature")
    counter = request.query_params.get("counter") or settings.phone_counter
    return Response(telephony.twiml(counter), media_type="application/xml")


@app.websocket("/api/telephony/twilio/stream")
async def twilio_stream(ws: WebSocket) -> None:
    """Twilio Media Stream（8 kHz μ-law）。token 在 start 訊息的 customParameters 裡驗。"""
    await ws.accept()
    await telephony.media_stream(hub, ws)
