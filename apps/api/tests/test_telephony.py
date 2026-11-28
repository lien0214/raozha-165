"""電話端口：μ-law 解碼、Twilio 簽章、TwiML、Media Stream → ASR → 逐字稿（假的 ASR）；口頭同意；通知家人。"""

import base64
import hashlib
import hmac
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from raozha_api import asr as asrmod
from raozha_api import hub as hubmod
from raozha_api import main, notify, telephony
from raozha_api.config import settings

codes = itertools.count(1)


# ---------------------------------------------------------------- 不需要資料庫


def test_ulaw_decode_and_upsample():
    assert telephony.ULAW[0xFF] == 0 and telephony.ULAW[0x7F] == 0  # μ-law 的兩個 0
    assert telephony.ULAW[0x00] == -32124 and telephony.ULAW[0x80] == 32124  # 最大振幅
    pcm, last = telephony.ulaw_to_pcm16k(bytes([0x80, 0x80]))
    assert len(pcm) == 8  # 2 個 8 kHz 樣本 → 4 個 16 kHz 樣本
    assert last == 32124


def test_signature_and_twiml(monkeypatch):
    monkeypatch.setattr(settings, "twilio_auth_token", "secret")
    monkeypatch.setattr(settings, "public_url", "https://demo.example")
    url, params = "https://demo.example/api/telephony/twilio/voice", {"From": "+886900000000", "CallSid": "CA1"}
    data = url + "CallSidCA1From+886900000000"
    sig = base64.b64encode(hmac.new(b"secret", data.encode(), hashlib.sha1).digest()).decode()
    assert telephony.valid_signature(url, params, sig)
    assert not telephony.valid_signature(url, {**params, "From": "+1"}, sig)
    x = telephony.twiml("08")
    assert 'url="wss://demo.example/api/telephony/twilio/stream"' in x and 'track="both_tracks"' in x
    assert telephony.stream_token() in x


def test_voice_webhook_rejects_unsigned(monkeypatch):
    monkeypatch.setattr(settings, "twilio_auth_token", "secret")
    with TestClient(main.app) as c:
        assert c.post("/api/telephony/twilio/voice", data={"From": "+1"}).status_code == 403


# ---------------------------------------------------------------- 需要資料庫


class FakeASR:
    """收到音訊就記下；收到 end 回定稿。"""

    def __init__(self):
        import asyncio

        self.q = asyncio.Queue()
        self.bytes = 0

    async def send(self, data):
        if isinstance(data, bytes):
            self.bytes += len(data)
        elif '"end"' in data:
            text = "他說是檢察官，叫我把錢轉到監管帳戶" if self.bytes else ""
            if text:
                await self.q.put(json.dumps({"type": "final", "text": text}))
            await self.q.put(json.dumps({"type": "closed"}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.q.get()

    async def close(self):
        pass


@pytest.fixture
def client(monkeypatch):
    main.hub = hubmod.Hub()

    async def fake_connect(url, **kw):
        return FakeASR()

    monkeypatch.setattr(asrmod, "_connect", fake_connect)
    with TestClient(main.app) as c:
        yield c


def state(ws):
    while (m := ws.receive_json())["type"] != "state":
        pass
    return m["view"]


def start_phone(client, code):
    cust = next(
        d
        for c in client.get("/api/customers").json()
        if c["age"] >= 65 and (d := client.get(f"/api/customers/{c['id']}").json())["designated"]
    )
    r = client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 1000}, "channel": "phone"},
    )
    assert r.status_code == 201
    return cust


@pytest.mark.usefixtures("need_db")
def test_phone_call_streams_customer_track_into_transcript(client):
    code = f"P{next(codes)}"
    start_phone(client, code)
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        v = state(teller)
        assert v["channel"] == "phone" and v["phase"] == "consent"
        teller.send_json({"cmd": "verbal_consent", "args": {"yes": True}})
        while state(teller)["phase"] != "listening":
            pass
        with client.websocket_connect("/api/telephony/twilio/stream") as call:
            call.send_json({"event": "connected"})
            call.send_json(
                {
                    "event": "start",
                    "start": {
                        "callSid": "CA1",
                        "customParameters": {"counter": code, "token": telephony.stream_token()},
                    },
                }
            )
            frame = base64.b64encode(bytes([0x80, 0x00] * 80)).decode()  # 20 ms 的 μ-law
            for _ in range(10):
                call.send_json({"event": "media", "media": {"track": "inbound", "payload": frame}})
            call.send_json({"event": "stop"})
            while not (v := state(teller))["turns"]:  # 電話掛斷前等定稿
                pass
        t = v["turns"][0]
        assert t["sp"] == "C" and t["source"] == "phone" and "監管帳戶" in t["text"]


@pytest.mark.usefixtures("need_db")
def test_phone_stream_bad_token_closed(client):
    with client.websocket_connect("/api/telephony/twilio/stream") as call:
        call.send_json({"event": "start", "start": {"customParameters": {"counter": "08", "token": "nope"}}})
        with pytest.raises(Exception):  # noqa: B017 — 伺服器關閉連線
            call.receive_json()


@pytest.mark.usefixtures("need_db")
def test_supervisor_approval_sends_notification(client, monkeypatch):
    sent = []
    monkeypatch.setitem(notify.SENDERS, "line", lambda text: sent.append(text))
    monkeypatch.setattr(settings, "line_channel_token", "t")
    monkeypatch.setattr(settings, "line_to", "U123")
    code = f"P{next(codes)}"
    cust = start_phone(client, code)
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        state(teller)
        teller.send_json({"cmd": "verbal_consent", "args": {"yes": True}})
        teller.send_json({"cmd": "say", "args": {"text": "請問這筆錢要做什麼用？"}})
        # 客戶（電話那頭）說出話術 → 開案 → 客戶堅持 → 主管覆核（行員核准通知）
        teller.send_json({"cmd": "say", "args": {"text": "請問是誰叫您領錢的？"}})
        with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as c:
            state(c)
            c.send_json({"cmd": "say", "args": {"text": "檢察官打電話來，說要保密，錢先放到監管帳戶。"}})
            while not (v := state(teller))["proposal"]["open"]:
                pass
            teller.send_json({"cmd": "accept_case"})
            while state(teller)["phase"] != "sop":
                pass
            c.send_json({"cmd": "say", "args": {"text": "我還是要領。"}})
        teller.send_json({"cmd": "decide", "args": {"decision": "review"}})
        while not (v := state(teller))["pending_tool"] or v["pending_tool"]["name"] != "notify_trusted_contact":
            pass
        teller.send_json({"cmd": "approve_tool", "args": {"tool_id": v["pending_tool"]["id"]}})
        with client.websocket_connect(f"/api/counters/{code}/ws?role=supervisor") as boss:
            state(boss)
            boss.send_json({"cmd": "review", "args": {"result": "hold"}})
            while not any(t["code"] == "notification.sent" for t in boss.receive_json().get("toasts", [])):
                pass
    n = next(x for x in client.get("/api/notifications").json() if x["customer_name"] == cust["name"])
    assert {d["channel"] for d in n["deliveries"]} == {"inbox", "line"}
    assert cust["designated"]["name"] in n["text"] and sent and sent[0] == n["text"]
