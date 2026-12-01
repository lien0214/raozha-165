"""麥克風橋接：瀏覽器音訊 → (假的) ASR → 逐字稿。"""

import asyncio
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from raozha_api import asr as asrmod
from raozha_api import hub as hubmod
from raozha_api import main

pytestmark = pytest.mark.usefixtures("need_db")
codes = itertools.count(1)


class FakeASR:
    """收到音訊就回一個暫定字幕；收到 end 回定稿。記錄收到多少 bytes。"""

    received = 0

    emotion: dict | None = None  # 測試聲音情緒（ASR 旁路）時設定

    def __init__(self, final_text="他說錢要先放到監管帳戶"):
        self.q: asyncio.Queue = asyncio.Queue()
        self.final_text = final_text
        self.sent_partial = False

    async def send(self, data):
        if isinstance(data, bytes):
            FakeASR.received += len(data)
            if not self.sent_partial:
                self.sent_partial = True
                await self.q.put(json.dumps({"type": "partial", "text": "他說錢要"}))
        elif '"end"' in data:
            final = {"type": "final", "text": self.final_text, "latency_s": 0.4}
            if FakeASR.emotion:
                final["emotion"] = FakeASR.emotion
            await self.q.put(json.dumps(final))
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
    FakeASR.received = 0
    FakeASR.emotion = None

    async def fake_connect(url, **kw):
        return FakeASR()

    monkeypatch.setattr(asrmod, "_connect", fake_connect)
    with TestClient(main.app) as c:
        yield c


def start(client, code):
    cust = next(c for c in client.get("/api/customers").json() if c["age"] >= 65)
    client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 300000}},
    )


def state(ws):
    while (m := ws.receive_json())["type"] != "state":
        pass
    return m


def test_mic_final_becomes_customer_turn(client):
    code = f"A{next(codes)}"
    start(client, code)
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        state(teller)
        with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as cust:
            state(cust)
            cust.send_json({"cmd": "consent", "args": {"yes": True}})
            while state(teller)["view"]["phase"] != "sop":
                pass
            with client.websocket_connect(f"/api/counters/{code}/audio?role=customer") as mic:
                assert mic.receive_json()["type"] == "ready"
                mic.send_bytes(b"\x00\x01" * 1600)
                # 暫定字幕廣播給行員（不寫入逐字稿）
                while (m := state(teller))["live"].get("customer") != "他說錢要":
                    pass
                assert m["view"]["turns"] == []
                mic.send_text('{"type":"end"}')
                assert mic.receive_json()["type"] == "final"
            while not (m := state(teller))["view"]["turns"]:
                pass
            t = m["view"]["turns"][-1]
            assert (t["sp"], t["source"], t["text"]) == ("C", "mic", "他說錢要先放到監管帳戶")
            assert any(p["code"] == "SAFE_ACCOUNT" for p in m["view"]["patterns"])
            assert not m["live"].get("customer")  # 定稿後暫定字幕清掉


def test_audio_dropped_before_consent(client):
    code = f"A{next(codes)}"
    start(client, code)
    with client.websocket_connect(f"/api/counters/{code}/audio?role=teller") as mic:
        assert mic.receive_json()["type"] == "ready"
        mic.send_bytes(b"\x00\x01" * 1600)
        mic.send_text('{"type":"end"}')
        assert mic.receive_json()["type"] == "final"  # 假 ASR 還是會回，但 say 被拒絕
    assert FakeASR.received == 0
    v = client.get(f"/api/counters/{code}").json()["teller"]
    assert v["turns"] == []


def test_asr_unreachable(client, monkeypatch):
    async def boom(url, **kw):
        raise OSError("connection refused")

    monkeypatch.setattr(asrmod, "_connect", boom)
    code = f"A{next(codes)}"
    with client.websocket_connect(f"/api/counters/{code}/audio?role=customer") as mic:
        m = mic.receive_json()
        assert m["type"] == "error" and "語音辨識" in m["msg"]


def test_audio_rejects_supervisor_role(client):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/counters/A0/audio?role=supervisor") as mic:
            mic.receive_json()


def test_peak_level():
    from raozha_api.asr import peak

    assert peak(b"") == 0
    assert peak((16384).to_bytes(2, "little", signed=True) + (-32768).to_bytes(2, "little", signed=True)) == 1.0
    assert peak((8192).to_bytes(2, "little", signed=True)) == 0.25


def test_customer_audio_emotion_reaches_turn_and_affect_cue(client):
    FakeASR.emotion = {"label": "fearful", "score": 0.95}
    code = f"A{next(codes)}"
    start(client, code)
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        state(teller)
        with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as cust:
            state(cust)
            cust.send_json({"cmd": "consent", "args": {"yes": True}})
            while state(teller)["view"]["phase"] != "sop":
                pass
            with client.websocket_connect(f"/api/counters/{code}/audio?role=customer") as mic:
                assert mic.receive_json()["type"] == "ready"
                mic.send_bytes(b"\x00\x01" * 1600)
                mic.send_text('{"type":"end"}')
                assert mic.receive_json()["type"] == "final"
            while not (m := state(teller))["view"]["turns"]:
                pass
    t = m["view"]["turns"][-1]
    assert t["emotion"] == {"label": "fearful", "score": 0.95}
    cue = next(c for c in m["view"]["cues"] if c["tag"] == "語氣")
    assert "害怕" in cue["text"]
