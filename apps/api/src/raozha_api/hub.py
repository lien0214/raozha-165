"""櫃台（counter）：一個櫃台同時只有一個進行中的 session，行員、客戶、主管的 WebSocket 都掛在櫃台上。"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

from fastapi import WebSocket

from . import repo
from .session import CommandError, Session, customer_view, replay, supervisor_view, teller_view

log = logging.getLogger("raozha.hub")
ROLES = ("teller", "customer", "supervisor")
TELLER_ID = "S0001"  # 示範：櫃台 03 的行員


class Conflict(Exception):
    pass


@dataclass
class Counter:
    code: str
    session: Session | None = None
    loaded: bool = False
    sockets: dict[str, set[WebSocket]] = field(default_factory=lambda: {r: set() for r in ROLES})
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    live: dict[str, str] = field(default_factory=dict)  # 暫定字幕（不寫入 events）


class Hub:
    def __init__(self) -> None:
        self.counters: dict[str, Counter] = {}

    async def counter(self, code: str) -> Counter:
        c = self.counters.setdefault(code, Counter(code))
        if not c.loaded:
            async with c.lock:
                if not c.loaded:
                    events = await asyncio.to_thread(repo.load_open_session, code)
                    if events:
                        c.session = Session(replay(events))
                        log.info("restored session %s on counter %s (%d events)", c.session.S.id, code, len(events))
                    c.loaded = True
        return c

    def views(self, c: Counter) -> dict[str, dict]:
        S = c.session.S if c.session else None
        return {
            "teller": teller_view(S) if S else {"phase": "none"},
            "customer": customer_view(S),
            "supervisor": supervisor_view(S),
        }

    async def broadcast(self, c: Counter, toasts: list[dict] | None = None) -> None:
        views = self.views(c)
        for role, socks in c.sockets.items():
            msg = {
                "type": "state",
                "view": views[role],
                "toasts": toasts or [],
                "presence": self.presence(c),
                "live": c.live,
            }
            for ws in list(socks):
                try:
                    await ws.send_json(msg)
                except Exception:  # noqa: BLE001 — 斷線的 socket 直接移除
                    socks.discard(ws)

    async def start(self, code: str, customer_id: str, txn_in: dict) -> dict:
        c = await self.counter(code)
        async with c.lock:
            if c.session and c.session.S.phase != "closed":
                raise Conflict(f"counter {code} already has an open session {c.session.S.id}")
            customer = await asyncio.to_thread(repo.get_customer, customer_id)
            if not customer:
                raise ValueError("unknown customer")
            txn, lookups = await asyncio.to_thread(repo.assess, customer, txn_in)
            sid = f"SES-{code}-{uuid.uuid4().hex[:6]}"
            s = Session.start(sid, code, TELLER_ID, customer, txn, lookups)
            events, toasts = s.flush()
            await asyncio.to_thread(repo.insert_events, sid, customer_id, TELLER_ID, events)
            c.session = s
        await self.broadcast(c, toasts)
        return {"session_id": sid}

    async def command(self, code: str, role: str, name: str, args: dict) -> None:
        c = await self.counter(code)
        async with c.lock:
            if not c.session:
                raise CommandError("no session")
            s = c.session
            try:
                s.command(role, name, args)
            except CommandError:
                s.flush()
                raise
            except TypeError as e:  # 參數不對
                s.flush()
                raise CommandError(str(e)) from e
            events, toasts = s.flush()
            if events:
                await asyncio.to_thread(repo.insert_events, s.S.id, s.S.customer["id"], s.S.teller_id, events)
        await self.broadcast(c, toasts)

    async def join(self, code: str, role: str, ws: WebSocket) -> Counter:
        c = await self.counter(code)
        c.sockets[role].add(ws)
        await self.broadcast(c)  # 讓其他人知道誰上線了
        return c

    async def leave(self, c: Counter, role: str, ws: WebSocket) -> None:
        c.sockets[role].discard(ws)
        await self.broadcast(c)

    async def live(self, code: str, role: str, text: str) -> None:
        c = await self.counter(code)
        if (c.live.get(role) or "") == text:
            return
        c.live = {**c.live, role: text}
        await self.broadcast(c)

    def presence(self, c: Counter) -> dict[str, int]:
        return {r: len(s) for r, s in c.sockets.items()}


hub = Hub()
