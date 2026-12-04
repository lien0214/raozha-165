from fastapi.testclient import TestClient

from raozha_asr.main import app


def test_health_without_model():
    with TestClient(app) as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "asr", "model_loaded": False, "mode": "none", "emotion": False}


def test_sagemaker_transcribe_sends_pcm_and_reads_text(monkeypatch):
    import io
    import json
    import sys
    import types

    import numpy as np

    from raozha_asr import main

    sent = {}

    class C:
        def invoke_endpoint(self, **kw):
            sent.update(kw)
            return {"Body": io.BytesIO(json.dumps({"text": "你好"}).encode())}

    monkeypatch.setitem(sys.modules, "boto3", types.SimpleNamespace(client=lambda *a, **k: C()))
    run = main.make_remote("ep", "us-west-2")
    assert run(np.zeros(1600, dtype=np.float32), False) == "你好"
    assert sent["EndpointName"] == "ep" and sent["CustomAttributes"] == "final=0" and len(sent["Body"]) == 3200
