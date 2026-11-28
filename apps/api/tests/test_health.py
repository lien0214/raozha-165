from fastapi.testclient import TestClient

from raozha_api.main import app


def test_health():
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "api"}
