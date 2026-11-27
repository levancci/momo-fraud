import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("CAPTURE_DIR", str(tmp_path / "captures"))
    monkeypatch.setenv("CAPTURE_MODE", "1")
    monkeypatch.setenv("PAYGUARD_HOOK_SECRET", "")
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        c.get("/health")  # warm-up
        c.post("/hooks/sms", json={})
        yield c
