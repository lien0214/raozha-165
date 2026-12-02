"""系統內通話：行員瀏覽器 ↔ api ↔ 客戶手機 App（示範銀行）。雙方音訊都是 16 kHz mono PCM16LE。

- 櫃台接單 → ring()：客戶 App 的 /api/mobile/{cid}/ws 收到 {"type":"call","state":"ringing"}
- 客戶接聽 → 雙向轉送音訊；客戶同意錄音後才把雙方聲音送 ASR → 逐字稿（同一個電話服務 session）
- ASR 連不上或中途斷線：通話照常，每 3 秒重試；行員畫面的通話列會顯示逐字稿狀態
- 任一方掛斷、或電話服務結案 → 通話結束
- 165 三方通話（模擬席位 /desk165）：行員核准「邀 165 加入」→ 席位收到邀請 → 接聽後三方互通；
  三方時每一端聽到的是另外兩方混音（Mixer，每 20 ms 一包），165 專員的話也進逐字稿

狀態放在記憶體（api 重啟就斷線，客戶可以再由行員重撥；先求流程打通）。
"""

from __future__ import annotations

import array
import asyncio
import json
import logging
import sys
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from .asr import ASRUnavailable, can_record, pump

log = logging.getLogger("raozha.calls")
RETRY_S = 3.0
RECONNECT_S = 20.0  # 接聽中的 App 斷線：等這麼久讓它重連（網路斷一下不該直接掛斷，E-35）
# 逐字稿狀態（給行員畫面）：off 未接通／consent 等客戶同意錄音／connecting／on 記錄中／down ASR 離線（重試中）
ASR_RANK = {"on": 4, "connecting": 3, "down": 2, "consent": 1, "off": 0}


@dataclass
class Call:
    code: str
    customer_id: str
    session_id: str
    customer_name: str
    state: str = "ringing"  # ringing → connected → ended
    app: WebSocket | None = None  # 接聽的那台手機
    since: float = field(default_factory=time.time)
    ended_by: str | None = None
    queues: dict[str, asyncio.Queue] = field(default_factory=dict)
    tasks: list[asyncio.Task] = field(default_factory=list)
    asr_role: dict[str, str] = field(default_factory=dict)  # role → 逐字稿狀態
    reconnecting: bool = False  # App 斷線、等重連中
    desk: str = "none"  # 165 席位：none → inviting → joined → left
    desk_ws: WebSocket | None = None
    mixers: dict[str, Mixer] = field(default_factory=dict)  # 三方時：收聽的一方 → 混音器
    agent: Any = None  # 第三層：AI 語音 agent 扮演行員那一端（voice_agent.VoiceAgent）

    @property
    def asr(self) -> str:
        if self.state != "connected" or not self.asr_role:
            return "off"
        return max(self.asr_role.values(), key=lambda x: ASR_RANK[x])

    def info(self) -> dict:
        return {
            "type": "call",
            "state": self.state,
            "counter": self.code,
            "session_id": self.session_id,
            "customer_name": self.customer_name,
            "since": self.since,
            "ended_by": self.ended_by,
            "asr": self.asr,
            "desk": self.desk,
            "reconnecting": self.reconnecting,
        }


FRAME = 640  # 20 ms @ 16 kHz PCM16
MAX_BUF = 16000  # 0.5 s：再多就丟掉舊的（不要越聊越延遲）


