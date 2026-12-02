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
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import WebSocket
from websockets.asyncio.client import connect as _connect

from . import recordings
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


def _session_id(hub, code: str) -> str:
    c = hub.counters.get(code)
    return c.session.S.id if c and c.session else ""


class ASRUnavailable(Exception):
    pass


async def pump(
    hub,
    code: str,
    role: str,
    chunks: AsyncIterator[bytes],
    on_final: Callable[[dict], Awaitable[None]] | None = None,
    source: str = "mic",
    on_open: Callable[[], Awaitable[None]] | None = None,
    listen_only: bool = False,
) -> None:
    """16 kHz PCM16 音訊 → ASR → 暫定字幕／定稿發言。瀏覽器麥克風與電話共用。

    只有在可以錄音時（客戶已同意、錄音中、服務進行中）才轉送；其他時候丟掉。
    listen_only：AI 電話在同意錄音之前，只用來聽客戶回答「好／不要」——不存錄音、不進逐字稿，
    定稿只交給 on_final；一旦可以錄音就結束（改走一般路徑）。
    """
    try:
        asr = await _connect(f"{settings.asr_url}/ws/stream", open_timeout=5, max_size=None)
    except Exception as e:  # noqa: BLE001
        log.warning("ASR unreachable: %s", e)
        raise ASRUnavailable(str(e)) from e
    if on_open:
        await on_open()

    async def from_asr() -> None:
        async for raw in asr:
            m = json.loads(raw)
            if m.get("type") == "partial":
                if not listen_only:
                    await hub.live(code, role, m["text"])
            elif m.get("type") == "final":
                if listen_only:
                    if on_final:
                        await on_final(m)
                    continue
                await hub.live(code, role, "")
                try:
                    args = {"text": m["text"], "source": source}
                    if role == "customer" and isinstance(m.get("emotion"), dict):
                        args["emotion"] = m["emotion"]  # 聲音情緒（ASR 旁路），只用在客戶的話
                    await hub.command(code, role, "say", args)
                except CommandError as e:  # 例如剛好暫停錄音
                    log.info("drop final (%s): %s", e, m["text"])
                if on_final:
                    await on_final(m)
            elif m.get("type") == "closed":
                return

    reader = asyncio.create_task(from_asr())
    try:
        async for pcm in chunks:
            if listen_only:
                if can_record(hub, code):
                    break
                await asr.send(pcm)
                continue
            if can_record(hub, code):
                recordings.write(_session_id(hub, code), role, pcm)  # 同意錄音後才存（跟送 ASR 同一個條件）
                await asr.send(pcm)
                await hub.level(code, role, peak(pcm))
        await asr.send(json.dumps({"type": "end"}))
        await asyncio.wait_for(reader, timeout=10)
    except Exception as e:  # noqa: BLE001
        log.info("audio stream ended: %s", e)
    finally:
        reader.cancel()
        await asr.close()
        await hub.live(code, role, "")


async def bridge(hub, code: str, role: str, browser: WebSocket) -> None:
    """一條瀏覽器音訊連線（16 kHz PCM16 二進位；文字 {"type":"end"} 結束）。"""

    async def chunks() -> AsyncIterator[bytes]:
        while True:
            m = await browser.receive()
            if m["type"] == "websocket.disconnect":
                return
            if m.get("bytes") is not None:
                yield m["bytes"]
            elif m.get("text") and '"end"' in m["text"]:
                return

    async def on_final(m: dict) -> None:
        await browser.send_json({"type": "final", "text": m["text"], "latency_s": m.get("latency_s")})

    try:
        it = chunks()
        # 先確認 ASR 連得上，再告訴瀏覽器可以開始
        await pump(hub, code, role, _announce(browser, it), on_final)
    except ASRUnavailable:
        await browser.send_json({"type": "error", "msg": "語音辨識服務沒有連線"})


async def _announce(browser: WebSocket, it: AsyncIterator[bytes]) -> AsyncIterator[bytes]:
    await browser.send_json({"type": "ready"})
    async for x in it:
        yield x
