"""派單：待撥電話通知閒置的櫃台（像叫車：通知同時送到所有閒置櫃台，先接先得；略過只對自己隱藏）。

先求流程打通：狀態放在記憶體，每 2 秒從 phone_tasks view 重新整理。
之後換成正式的排隊服務（queueing service）時，只要換掉這個 module。
"""

from __future__ import annotations

import asyncio
import logging

log = logging.getLogger("raozha.dispatch")
TICK_S = 2.0


class Dispatcher:
    def __init__(self) -> None:
        self.hub = None  # main 啟動時設定（測試會換成新的 Hub）
        self.open: list[dict] = []  # 待撥電話（舊的在前）
        self.skipped: dict[str, set[str]] = {}  # task_id → 略過的櫃台
        self.sent: dict[str, str | None] = {}  # 櫃台 → 上次通知的 task_id
        self.lock = asyncio.Lock()

    # ------------------------------------------------------------ 查詢（給 hub 廣播、管理頁用）

    def idle(self, code: str) -> bool:
        """有行員在線上、而且沒有進行中的服務。"""
        c = self.hub.counters.get(code) if self.hub else None
        if not c or not c.sockets["teller"]:
            return False
        return not (c.session and c.session.S.phase != "closed")

    def offer_for(self, code: str) -> dict | None:
        if not self.idle(code):
            return None
        from .calls import calls  # 避免循環 import

        for t in self.open:
            if calls.of_customer(t["user_id"]):  # 這位客戶正在跟別的櫃台通話：等那通結束再派
                continue
            if code not in self.skipped.get(t["task_id"], set()):
                return {
                    "task_id": t["task_id"],
                    "customer_name": t["customer_name"],
                    "phone": t["phone"],
                    "amount": (t.get("txn") or {}).get("amount"),
                    "rules": [r["label"] for r in t["rules"] or []],
                    "created_at": t["created_at"].isoformat(),
                }
        return None

    def offered_to(self, task_id: str) -> list[str]:
        if not self.hub:
            return []
        return sorted(code for code in self.hub.counters if (o := self.offer_for(code)) and o["task_id"] == task_id)

    # ------------------------------------------------------------ 動作

    async def skip(self, task_id: str, code: str) -> None:
        self.skipped.setdefault(task_id, set()).add(code)
        await self.push()

    async def refresh(self) -> None:
        from .mobile import list_open_tasks  # 避免循環 import

        self.open = await asyncio.to_thread(list_open_tasks)
        ids = {t["task_id"] for t in self.open}
        self.skipped = {k: v for k, v in self.skipped.items() if k in ids}
        await self.push()

    async def push(self) -> None:
        """通知內容有變的櫃台才重送畫面。"""
        if not self.hub:
            return
        for code, c in list(self.hub.counters.items()):
            o = self.offer_for(code)
            tid = o["task_id"] if o else None
            if self.sent.get(code) != tid:
                self.sent[code] = tid
                await self.hub.broadcast(c)

    async def run(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception as e:  # noqa: BLE001 — 資料庫暫時連不上就下一輪再試
                log.warning("dispatch refresh failed: %s", e)
            await asyncio.sleep(TICK_S)


dispatcher = Dispatcher()
