"""手機銀行（模擬）與跨通路接力：轉帳 → 暫停規則 → 待撥電話 → 電話服務（沿用櫃台的關懷流程）。

只有 users + events；狀態用 views 推導（db/migrations/0004_cross_channel.sql）。
設計：docs/50-architecture/bank-app.md、cross-channel.md
"""

from __future__ import annotations

import asyncio
import time
import uuid

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import BaseModel, Field

from . import hold_rules, repo
from . import rules as R
from .calls import calls
from .dispatch import dispatcher
from .hub import TELLER_ID, Conflict, hub

router = APIRouter()


# ---------------------------------------------------------------- 資料存取（同步，用 to_thread 呼叫）


def _one(sql: str, args: tuple) -> dict | None:
    with repo.pool().connection() as c:
        return c.execute(sql, args).fetchone()


def _all(sql: str, args: tuple = ()) -> list[dict]:
    with repo.pool().connection() as c:
        return c.execute(sql, args).fetchall()


def get_risk(customer_id: str) -> dict | None:
    return _one("select * from customer_risk where user_id = %s", (customer_id,))


def get_watch(payee_id: str | None) -> dict | None:
    return _one("select * from payee_watch where payee_id = %s", (payee_id,)) if payee_id else None


def _ev(type_: str, actor: str, **payload) -> dict:
    return {"type": type_, "actor": actor, "t": time.time(), "payload": payload}


def home(customer_id: str) -> dict | None:
    cust = repo.get_customer(customer_id)
    if not cust:
        return None
    sav = next((a for a in cust["accounts"] if a["type"] == "savings"), None)
    recent = _all(
        """select type, channel, occurred_at, (payload->>'amount')::numeric as amount, payload->>'direction' as direction,
                  payload->>'to_name' as to_name, payload->>'method' as method
           from events where user_id = %s and payload ? 'direction' order by occurred_at desc limit 12""",
        (customer_id,),
    )
    known = {
        r["counterparty_id"]
        for r in _all("select counterparty_id from first_transfers where user_id = %s", (customer_id,))
    }
    payees = [p for p in repo.payee_options(customer_id) if p["relation"] or p["id"] in known]
    pending = _all(
        "select * from mobile_transfers where user_id = %s and status = 'review' order by requested_at desc",
        (customer_id,),
    )
    return {
        "customer": {"id": cust["id"], "name": cust["name"], "age": cust["age"]},
        "account": sav,
        "recent": [{**r, "amount": float(r["amount"] or 0), "at": r["occurred_at"].isoformat()} for r in recent],
        "payees": payees,
        "pending": [_transfer_out(t) for t in pending],
    }


def lookup_payee(customer_id: str, account: str) -> dict | None:
    """輸入帳號找收款人（只找得到模擬資料裡有的帳戶）。"""
    acct = "".join(ch for ch in account if ch.isdigit())
    if len(acct) < 8:
        return None
    r = _one(
        """select u.id from users u, jsonb_array_elements(u.profile->'accounts') a
           where u.kind in ('counterparty', 'relative') and regexp_replace(a->>'no', '\\D', '', 'g') = %s limit 1""",
        (acct,),
    )
    if not r:
        return None
    return next((p for p in repo.payee_options(customer_id) if p["id"] == r["id"]), None)


# 示範用：列出幾個帳號讓 demo 時可以直接點選（只有模擬資料，完整帳號沒有遮罩）
DEMO_GROUPS = (
    ("alert", "警示帳戶", "收款帳戶已列警示"),
    ("suspicious", "疑似人頭", "短時間有多位客戶轉入"),
    ("normal", "一般個人", "沒有列管的個人帳戶"),
    ("business", "公司行號", "公司帳戶"),
)


def demo_accounts(per_group: int = 3) -> list[dict]:
    rows = _all(
        """select u.id, u.name, coalesce(u.profile->>'category', 'personal') as category,
                  coalesce(cs.status, 'normal') as status, u.profile->'accounts'->0->>'no' as account
           from users u left join counterparty_status cs on cs.user_id = u.id
           where u.kind = 'counterparty' and u.profile ? 'accounts' order by u.id"""
    )
    out = []
    for key, label, hint in DEMO_GROUPS:
        if key == "business":
            pick = [r for r in rows if r["category"] == "business"]
        else:
            pick = [r for r in rows if r["category"] != "business" and r["status"] == key]
        items = [{"name": r["name"], "account": r["account"]} for r in pick[:per_group] if r["account"]]
        if items:
            out.append({"key": key, "label": label, "hint": hint, "accounts": items})
    return out


