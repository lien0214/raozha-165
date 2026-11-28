"""電話端口（Twilio Programmable Voice + Media Streams）。

情境：網銀交易被攔下，客戶打銀行專線（或行員回撥）。Twilio 把通話接到行員的電話，同時把雙方的聲音
即時串流給我們（<Start><Stream track="both_tracks">）：
  inbound  = 打進來的人（客戶）  → role customer
  outbound = 被接通的人（行員）  → role teller
兩條音訊各自走 asr.pump()，跟臨櫃的瀏覽器麥克風完全一樣：逐字稿、規則判斷、事件都共用。

音訊格式：Twilio 送 8 kHz μ-law（G.711），每 20 ms 一包（base64）。這裡解成 PCM16、補到 16 kHz，
每 100 ms 一包送進 ASR。電話音質對辨識的影響見 eval/asr/2026-11-29-telephony。

安全：
  - /voice webhook 驗 Twilio 簽章（X-Twilio-Signature，需設定 RAOZHA_TWILIO_AUTH_TOKEN）
  - /stream WebSocket 需要我們自己發的 token（放在 TwiML 的 <Parameter>，不出現在網址上）
  - 只有服務中、客戶已同意錄音時才會轉送音訊（asr.can_record）
"""

from __future__ import annotations

import array
import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
import sys
from collections.abc import AsyncIterator
from xml.sax.saxutils import escape, quoteattr

from fastapi import WebSocket, WebSocketDisconnect

from . import asr
from .config import settings

log = logging.getLogger("raozha.telephony")
TRACK_ROLE = {"inbound": "customer", "outbound": "teller"}
FRAMES_PER_CHUNK = 5  # 5 × 20 ms = 100 ms，跟瀏覽器一樣


# ---------------------------------------------------------------- G.711 μ-law → PCM16 16 kHz


def _ulaw(b: int) -> int:
    b = ~b & 0xFF
    sign, exp, mant = b & 0x80, (b >> 4) & 0x07, b & 0x0F
    x = (((mant << 3) + 0x84) << exp) - 0x84
    return -x if sign else x


ULAW = [_ulaw(i) for i in range(256)]


def ulaw_to_pcm16k(data: bytes, prev: int = 0) -> tuple[bytes, int]:
    """μ-law 8 kHz → PCM16LE 16 kHz（線性內插補樣本）。回傳 (pcm, 最後一個樣本) 讓下一包接得上。"""
    out = array.array("h")
    for b in data:
        x = ULAW[b]
        out.append((prev + x) // 2)
        out.append(x)
        prev = x
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes(), prev


# ---------------------------------------------------------------- Twilio webhook（TwiML）


def stream_token() -> str:
    return settings.telephony_token or _DEV_TOKEN


_DEV_TOKEN = secrets.token_urlsafe(16)  # 沒設定時每次啟動隨機產生


def valid_signature(url: str, params: dict[str, str], signature: str) -> bool:
    """https://www.twilio.com/docs/usage/security#validating-requests"""
    if not settings.twilio_auth_token:
        return False
    data = url + "".join(k + params[k] for k in sorted(params))
    mac = hmac.new(settings.twilio_auth_token.encode(), data.encode(), hashlib.sha1).digest()
    return hmac.compare_digest(base64.b64encode(mac).decode(), signature or "")


def twiml(counter: str) -> str:
    """接起電話：開始串流雙方聲音，並把電話轉給行員。"""
    ws_url = settings.public_url.replace("https://", "wss://").rstrip("/") + "/api/telephony/twilio/stream"
    dial = f"<Dial>{escape(settings.teller_phone)}</Dial>" if settings.teller_phone else '<Pause length="600"/>'
    return (
        '<?xml version="1.0" encoding="UTF-8"?><Response>'
        f'<Start><Stream url={quoteattr(ws_url)} track="both_tracks">'
        f'<Parameter name="counter" value={quoteattr(counter)}/>'
        f'<Parameter name="token" value={quoteattr(stream_token())}/>'
        "</Stream></Start>"
        f"{dial}</Response>"
    )


# ---------------------------------------------------------------- Media Streams WebSocket


async def _drain(q: asyncio.Queue) -> AsyncIterator[bytes]:
    while (x := await q.get()) is not None:
        yield x


async def media_stream(hub, ws: WebSocket) -> None:
    """一通電話一條 WebSocket；雙方聲音分成兩條 ASR 串流。"""
    queues: dict[str, asyncio.Queue] = {}
    bufs: dict[str, bytearray] = {}
    prev: dict[str, int] = {}
    tasks: list[asyncio.Task] = []
    try:
        while True:
            m = await ws.receive_json()
            ev = m.get("event")
            if ev == "start":
                p = m["start"].get("customParameters") or {}
                if not hmac.compare_digest(p.get("token", ""), stream_token()):
                    log.warning("telephony stream with bad token")
                    await ws.close(code=1008)
                    return
                code = p.get("counter") or settings.phone_counter
                log.info("call %s streaming to counter %s", m["start"].get("callSid"), code)
                await hub.counter(code)
                for role in TRACK_ROLE.values():
                    queues[role], bufs[role], prev[role] = asyncio.Queue(), bytearray(), 0
                    tasks.append(asyncio.create_task(_run(hub, code, role, queues[role])))
            elif ev == "media" and queues:
                role = TRACK_ROLE.get(m["media"].get("track", "inbound"))
                if role is None:
                    continue
                pcm, prev[role] = ulaw_to_pcm16k(base64.b64decode(m["media"]["payload"]), prev[role])
                bufs[role] += pcm
                if len(bufs[role]) >= FRAMES_PER_CHUNK * 640:  # 20 ms @16 kHz = 640 bytes
                    await queues[role].put(bytes(bufs[role]))
                    bufs[role].clear()
            elif ev == "stop":
                break
    except WebSocketDisconnect:
        pass
    finally:
        for role, q in queues.items():
            if bufs.get(role):
                await q.put(bytes(bufs[role]))
            await q.put(None)
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def _run(hub, code: str, role: str, q: asyncio.Queue) -> None:
    try:
        await asr.pump(hub, code, role, _drain(q), source="phone")
    except asr.ASRUnavailable:
        log.warning("ASR unavailable; phone audio for %s/%s dropped", code, role)
        while await q.get() is not None:  # 把剩下的音訊吃掉，不要卡住
            pass
