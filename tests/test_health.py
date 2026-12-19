from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.security import require_api_key
from app.main import app


def test_health_endpoint():
    client = TestClient(app)
    res = client.get("/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["ocr_provider"] in {"noop", "gemini", "openai"}


def test_scalar_docs_endpoint():
    client = TestClient(app)
    res = client.get("/docs")
    assert res.status_code == 200
    assert "@scalar/api-reference" in res.text


def test_api_key_guard_enforced_when_configured():
    def override_settings():
        return Settings(API_KEYS="secret-test-key")

    app.dependency_overrides[get_settings] = override_settings
    try:
        from fastapi import Depends, FastAPI
        test_app = FastAPI()
        test_app.dependency_overrides[get_settings] = override_settings

        @test_app.get("/protected")
        def protected(_=Depends(require_api_key)):
            return {"ok": True}

        client = TestClient(test_app)
        assert client.get("/protected").status_code == 401
        assert client.get("/protected", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.get("/protected", headers={"X-API-Key": "secret-test-key"}).status_code == 200
    finally:
        app.dependency_overrides.clear()
