"""瀏覽器麥克風 → api → ASR 服務（apps/asr）的橋接。

- 只有在可以錄音時（客戶已同意、錄音中、服務進行中）才轉送音訊；其他時候丟掉。
- ASR 的暫定字幕只廣播到畫面（不寫入 events）；定稿當成一次發言（say，source=mic）。
"""

from __future__ import annotations

import array
import asyncio
import json
import logging
import sys

from fastapi import WebSocket
from websockets.asyncio.client import connect as _connect

from .config import settings
from .session import CommandError

log = logging.getLogger("raozha.asr")
SPEAKER = {"teller": "T", "customer": "C"}


def peak(pcm16: bytes) -> float:
    """PCM16LE 的峰值（0–1），給行員端畫音量條。"""
    a = array.array("h")
    a.frombytes(pcm16[: len(pcm16) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return max((abs(x) for x in a), default=0) / 32768


def can_record(hub, code: str) -> bool:
    c = hub.counters.get(code)
    S = c.session.S if c and c.session else None
    return bool(S and S.phase in ("listening", "sop") and S.recording)


async def bridge(hub, code: str, role: str, browser: WebSocket) -> None:
    """一條瀏覽器音訊連線對一條 ASR 連線。"""
    try:
        asr = await _connect(f"{settings.asr_url}/ws/stream", open_timeout=5, max_size=None)
    except Exception as e:  # noqa: BLE001
        log.warning("ASR unreachable: %s", e)
        await browser.send_json({"type": "error", "msg": "語音辨識服務沒有連線"})
        return
    await browser.send_json({"type": "ready"})

    async def from_asr() -> None:
        async for raw in asr:
            m = json.loads(raw)
            if m.get("type") == "partial":
                await hub.live(code, role, m["text"])
            elif m.get("type") == "final":
                await hub.live(code, role, "")
                try:
                    await hub.command(code, role, "say", {"text": m["text"], "source": "mic"})
                except CommandError as e:  # 例如剛好暫停錄音
                    log.info("drop final (%s): %s", e, m["text"])
                await browser.send_json({"type": "final", "text": m["text"], "latency_s": m.get("latency_s")})
            elif m.get("type") == "closed":
                return

    reader = asyncio.create_task(from_asr())
    try:
        while True:
            m = await browser.receive()
            if m["type"] == "websocket.disconnect":
                break
            if m.get("bytes") is not None:
                if can_record(hub, code):
                    await asr.send(m["bytes"])
                    await hub.level(code, role, peak(m["bytes"]))
            elif m.get("text") and '"end"' in m["text"]:
                break
        await asr.send(json.dumps({"type": "end"}))
        await asyncio.wait_for(reader, timeout=10)
    except Exception as e:  # noqa: BLE001
        log.info("audio bridge ended: %s", e)
    finally:
        reader.cancel()
        await asr.close()
        await hub.live(code, role, "")
