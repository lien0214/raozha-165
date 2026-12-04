"""櫃台（counter）：一個櫃台同時只有一個進行中的 session，行員、客戶、主管的 WebSocket 都掛在櫃台上。"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field

from fastapi import WebSocket
from raozha_agent import Agent
from raozha_common.observation import TurnContext

from . import notify, repo, rules
from .session import CommandError, Session, customer_view, replay, supervisor_view, teller_view

log = logging.getLogger("raozha.hub")
ROLES = ("teller", "customer", "supervisor")
TELLER_ID = "S0001"  # 示範：所有櫃台共用同一位模擬行員
COUNTERS = [f"{i:02d}" for i in range(1, 9)]  # 固定 8 個櫃台（其他代號仍可用，例如 e2e 測試）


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
    level_at: dict[str, float] = field(default_factory=dict)  # 音量廣播節流


class Hub:
    def __init__(self, agent: Agent | None = None) -> None:
        self.counters: dict[str, Counter] = {}
        self.background: set[asyncio.Task] = set()
        self.agent = agent or Agent.from_settings()
        self.offer_for = lambda code: None  # 派單（dispatch.py）掛上來
        self.on_closed = None  # 服務結案時呼叫（calls.py：掛斷電話）
        self.on_conference = None  # 行員邀 165 加入電話時呼叫（calls.py：通知 165 席位）
        self.on_turn = None  # 客戶說完一句時呼叫（calls.py：交給 AI 語音 agent）
        log.info("agent mode: %s", self.agent.mode)
        rules.CASE_INDEX = self.agent.cases  # 相似案例：有語料就用真實案例檢索
        rules.CONV_INDEX = self.agent.convs  # 對話 RAG：有 conv_turns 才有

    async def counter(self, code: str) -> Counter:
        c = self.counters.setdefault(code, Counter(code))
        if not c.loaded:
            async with c.lock:
                if not c.loaded:
                    events = await asyncio.to_thread(repo.load_open_session, code)
                    if events:
                        c.session = Session(replay(events), agent=self.agent)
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
        offer = self.offer_for(c.code) if c.sockets["teller"] else None
        for role, socks in c.sockets.items():
            msg = {
                "type": "state",
                "view": views[role],
                "toasts": toasts or [],
                "presence": self.presence(c),
                "live": c.live,
            }
            if role == "teller":
                msg["offer"] = offer  # 派單通知（待撥電話）
            for ws in list(socks):
                try:
                    await ws.send_json(msg)
                except Exception:  # noqa: BLE001 — 斷線的 socket 直接移除
                    socks.discard(ws)

    async def start(
        self, code: str, customer_id: str, txn_in: dict, channel: str = "counter", handoff: dict | None = None
    ) -> dict:
        """handoff：其他通路交過來的服務（手機銀行轉帳被暫停 → 電話），帶入 ref、訊號與查詢結果。"""
        c = await self.counter(code)
        async with c.lock:
            if c.session and c.session.S.phase != "closed":
                raise Conflict(f"counter {code} already has an open session {c.session.S.id}")
            customer = await asyncio.to_thread(repo.get_customer, customer_id)
            if not customer:
                raise ValueError("unknown customer")
            txn, lookups = await asyncio.to_thread(repo.assess, customer, txn_in)
            if handoff:
                txn["ref"] = handoff["ref"]
                txn["signals"] = handoff.get("signals", []) + txn["signals"]
                txn["patterns"] = txn["patterns"] + [x for x in handoff.get("patterns", []) if x not in txn["patterns"]]
                lookups = handoff.get("lookups", []) + lookups
            sid = f"SES-{code}-{uuid.uuid4().hex[:6]}"
            s = Session.start(sid, code, TELLER_ID, customer, txn, lookups, channel=channel, agent=self.agent)
            events, toasts = s.flush()
            await asyncio.to_thread(repo.insert_events, sid, customer_id, TELLER_ID, events, channel)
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
                await asyncio.to_thread(
                    repo.insert_events, s.S.id, s.S.customer["id"], s.S.teller_id, events, s.S.channel
                )
        await self.broadcast(c, toasts)
        if self.on_closed and any(e["type"] == "session.closed" for e in events):
            await self.on_closed(code)
        if self.on_conference and any(
            e["type"] == "call.started" and e["payload"].get("mode") == "conference" for e in events
        ):
            await self.on_conference(code)
        if self.on_turn:
            for e in events:
                if e["type"] == "transcript.finalized" and e["payload"].get("sp") == "C":
                    self._spawn(self.on_turn(code, e["payload"]["text"]))
        deep, s.deep = s.deep, []
        for ctx in deep:  # LLM 理解（不擋住櫃台流程；結果回來再套用）
            self._spawn(self._deep(code, s, ctx))
        jobs, s.phrase_jobs = s.phrase_jobs, []
        for ctx, goal, standard in jobs:  # LLM 改寫下一句提問
            self._spawn(self._phrase(code, s, ctx, goal, standard))
        for e in events:
            if e["type"] == "notification.queued":  # 真的送出（不擋住櫃台流程）
                self._spawn(self._notify(c, s.S.id, s.S.customer["id"], e["payload"]))

    def _spawn(self, coro) -> None:
        t = asyncio.create_task(coro)
        self.background.add(t)
        t.add_done_callback(self.background.discard)

    async def _phrase(self, code: str, s: Session, ctx: TurnContext, goal: str, standard: list[str]) -> None:
        text = await self.agent.phrase(ctx, goal, standard)
        c = await self.counter(code)
        if not text or c.session is not s:
            return
        try:
            await self.command(code, "system", "suggest", {"turn_id": ctx.turn.turn_id, "goal": goal, "text": text})
        except CommandError as e:
            log.info("drop suggestion: %s", e)

    async def _deep(self, code: str, s: Session, ctx: TurnContext) -> None:
        obs = await self.agent.deep(ctx)
        fallback = obs is None
        if fallback:
            if self.agent.mode == "shadow":
                return
            obs = self.agent.rules.analyze(ctx)  # LLM 失敗就退回規則（hybrid 也要送回，解除「等 LLM」）
        c = await self.counter(code)
        if c.session is not s:  # 服務已經換人了
            return
        try:
            await self.command(
                code, "system", "observe", {"observation": obs.model_dump(mode="json"), "fallback": fallback}
            )
        except CommandError as e:
            log.info("drop late observation %s: %s", ctx.turn.turn_id, e)

    async def _notify(self, c: Counter, session_id: str, customer_id: str, payload: dict) -> None:
        res = await notify.dispatch(session_id, customer_id, payload)
        ok = [r["channel"] for r in res if r["type"] == "notification.sent"]
        msg = f"已通知指定聯絡人（{'、'.join(ok)}）" if ok else "通知指定聯絡人失敗"
        await self.broadcast(c, [{"msg": msg, "code": "notification.sent"}])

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

    async def level(self, code: str, role: str, v: float) -> None:
        """麥克風音量（0–1）：只給行員端畫音量條，不寫入 events，每 150 ms 最多一次。"""
        c = self.counters.get(code)
        if not c:
            return
        now = time.monotonic()
        if now - c.level_at.get(role, 0.0) < 0.15:
            return
        c.level_at[role] = now
        for ws in list(c.sockets["teller"]):
            try:
                await ws.send_json({"type": "level", "role": role, "v": round(v, 3)})
            except Exception:  # noqa: BLE001
                c.sockets["teller"].discard(ws)

    async def overview(self) -> list[dict]:
        """主管端：8 個櫃台＋其他正在用的櫃台，各自的狀態。"""
        codes = COUNTERS + sorted(k for k, c in self.counters.items() if k not in COUNTERS and c.session)
        out = []
        for code in codes:
            c = await self.counter(code)
            S = c.session.S if c.session else None
            active = bool(S and S.phase != "closed")
            out.append(
                {
                    "code": code,
                    "active": active,
                    "phase": S.phase if active else "idle",
                    "customer": (S.customer.get("name"), S.customer.get("age")) if active else None,
                    "amount": S.txn.get("amount") if active else None,
                    "case_id": S.case_id if active else None,
                    "review": S.review if active else None,
                    "decision": S.decision if active else None,
                    "presence": self.presence(c),
                }
            )
        return out

    def presence(self, c: Counter) -> dict[str, int]:
        return {r: len(s) for r, s in c.sockets.items()}


hub = Hub()