def _transfer_out(t: dict) -> dict:
    msg = {
        "posted": "已轉出",
        "review": hold_rules.CUSTOMER_MESSAGE,
        "cancelled": "這筆轉帳已取消，錢還在您的帳戶裡。",
        "held": "這筆轉帳先暫停，跟家人討論後再決定也可以。",
        "pending": "處理中",
    }[t["status"]]
    return {
        "transfer_id": t["transfer_id"],
        "amount": float(t["amount"]),
        "payee_name": t["payee_name"],
        "status": t["status"],
        "message": msg,
        "requested_at": t["requested_at"].isoformat(),
    }


def get_transfer(customer_id: str, transfer_id: str) -> dict | None:
    t = _one("select * from mobile_transfers where user_id = %s and transfer_id = %s", (customer_id, transfer_id))
    return _transfer_out(t) if t else None


def submit_transfer(customer_id: str, payee_id: str, amount: float, memo: str, app: dict | None = None) -> dict:
    cust = repo.get_customer(customer_id)
    if not cust:
        raise LookupError("unknown customer")
    txn, _ = repo.assess(cust, {"type": "transfer", "amount": amount, "source": "savings", "payee_id": payee_id})
    payee = txn["payee"]
    pending = _one(
        "select count(*) as n from mobile_transfers where user_id = %s and status = 'review'", (customer_id,)
    )
    hits = hold_rules.evaluate(
        cust, txn, get_risk(customer_id), get_watch(payee_id), app, pending=(pending or {}).get("n", 0)
    )
    tid = f"MT-{uuid.uuid4().hex[:8]}"
    events = [
        _ev(
            "channel.transfer.requested",
            "customer",
            transfer_id=tid,
            amount=amount,
            payee_id=payee_id,
            payee_name=payee["name"],
            memo=memo,
            first=txn["first"],
            **({"app_signals": app} if app else {}),
        )
    ]
    if hits:
        events += [
            _ev("channel.transfer.held", "system", transfer_id=tid, rules=hits),
            _ev(
                "phone_task.created",
                "system",
                task_id=f"PT-{tid[3:]}",
                transfer_id=tid,
                rules=hits,
                context=_context(customer_id, hits),
                txn={"type": "transfer", "amount": amount, "source": "savings", "payee_id": payee_id},
                **({"app_signals": app} if app else {}),
            ),
        ]
    else:
        L = txn["ledger"]
        events.append(
            _ev(
                "transfer",
                "customer",
                account=L["savings"],
                amount=amount,
                direction="out",
                counterparty_id=payee_id,
                to_account=L["to_account"],
                to_name=payee["name"],
                purpose_stated=memo or None,
                ref=tid,
            )
        )
    repo.insert_events(tid, customer_id, TELLER_ID, events, "mobile")
    return get_transfer(customer_id, tid) or {}


def _context(customer_id: str, hits: list[dict]) -> str:
    parts = ["手機銀行轉帳暫停：" + "、".join(h["label"] for h in hits)]
    risk = get_risk(customer_id)
    if risk:
        labels = "、".join(R.PATTERNS[c][0] for c in risk["reasons"] or [] if c in R.PATTERNS) or "無對話特徵"
        parts.append(f"{risk['flagged_at']:%m/%d %H:%M} 臨櫃關懷（{risk['source_session']}）：{labels}")
    return "；".join(parts)


def list_phone_tasks(status: str | None) -> list[dict]:
    return _all(
        "select * from phone_tasks where (%s::text is null or status = %s) order by created_at desc",
        (status, status),
    )


def list_open_tasks() -> list[dict]:
    """還沒有人接的待撥電話（舊的在前），附上交易內容（派單通知要顯示金額）。"""
    return _all(
        """select t.*, e.payload->'txn' as txn, e.payload->'app_signals' as app_signals from phone_tasks t
           join events e on e.type = 'phone_task.created' and e.payload->>'task_id' = t.task_id
           where t.status = 'open' order by t.created_at"""
    )


