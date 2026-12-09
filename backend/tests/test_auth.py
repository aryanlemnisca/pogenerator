import time

import pytest
from fastapi.testclient import TestClient

import auth


@pytest.fixture
def client(monkeypatch):
    import main

    monkeypatch.setenv("APP_PASSWORD", "s3cret!@#")
    monkeypatch.setenv("AUTH_SECRET", "test-secret")
    monkeypatch.setattr(main.asyncio, "sleep", lambda s: _noop())
    return TestClient(main.app)


async def _noop():
    return None


def test_api_requires_login(client):
    assert client.get("/api/pos").status_code == 401
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401


def test_login_then_access(client, monkeypatch, tmp_path):
    import po_store

    monkeypatch.setattr(po_store, "LOCAL_DIR", tmp_path / "pos")
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN", raising=False)
    monkeypatch.delenv("BLOB_STORE_ID", raising=False)
    token = client.post("/api/login", json={"password": "s3cret!@#"}).json()["token"]
    assert client.get("/api/pos", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get(f"/api/pos?token={token}").status_code == 200  # for plain PDF links


def test_cors_preflight_and_401_have_cors_headers(client):
    pre = client.options("/api/pos", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    assert pre.status_code == 200
    r = client.get("/api/pos", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 401 and r.headers.get("access-control-allow-origin")


def test_token_rejected_after_password_change_or_expiry(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "one")
    monkeypatch.setenv("AUTH_SECRET", "k")
    token = auth.issue_token()
    assert auth.verify_token(token)
    monkeypatch.setenv("APP_PASSWORD", "two")
    assert not auth.verify_token(token)
    monkeypatch.setenv("APP_PASSWORD", "one")
    expired = f"{int(time.time()) - 1}.{auth._sign(str(int(time.time()) - 1))}"
    assert not auth.verify_token(expired)
    assert not auth.verify_token("garbage") and not auth.verify_token(None)
