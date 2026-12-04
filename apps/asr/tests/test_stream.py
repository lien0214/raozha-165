"""串流切句（不需要 GPU）：用合成的聲音與靜音測試 VAD 與事件順序。"""

import asyncio

import numpy as np
from fastapi.testclient import TestClient

from raozha_asr import main
from raozha_asr.stream import SR, Segmenter, Stream, VadConfig

rng = np.random.default_rng(0)


def pcm(seconds: float, amp: float) -> bytes:
    n = int(seconds * SR)
    x = rng.normal(0, amp, n) if amp else np.zeros(n)
    return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()


def feed_all(seg: Segmenter, chunks: list[bytes], step=3200):
    out = []
    for c in chunks:
        for i in range(0, len(c), step):  # 100 ms 一包，像瀏覽器一樣
            out += seg.feed(c[i : i + step])
    return out


def test_one_utterance_gives_partials_then_one_final():
    ev = feed_all(Segmenter(), [pcm(1, 0.002), pcm(2.5, 0.2), pcm(1.2, 0.002)])
    kinds = [k for k, _ in ev]
    assert kinds.count("final") == 1
    assert kinds.index("final") == len(kinds) - 1
    assert kinds.count("partial") >= 2
    final_audio = ev[-1][1]
    assert 2.5 <= len(final_audio) / SR <= 3.6  # 說話＋前導＋停頓


def test_partials_can_be_turned_off():
    ev = feed_all(Segmenter(VadConfig(partial_every_s=0)), [pcm(1, 0.002), pcm(2.5, 0.2), pcm(1.2, 0.002)])
    assert [k for k, _ in ev] == ["final"]


def test_two_utterances_split_on_pause():
    ev = feed_all(Segmenter(), [pcm(0.5, 0.002), pcm(1.0, 0.2), pcm(1.0, 0.002), pcm(1.5, 0.2), pcm(1.0, 0.002)])
    assert [k for k, _ in ev if k == "final"] == ["final", "final"]


def test_short_noise_is_dropped_and_silence_gives_nothing():
    assert feed_all(Segmenter(), [pcm(2, 0.002)]) == []
    ev = feed_all(Segmenter(), [pcm(1, 0.002), pcm(0.12, 0.3), pcm(1, 0.002)])
    assert [k for k, _ in ev if k == "final"] == []


def test_long_speech_is_force_cut():
    ev = feed_all(Segmenter(VadConfig(max_segment_s=3)), [pcm(0.3, 0.002), pcm(7, 0.2)])
    assert sum(1 for k, _ in ev if k == "final") == 2


def test_stream_sends_final_text_and_flushes_on_close():
    sent = []

    async def send(m):
        sent.append(m)

    async def go():
        s = Stream(lambda a, final: f"{'F' if final else 'P'}{len(a) / SR:.1f}", send, asyncio.Lock())
        await s.feed(pcm(0.5, 0.002) + pcm(2, 0.2))  # 還在講
        await s.close()  # 結束時把講到一半的定稿送出

    asyncio.run(go())
    finals = [m for m in sent if m["type"] == "final"]
    assert len(finals) == 1 and finals[0]["text"].startswith("F")
    assert finals[0]["latency_s"] >= 0


def test_ws_stream_with_fake_model(monkeypatch):
    monkeypatch.setattr(main.settings, "fake", True)
    monkeypatch.setattr(main.settings, "model_path", None)
    with TestClient(main.app) as c:
        assert c.get("/health").json()["mode"] == "fake"
        with c.websocket_connect("/ws/stream") as ws:
            audio = pcm(0.5, 0.002) + pcm(1.5, 0.2) + pcm(1.0, 0.002)
            for i in range(0, len(audio), 3200):
                ws.send_bytes(audio[i : i + 3200])
            ws.send_text('{"type":"end"}')
            msgs = []
            while (m := ws.receive_json())["type"] != "closed":
                msgs.append(m)
    assert [m for m in msgs if m["type"] == "final"][0]["text"].startswith("（測試語音")


def test_ws_without_model_is_refused(monkeypatch):
    monkeypatch.setattr(main.settings, "fake", False)
    monkeypatch.setattr(main.settings, "model_path", None)
    with TestClient(main.app) as c, c.websocket_connect("/ws/stream") as ws:
        assert ws.receive_json()["type"] == "error"


def test_max_tokens_scales_with_audio():
    from raozha_asr.main import max_tokens

    assert max_tokens(1.0) == 28 and max_tokens(15.0) == 196


def test_final_carries_emotion_when_service_answers_and_partials_never_do():
    sent: list[dict] = []

    async def send(m):
        sent.append(m)

    def emotion(audio):
        return {"label": "fearful", "score": 0.91}

    async def run():
        s = Stream(lambda a, final: "我很怕" if final else "我", send, asyncio.Lock(), emotion=emotion)
        for c in (pcm(0.5, 0.002), pcm(2.5, 0.2), pcm(1.2, 0.002)):
            for i in range(0, len(c), 3200):
                await s.feed(c[i : i + 3200])
        await s.close()

    asyncio.run(run())
    finals = [m for m in sent if m["type"] == "final"]
    assert finals and finals[-1]["emotion"] == {"label": "fearful", "score": 0.91}
    assert all("emotion" not in m for m in sent if m["type"] == "partial")


def test_emotion_failure_does_not_block_final():
    sent: list[dict] = []

    async def send(m):
        sent.append(m)

    async def run():
        s = Stream(lambda a, final: "好", send, asyncio.Lock(), emotion=lambda a: None)
        for c in (pcm(0.5, 0.002), pcm(1.5, 0.2), pcm(1.2, 0.002)):
            await s.feed(c)
        await s.close()

    asyncio.run(run())
    finals = [m for m in sent if m["type"] == "final"]
    assert finals and "emotion" not in finals[-1]


def test_make_emotion_returns_none_when_service_is_down():
    run = main.make_emotion("http://127.0.0.1:9", 0.2)  # 沒有服務
    assert run(np.zeros(SR, dtype=np.float32)) is None