def get_phone_task(task_id: str) -> dict | None:
    return _one(
        """select t.*, e.payload->'txn' as txn, e.payload->'app_signals' as app_signals from phone_tasks t
           join events e on e.type = 'phone_task.created' and e.payload->>'task_id' = t.task_id
           where t.task_id = %s""",
        (task_id,),
    )


# ---------------------------------------------------------------- 手機銀行 API（客戶端）


@router.get("/api/mobile/customers")
def mobile_customers() -> list[dict]:
    """模擬登入：選一位客戶（只有模擬資料）。"""
    return [{"id": c["id"], "name": c["name"], "age": c["age"]} for c in repo.list_customers("")]


@router.get("/api/mobile/demo-accounts")
def mobile_demo_accounts() -> list[dict]:
    """示範用帳號（只有模擬資料）：手機 demo 時不用自己記帳號。"""
    return demo_accounts()


@router.websocket("/api/mobile/{customer_id}/ws")
async def mobile_ws(ws: WebSocket, customer_id: str) -> None:
    """App 登入後一直開著：來電通知、接聽／掛斷、通話音訊（16 kHz PCM16 二進位）。"""
    await ws.accept()
    await calls.app_ws(customer_id, ws)


@router.get("/api/mobile/{customer_id}/home")
async def mobile_home(customer_id: str) -> dict:
    h = await asyncio.to_thread(home, customer_id)
    if not h:
        raise HTTPException(404, "customer not found")
    return h


@router.get("/api/mobile/{customer_id}/payees/lookup")
async def mobile_lookup(customer_id: str, account: str) -> dict:
    p = await asyncio.to_thread(lookup_payee, customer_id, account)
    if not p:
        raise HTTPException(404, "account not found")
    return p


class AppSignals(BaseModel):
    """手機銀行回報的操作訊號（C-12）：只有彙總後的特徵，不收原始觸控／打字紀錄或通話對象。"""

    on_call: bool = False
    pasted_account: bool = False
    confirm_ms: int = Field(0, ge=0, le=3_600_000)
    app_switches: int = Field(0, ge=0, le=100)
    amount_edits: int = Field(0, ge=0, le=100)


class TransferIn(BaseModel):
    payee_id: str
    amount: float = Field(gt=0, le=10_000_000)
    memo: str = Field("", max_length=40)
    signals: AppSignals | None = None


@router.post("/api/mobile/{customer_id}/transfers", status_code=201)
async def mobile_transfer(customer_id: str, body: TransferIn) -> dict:
    try:
        app = body.signals.model_dump() if body.signals else None
        return await asyncio.to_thread(submit_transfer, customer_id, body.payee_id, body.amount, body.memo.strip(), app)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/api/mobile/{customer_id}/transfers/{transfer_id}")
async def mobile_transfer_status(customer_id: str, transfer_id: str) -> dict:
    t = await asyncio.to_thread(get_transfer, customer_id, transfer_id)
    if not t:
        raise HTTPException(404, "transfer not found")
    return t


# ---------------------------------------------------------------- 待撥電話（主管／行員端）


@router.get("/api/phone-tasks")
async def phone_tasks(status: str | None = None) -> list[dict]:
    rows = await asyncio.to_thread(list_phone_tasks, status)
    return [{**r, "offered_to": dispatcher.offered_to(r["task_id"]) if r["status"] == "open" else []} for r in rows]


@router.get("/api/hold-rules")
def hold_rule_list() -> list[dict]:
    """暫停規則與依據（報告、管理頁用）。"""
    return [r.__dict__ for r in hold_rules.RULES.values()]


