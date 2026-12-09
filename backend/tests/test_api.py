"""API tests using the local-folder archive. Run from backend/: pytest tests/ -v"""
import pytest
from fastapi.testclient import TestClient

from tests.test_po_pdf import payload


@pytest.fixture
def client(tmp_path, monkeypatch):
    import main
    import po_counter
    import po_store

    for var in ("BLOB_READ_WRITE_TOKEN", "BLOB_STORE_ID", "GCS_BUCKET"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(po_counter, "_GCS_BUCKET", None)
    monkeypatch.setattr(po_counter, "_PRIMARY_FILE", tmp_path / "po_counter.txt")
    monkeypatch.setattr(po_counter, "_FALLBACK_FILE", tmp_path / "fallback.txt")
    monkeypatch.setattr(po_store, "LOCAL_DIR", tmp_path / "pos")
    return TestClient(main.app)


def test_final_po_is_archived_and_listed(client):
    body = payload().model_dump()
    body["meta"]["po_number"]["value"] = "PO-090"
    r = client.post("/api/generate-po", json=body)
    assert r.status_code == 200 and r.headers["x-po-saved"] == "yes"

    pos = client.get("/api/pos").json()["pos"]
    assert [p["po_number"] for p in pos] == ["PO-090"]
    assert pos[0]["vendor"] == "VASA SCIENTIFIC CO." and "payload" not in pos[0]

    pdf = client.get("/api/pos/PO-090/pdf")
    assert pdf.status_code == 200 and pdf.content == r.content
    assert client.get("/api/pos/PO-090/payload").json()["meta"]["po_number"]["value"] == "PO-090"
    assert client.get("/api/next-po-number").json() == {"po_number": "PO-091"}


def test_draft_is_not_archived(client):
    body = payload(is_draft=True).model_dump()
    r = client.post("/api/generate-po", json=body)
    assert r.status_code == 200 and r.headers["x-po-saved"] == "draft"
    assert client.get("/api/pos").json() == {"pos": []}


def test_bad_and_missing_ids(client):
    assert client.get("/api/pos/..%2Fetc/pdf").status_code in (400, 404)
    assert client.get("/api/pos/PO-404/pdf").status_code == 404


def test_floor_raises_suggestion(client, monkeypatch):
    monkeypatch.setenv("PO_NUMBER_FLOOR", "90")
    assert client.get("/api/next-po-number").json() == {"po_number": "PO-090"}
