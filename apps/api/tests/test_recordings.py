"""錄音與逐字稿保存：同意後才寫、WAV 可播、逐字稿帶情緒標記、結案封存、S3 不上傳音檔（預設）。"""

import itertools
import wave

import pytest
from fastapi.testclient import TestClient

from raozha_api import asr as asrmod
from raozha_api import hub as hubmod
from raozha_api import main, recordings

pytestmark = pytest.mark.usefixtures("need_db")
codes = itertools.count(1)


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(recordings.settings, "dir", str(tmp_path))
    monkeypatch.setattr(recordings.settings, "s3_bucket", "")
    recordings._tracks.clear()
    return tmp_path


def test_wav_is_playable_and_grows(tmp_store):
    recordings.write("SES-x", "customer", b"\x01\x00" * 1600)
    recordings.write("SES-x", "customer", b"\x02\x00" * 1600)
    with wave.open(str(tmp_store / "SES-x" / "customer.wav")) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()) == (16000, 1, 2, 3200)
    recordings.write("SES-x", "supervisor", b"\x00\x00" * 10)  # 不是通話角色：不寫
    assert not (tmp_store / "SES-x" / "supervisor.wav").exists()


def events_with_emotion():
    return [
        {
            "type": "session.started",
            "t": 1,
            "payload": {"session_id": "SES-y", "channel": "phone", "counter": "01", "sop": "counter-care.v3"},
        },
        {"type": "consent.granted", "t": 2, "payload": {"method": "verbal"}},
        {
            "type": "transcript.finalized",
            "t": 3,
            "payload": {"turn_id": "u1", "sp": "T", "text": "請問這筆錢要做什麼用的？", "source": "phone"},
        },
        {
            "type": "transcript.finalized",
            "t": 4,
            "payload": {
                "turn_id": "u2",
                "sp": "C",
                "text": "我好怕",
                "source": "phone",
                "emotion": {"label": "fearful", "score": 0.93},
            },
        },
        {"type": "affect.detected", "t": 4, "payload": {"turn_id": "u2", "state": "fear", "by": "both"}},
        {"type": "session.closed", "t": 5, "payload": {"outcome": "withdrew"}},
    ]


def test_transcript_has_emotion_tags():
    tr = recordings.transcript(events_with_emotion())
    assert tr["channel"] == "phone" and tr["consent"]["method"] == "verbal" and tr["closed"] == "withdrew"
    assert tr["turns"][1]["emotion"] == {"label": "fearful", "score": 0.93}
    assert tr["turns"][1]["affect"]["label"] == "害怕、焦慮"
    txt = recordings.tagged_text(tr)
    assert "[行員] 請問這筆錢要做什麼用的？" in txt
    assert "[客戶｜語氣：害怕、焦慮｜聲音：害怕 0.93] 我好怕" in txt


def test_archive_uploads_transcripts_but_not_audio_by_default(tmp_store, monkeypatch):
    recordings.write("SES-y", "customer", b"\x01\x00" * 1600)
    uploaded = []

    class FakeS3:
        def upload_file(self, path, bucket, key, ExtraArgs=None):  # noqa: N803 — boto3 的參數名
            uploaded.append((bucket, key, ExtraArgs))

    monkeypatch.setattr(recordings.settings, "s3_bucket", "raozha-test")
    res = recordings.archive("SES-y", events_with_emotion(), s3_client=FakeS3())
    names = {f["name"] for f in res["files"]}
    assert {"customer.wav", "transcript.json", "transcript.txt"} <= names
    assert res["audio_s"] == {"customer": 0.1}
    keys = [k for _, k, _ in uploaded]
    assert keys == ["sessions/SES-y/transcript.json", "sessions/SES-y/transcript.txt"]  # 音檔沒上傳
    assert all(x == {"ServerSideEncryption": "AES256"} for _, _, x in uploaded)
    monkeypatch.setattr(recordings.settings, "s3_audio", True)
    uploaded.clear()
    recordings.write("SES-z", "customer", b"\x01\x00" * 160)
    recordings.archive("SES-z", events_with_emotion(), s3_client=FakeS3())
    assert "sessions/SES-z/customer.wav" in [k for _, k, _ in uploaded]


class FinalASR:
    """收到音訊就算數；end 時回一句定稿。"""

    def __init__(self):
        import asyncio

        self.q = asyncio.Queue()

    async def send(self, data):
        import json

        if isinstance(data, str) and '"end"' in data:
            await self.q.put(
                json.dumps({"type": "final", "text": "我好怕", "emotion": {"label": "fearful", "score": 0.9}})
            )
            await self.q.put(json.dumps({"type": "closed"}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.q.get()

    async def close(self):
        pass


def test_audio_before_consent_is_not_recorded_and_close_archives(tmp_store, monkeypatch):
    async def fake_connect(url, **kw):
        return FinalASR()

    monkeypatch.setattr(asrmod, "_connect", fake_connect)
    main.hub = hubmod.Hub()
    main.wire(main.hub)
    code = f"R{next(codes)}"
    with TestClient(main.app) as client:
        cust = next(c for c in client.get("/api/customers").json() if c["age"] >= 65)
        sid = client.post(
            f"/api/counters/{code}/sessions",
            json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 300000}},
        ).json()["session_id"]
        with client.websocket_connect(f"/api/counters/{code}/audio?role=customer") as mic:  # 還沒同意
            assert mic.receive_json()["type"] == "ready"
            mic.send_bytes(b"\x01\x00" * 1600)
            mic.send_text('{"type":"end"}')
        assert not (tmp_store / sid / "customer.wav").exists()
        with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as c:
            c.send_json({"cmd": "consent", "args": {"yes": True}})
            with client.websocket_connect(f"/api/counters/{code}/audio?role=customer") as mic:
                assert mic.receive_json()["type"] == "ready"
                mic.send_bytes(b"\x01\x00" * 1600)
                mic.send_text('{"type":"end"}')
                assert mic.receive_json()["type"] == "final"
        assert (tmp_store / sid / "customer.wav").exists()
        with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as t:
            t.send_json({"cmd": "close", "args": {"outcome": "safe", "reason": "照常辦理", "follows": []}})
            while t.receive_json().get("view", {}).get("phase") != "closed":
                pass
        import time

        for _ in range(50):  # 封存是背景工作
            if (tmp_store / sid / "transcript.txt").exists():
                break
            time.sleep(0.1)
        assert "[客戶｜語氣：害怕、焦慮｜聲音：害怕 0.9] 我好怕" in (tmp_store / sid / "transcript.txt").read_text()
        tr = client.get(f"/api/sessions/{sid}/transcript").json()
        assert tr["turns"][0]["emotion"]["label"] == "fearful"
        assert "我好怕" in client.get(f"/api/sessions/{sid}/transcript?format=txt").text
        assert client.get("/api/sessions/SES-nope/transcript").status_code == 404