async def start_task(task_id: str, code: str) -> dict:
    """在櫃台 code 開電話服務（派單接受後呼叫），並讓客戶的手機響鈴。"""
    t = await asyncio.to_thread(get_phone_task, task_id)
    if not t:
        raise LookupError("task not found")
    if t["status"] != "open":
        raise Conflict("task already started")
    if calls.of_customer(t["user_id"]):  # 同一位客戶同時只能有一通電話
        raise Conflict("customer is already on a call")
    app = t.get("app_signals") or None
    handoff = {
        "ref": t["transfer_id"],
        "signals": [{"code": f"MOBILE_HOLD_{h['code']}", "label": f"手機銀行暫停：{h['label']}"} for h in t["rules"]]
        + [{"code": "MOBILE_APP", "label": f"手機銀行操作：{x}"} for x in hold_rules.app_signal_labels(app)],
        "patterns": hold_rules.app_patterns(app),
        "lookups": [{"name": "get_cross_channel_context", "args": f"transfer={t['transfer_id']}", "res": t["context"]}],
    }
    res = await hub.start(code, t["user_id"], t["txn"], "phone", handoff=handoff)
    await asyncio.to_thread(
        repo.insert_events,
        t["transfer_id"],
        t["user_id"],
        TELLER_ID,
        [_ev("phone_task.started", "teller", task_id=task_id, phone_session_id=res["session_id"], counter=code)],
        "phone",
    )
    await calls.ring(code, t["user_id"], res["session_id"], t["customer_name"])
    return res


class OfferIn(BaseModel):
    counter: str = Field(pattern="^[0-9A-Za-z]{2,12}$")


@router.post("/api/phone-tasks/{task_id}/accept", status_code=201)
async def accept_phone_task(task_id: str, body: OfferIn) -> dict:
    """櫃台接單（像叫車：通知同時送到所有閒置櫃台，先接先得）。"""
    try:
        async with dispatcher.lock:  # 兩個櫃台同時按接單：只有一個拿到
            res = await start_task(task_id, body.counter)
        await dispatcher.refresh()
        return res
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except Conflict as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


_bank = None


@router.post("/api/phone-tasks/{task_id}/ai", status_code=201)
async def ai_phone_task(task_id: str, body: OfferIn) -> dict:
    """第三層：交給 AI 語音 agent 打（掛在 body.counter 這個櫃台代號上，行員可以開同一個代號旁聽、看畫面）。"""
    global _bank
    from .config import settings
    from .voice_agent import VoiceAgent, VoiceBankAudio

    if _bank is None:
        _bank = VoiceBankAudio(settings.voicebank_dir)
    if not _bank.pcm:
        raise HTTPException(503, "voice bank not loaded")
    try:
        async with dispatcher.lock:
            res = await start_task(task_id, body.counter)
        await dispatcher.refresh()
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except Conflict as e:
        raise HTTPException(409, str(e)) from e
    call = calls.by_code[body.counter]
    call.agent = VoiceAgent(calls.hub or hub, calls, call, _bank)
    return {**res, "agent": True}


@router.post("/api/phone-tasks/{task_id}/skip")
async def skip_phone_task(task_id: str, body: OfferIn) -> dict:
    """這個櫃台先不接（只對自己隱藏，其他櫃台照樣看得到）。"""
    await dispatcher.skip(task_id, body.counter)
    return {"ok": True}


# ---------------------------------------------------------------- 跨通路風險標記


@router.get("/api/customers/{customer_id}/risk")
async def customer_risk(customer_id: str) -> dict:
    """其他通路查詢有效標記：只回等級、理由代碼、到期時間（不給逐字稿）。"""
    r = await asyncio.to_thread(get_risk, customer_id)
    if not r:
        return {"active": False}
    return {
        "active": True,
        "level": r["level"],
        "reasons": r["reasons"],
        "payee_id": r["payee_id"],
        "expires_at": r["expires_at"].isoformat(),
    }


class ClearIn(BaseModel):
    reason: str = Field(min_length=2, max_length=200)


@router.post("/api/customers/{customer_id}/risk/clear")
async def clear_risk(customer_id: str, body: ClearIn) -> dict:
    """主管解除標記（需要理由）。"""
    if not await asyncio.to_thread(get_risk, customer_id):
        raise HTTPException(404, "no active flag")
    await asyncio.to_thread(
        repo.insert_events,
        None,
        customer_id,
        TELLER_ID,
        [_ev("risk.cleared", "supervisor", reason=body.reason.strip())],
        "system",
    )
    return {"active": False}
