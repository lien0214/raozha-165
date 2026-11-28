"""通知指定聯絡人：session 產生 notification.queued，這裡負責真的送出並記錄結果。

管道：
  inbox  一定會送：寫一筆 notification.sent，「模擬家人手機」頁（/family）就看得到。demo 時用另一支手機開。
  line   有設定 RAOZHA_LINE_CHANNEL_TOKEN 與 RAOZHA_LINE_TO 時，用 LINE Messaging API 推播。
         模擬資料裡沒有真的家人帳號，所以 demo 時推給設定好的那一位（例如組員的 LINE）。
結果一律寫成 events（notification.sent / notification.failed），失敗不影響臨櫃流程。
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.request

from . import repo
from .config import settings

log = logging.getLogger("raozha.notify")
LINE_PUSH = "https://api.line.me/v2/bot/message/push"


def channels() -> list[str]:
    return ["inbox"] + (["line"] if settings.line_channel_token and settings.line_to else [])


def _line_push(text: str) -> None:
    body = json.dumps({"to": settings.line_to, "messages": [{"type": "text", "text": text[:4900]}]}).encode()
    req = urllib.request.Request(
        LINE_PUSH,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.line_channel_token}"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 — 固定的 https 網址
        if r.status >= 300:
            raise RuntimeError(f"LINE {r.status}")


SENDERS = {"inbox": lambda text: None, "line": _line_push}


async def dispatch(session_id: str, customer_id: str, payload: dict) -> list[dict]:
    out = []
    for ch in channels():
        try:
            await asyncio.to_thread(SENDERS[ch], payload["text"])
            res = {"notification_id": payload["notification_id"], "channel": ch}
            kind = "notification.sent"
        except Exception as e:  # noqa: BLE001 — 送不出去就記錄，不要讓服務中斷
            log.warning("notify via %s failed: %s", ch, e)
            res = {"notification_id": payload["notification_id"], "channel": ch, "error": str(e)[:200]}
            kind = "notification.failed"
        await asyncio.to_thread(repo.insert_event, kind, customer_id, None, session_id, res)
        out.append({"type": kind, **res})
    return out
