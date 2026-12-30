from fastapi.testclient import TestClient
from projectbrain.config import Settings
from projectbrain.main import create_app


def test_health_and_openapi(tmp_path):
    app = create_app(Settings(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"))
    with TestClient(app) as client:
        assert client.get("/health/live").json() == {"status": "ok"}
        assert client.get("/health/ready").json() == {"status": "ready"}
        assert "/health/ready" in client.get("/openapi.json").json()["paths"]


def test_unavailable_database(tmp_path):
    app = create_app(Settings(f"sqlite+aiosqlite:///{tmp_path / 'missing' / 'test.db'}"))
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
