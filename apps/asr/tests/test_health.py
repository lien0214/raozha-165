from fastapi.testclient import TestClient

from raozha_asr.main import app


def test_health_without_model():
    with TestClient(app) as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "asr", "model_loaded": False, "mode": "none", "emotion": False}