class Mixer:
    """三方通話：把另外兩方的聲音混成一路（每 20 ms 一包）送給這一方。"""

    def __init__(self, send) -> None:
        self.send = send
        self.buf: dict[str, bytearray] = {}
        self.task = asyncio.create_task(self._run())

    def push(self, src: str, pcm: bytes) -> None:
        b = self.buf.setdefault(src, bytearray())
        b.extend(pcm)
        if len(b) > MAX_BUF:
            del b[: len(b) - MAX_BUF // 2]

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        nxt = loop.time()
        while True:
            nxt += 0.02
            now = loop.time()
            if nxt < now - 0.2:  # 落後太多就重新對齊
                nxt = now
            await asyncio.sleep(max(0.0, nxt - now))
            parts = [b for b in self.buf.values() if b]
            if not parts:
                continue
            out = array.array("h", bytes(FRAME))
            for b in parts:
                take = bytes(b[:FRAME])
                del b[:FRAME]
                a = array.array("h")
                a.frombytes(take[: len(take) // 2 * 2])
                if sys.byteorder == "big":
                    a.byteswap()
                for i, v in enumerate(a):
                    out[i] = max(-32768, min(32767, out[i] + v))
            if sys.byteorder == "big":
                out.byteswap()
            try:
                await self.send(out.tobytes())
            except Exception as e:  # noqa: BLE001
                log.debug("mixer send failed: %s", e)

    def stop(self) -> None:
        self.task.cancel()


class Calls:
    def __init__(self) -> None:
        self.hub = None  # main 啟動時設定
        self.by_code: dict[str, Call] = {}
        self.apps: dict[str, set[WebSocket]] = {}  # 客戶 → 開著 App 的手機
        self.tellers: dict[str, set[WebSocket]] = {}  # 櫃台 → 行員端通話連線
        self.desks: set[WebSocket] = set()  # 165 模擬席位

    # ------------------------------------------------------------ 查詢

    def of_customer(self, customer_id: str) -> Call | None:
        return next(
            (c for c in self.by_code.values() if c.customer_id == customer_id and c.state != "ended"),
            None,
        )

    # ------------------------------------------------------------ 響鈴、接聽、掛斷

    async def ring(self, code: str, customer_id: str, session_id: str, customer_name: str) -> Call:
        old = self.by_code.get(code)
        if old and old.state != "ended":
            await self.end(old, "system")
        call = Call(code, customer_id, session_id, customer_name)
        self.by_code[code] = call
        log.info("ring %s on counter %s", customer_id, code)
        await self._status(call)
        return call

    async def answer(self, call: Call, ws: WebSocket) -> None:
        if call.state != "ringing":
            return
        call.state, call.app, call.since = "connected", ws, time.time()
        for role in ("teller", "customer"):
            q: asyncio.Queue = asyncio.Queue(maxsize=200)
            call.queues[role] = q
            call.tasks.append(asyncio.create_task(self._asr(call, role, q)))
        await self._status(call)
        if call.agent:  # AI 電話：客戶一接聽就開場
            call.tasks.append(asyncio.create_task(call.agent.start()))

    async def inject(self, call: Call, pcm: bytes) -> None:
        """AI 說話：音訊直接送給客戶（行員畫面也聽得到），不進行員那一路的 ASR（逐字稿由 agent 自己記）。"""
        targets = ([call.app] if call.app else []) + list(self.tellers.get(call.code, ()))
        for t in targets:
            try:
                await t.send_bytes(pcm)
            except Exception as e:  # noqa: BLE001
                log.debug("inject failed: %s", e)

    async def customer_turn(self, code: str, text: str) -> None:
        """客戶說完一句（已進 session）：交給 AI agent 決定下一句。"""
        call = self.by_code.get(code)
        if call and call.agent and call.state == "connected":
            await call.agent.customer_turn(text)

    async def end(self, call: Call, by: str) -> None:
        if call.state == "ended":
            return
        call.state, call.ended_by = "ended", by
        for q in call.queues.values():
            _put(q, None)
        self._stop_mix(call)
        if call.desk in ("inviting", "joined"):
            call.desk, call.desk_ws = "left", None
        await self._status(call)
        await self._desk_status()
        if self.hub:
            msg = {"customer": "客戶掛斷了", "teller": "已掛斷", "system": "通話已結束"}.get(by, "通話已結束")
            await self.hub.broadcast(await self.hub.counter(call.code), [{"msg": msg, "code": "call.ended"}])

    async def session_closed(self, code: str) -> None:
        """電話服務結案 → 掛斷。"""
        call = self.by_code.get(code)
        if call:
            await self.end(call, "system")

    # ------------------------------------------------------------ 連線

    async def app_ws(self, customer_id: str, ws: WebSocket) -> None:
        """客戶 App：文字 {"type":"answer"|"hangup"}；二進位 = 麥克風音訊。"""
        socks = self.apps.setdefault(customer_id, set())
        socks.add(ws)
        call = self.of_customer(customer_id)
        if call and call.reconnecting and call.state == "connected":  # 斷線的手機重連回來：接回原本的通話
            call.app, call.reconnecting = ws, False
            await self._status(call)
        await _send(ws, call.info() if call else {"type": "call", "state": "none"})
        try:
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    return
                call = self.of_customer(customer_id)
                if m.get("bytes") is not None:
                    if call and call.state == "connected" and call.app is ws:
                        await self._relay(call, "customer", m["bytes"])
                elif m.get("text"):
                    kind = _kind(m["text"])
                    if call and kind == "answer":
                        await self.answer(call, ws)
                    elif call and kind in ("hangup", "decline"):
                        await self.end(call, "customer")
        finally:
            socks.discard(ws)
            call = self.of_customer(customer_id)
            if call and call.app is ws and call.state == "connected":  # 接聽中的手機斷線：先等重連
                call.app, call.reconnecting = None, True
                await self._status(call)
                asyncio.create_task(self._give_up(call))

    async def _give_up(self, call: Call) -> None:
        await asyncio.sleep(RECONNECT_S)
        if call.reconnecting and call.state == "connected":
            call.reconnecting = False
            await self.end(call, "customer")

    async def teller_ws(self, code: str, ws: WebSocket) -> None:
        """行員端：文字 {"type":"hangup"}；二進位 = 麥克風音訊；收到的二進位 = 客戶的聲音。"""
        socks = self.tellers.setdefault(code, set())
        socks.add(ws)
        call = self.by_code.get(code)
        await _send(ws, call.info() if call else {"type": "call", "state": "none"})
        try:
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    return
                call = self.by_code.get(code)
                if not call:
                    continue
                if m.get("bytes") is not None:
                    if call.state == "connected":
                        await self._relay(call, "teller", m["bytes"])
                elif m.get("text") and _kind(m["text"]) == "hangup":
                    await self.end(call, "teller")
                elif m.get("text") and _kind(m["text"]) == "redial" and call.state == "ended":
                    await self.redial(code)
        finally:
            socks.discard(ws)  # 行員重新整理頁面不掛斷

    # ------------------------------------------------------------ 165 三方通話（模擬席位）

    async def redial(self, code: str) -> bool:
        """客戶拒接、掛斷或斷線後重撥（服務還沒結案才行；E-33、E-36、E-37）。"""
        call = self.by_code.get(code)
        c = self.hub.counters.get(code) if self.hub else None
        S = c.session.S if c and c.session else None
        if not call or call.state != "ended" or not S or S.phase == "closed" or S.id != call.session_id:
            return False
        await self.ring(code, call.customer_id, call.session_id, call.customer_name)
        return True

    async def invite_desk(self, code: str) -> None:
        """行員核准「邀 165 加入」：通知所有 165 席位。客戶不在通話中就告訴行員（E-50）。"""
        call = self.by_code.get(code)
        if not call or call.state != "connected":
            if self.hub:
                await self.hub.broadcast(
                    await self.hub.counter(code),
                    [
                        {
                            "msg": "客戶目前不在通話中，165 無法加入：請先重撥，或按「165 沒接通」取消",
                            "code": "desk.unavailable",
                        }
                    ],
                )
            return
        if call.desk == "joined":
            return
        call.desk = "inviting"
        await self._status(call)
        await self._desk_status()

    async def desk_ws(self, ws: WebSocket) -> None:
        """165 席位：文字 {"type":"join"|"leave"|"result", counter, result}；二進位 = 專員的麥克風。"""
        self.desks.add(ws)
        await self._desk_status([ws])
        try:
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    return
                mine = next((c for c in self.by_code.values() if c.desk_ws is ws and c.state == "connected"), None)
                if m.get("bytes") is not None:
                    if mine:
                        await self._relay(mine, "desk", m["bytes"])
                    continue
                msg = _json(m.get("text") or "")
                kind, code = msg.get("type"), str(msg.get("counter") or "")
                call = self.by_code.get(code)
                if kind == "join" and call and call.state == "connected" and call.desk == "inviting" and not mine:
                    await self._join_desk(call, ws)
                elif kind == "leave" and mine:
                    await self._leave_desk(mine)
                elif kind == "result" and call and self.hub:
                    try:
                        await self.hub.command(code, "desk", "call_result", {"result": msg.get("result")})
                    except Exception as e:  # noqa: BLE001 — 例如已經記過結果
                        await _send(ws, {"type": "error", "msg": str(e)})
        finally:
            self.desks.discard(ws)
            for c in self.by_code.values():
                if c.desk_ws is ws:
                    await self._leave_desk(c)

    async def _join_desk(self, call: Call, ws: WebSocket) -> None:
        call.desk, call.desk_ws = "joined", ws

        async def to_teller(pcm: bytes) -> None:
            for t in list(self.tellers.get(call.code, ())):
                await t.send_bytes(pcm)

        async def to_app(pcm: bytes) -> None:
            if call.app:
                await call.app.send_bytes(pcm)

        async def to_desk(pcm: bytes) -> None:
            if call.desk_ws:
                await call.desk_ws.send_bytes(pcm)

        call.mixers = {"teller": Mixer(to_teller), "customer": Mixer(to_app), "desk": Mixer(to_desk)}
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        call.queues["desk"] = q
        call.tasks.append(asyncio.create_task(self._asr(call, "desk", q)))
        await self._status(call)
        await self._desk_status()

    async def _leave_desk(self, call: Call) -> None:
        if call.desk != "joined":
            return
        call.desk, call.desk_ws = "left", None
        self._stop_mix(call)
        q = call.queues.pop("desk", None)
        if q:
            _put(q, None)
        call.asr_role.pop("desk", None)
        await self._status(call)
        await self._desk_status()

    def _stop_mix(self, call: Call) -> None:
        for mx in call.mixers.values():
            mx.stop()
        call.mixers = {}

    async def _desk_status(self, only: list[WebSocket] | None = None) -> None:
        """席位畫面：等待中的邀請＋正在通話的那一通（含案件摘要）。"""
        items = []
        for c in self.by_code.values():
            if c.desk not in ("inviting", "joined") or c.state != "connected":
                continue
            items.append({**c.info(), "brief": self._brief(c.code)})
        msg = {"type": "desk", "calls": items}
        for ws in list(only or self.desks):
            mine = next((c.code for c in self.by_code.values() if c.desk_ws is ws and c.desk == "joined"), None)
            await _send(ws, {**msg, "joined": mine})

    def _brief(self, code: str) -> dict:
        from .session import doubts, money, summary

        c = self.hub.counters.get(code) if self.hub else None
        S = c.session.S if c and c.session else None
        if not S:
            return {}
        return {
            "summary": summary(S),
            "amount": money(S.txn.get("amount", 0)),
            "doubts": doubts(S),
            "customer": f"{S.customer.get('name', '')[:1]}○○，{S.customer.get('age', '')} 歲",
            "call_result": S.call_result,
        }

    # ------------------------------------------------------------ 內部

    async def _relay(self, call: Call, role: str, pcm: bytes) -> None:
        if call.mixers:  # 三方：交給另外兩方的混音器
            for who, mx in call.mixers.items():
                if who != role:
                    mx.push(role, pcm)
            q = call.queues.get(role)
            if q:
                _put(q, pcm)
            return
        if role == "customer":
            targets = list(self.tellers.get(call.code, ()))
        else:
            targets = [call.app] if call.app else []
        for t in targets:
            try:
                await t.send_bytes(pcm)
            except Exception as e:  # noqa: BLE001 — 斷線的那端由它自己的迴圈收尾
                log.debug("relay failed: %s", e)
        if role == "customer" and call.agent:
            call.agent.heard_audio(pcm)  # 有人在講話：AI 的沉默提醒重新計時
        q = call.queues.get(role)
        if q and not (
            role == "customer" and call.agent and call.agent.speaking
        ):  # AI 說話時不收（避免回音被當成客戶說話）
            _put(q, pcm)

    async def _asr(self, call: Call, role: str, q: asyncio.Queue) -> None:
        """一個說話者的逐字稿：等可以錄音才連 ASR；連不上或斷線就重試，通話結束（佇列收到 None）才停。"""
        warned = False

        async def chunks() -> AsyncIterator[bytes]:
            while (x := await q.get()) is not None:
                yield x
            done.set()

        done = asyncio.Event()
        while not done.is_set() and call.state == "connected":
            if not can_record(self.hub, call.code):
                await self._asr_state(call, role, "consent")
                agent = call.agent
                if role == "customer" and agent and agent.plan.awaiting == "consent":
                    # AI 電話：同意之前只聽「好／不要」（不存、不進逐字稿）
                    async def heard(m: dict, agent=agent) -> None:
                        await agent.heard_before_consent(m.get("text", ""))

                    try:
                        await pump(self.hub, call.code, role, chunks(), on_final=heard, listen_only=True)
                    except ASRUnavailable:
                        if await _drain(q, RETRY_S):
                            return
                    continue
                if await _drain(q, RETRY_S / 6):
                    return
                continue
            await self._asr_state(call, role, "connecting")
            try:
                await pump(
                    self.hub,
                    call.code,
                    role,
                    chunks(),
                    source="phone",
                    on_open=lambda: self._asr_state(call, role, "on"),
                )
            except ASRUnavailable:
                await self._asr_state(call, role, "down")
                if not warned and role == "customer" and self.hub:
                    warned = True
                    c = await self.hub.counter(call.code)
                    await self.hub.broadcast(c, [{"msg": "語音辨識沒有連線：通話照常，會自動重試", "code": "asr.down"}])
                if await _drain(q, RETRY_S):
                    return
                continue
            if not done.is_set():  # ASR 中途斷線 → 重連
                await self._asr_state(call, role, "down")
                if await _drain(q, 1.0):
                    return

    async def _asr_state(self, call: Call, role: str, st: str) -> None:
        before = call.asr
        call.asr_role[role] = st
        if call.asr != before:
            await self._status(call)

    async def _status(self, call: Call) -> None:
        msg = call.info()
        for ws in list(self.apps.get(call.customer_id, ())):
            await _send(ws, msg)
        for ws in list(self.tellers.get(call.code, ())):
            await _send(ws, msg)
        if call.desk_ws:
            await _send(call.desk_ws, msg)


def _put(q: asyncio.Queue, x) -> None:
    try:
        q.put_nowait(x)
    except asyncio.QueueFull:  # ASR 跟不上就丟掉舊的，不要卡住通話
        try:
            q.get_nowait()
            q.put_nowait(x)
        except (asyncio.QueueEmpty, asyncio.QueueFull):
            pass


async def _drain(q: asyncio.Queue, secs: float) -> bool:
    """等 secs 秒，期間把音訊丟掉（還不能錄或 ASR 不在）。收到 None（通話結束）回傳 True。"""
    loop = asyncio.get_running_loop()
    end = loop.time() + secs
    while (left := end - loop.time()) > 0:
        try:
            x = await asyncio.wait_for(q.get(), timeout=left)
        except TimeoutError:
            return False
        if x is None:
            return True
    return False


def _json(text: str) -> dict:
    try:
        m = json.loads(text)
    except ValueError:
        return {}
    return m if isinstance(m, dict) else {}


def _kind(text: str) -> str | None:
    return _json(text).get("type")


async def _send(ws: WebSocket, msg: dict) -> None:
    try:
        await ws.send_json(msg)
    except Exception as e:  # noqa: BLE001
        log.debug("send failed: %s", e)


calls = Calls()
