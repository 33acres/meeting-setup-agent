from __future__ import annotations

from fastapi.testclient import TestClient

import app.main as main_module
from app.store import JsonStore


def test_create_meeting_spec(tmp_path, monkeypatch):
    test_store = JsonStore(tmp_path / "store.json", "event-type-001")
    monkeypatch.setattr(main_module, "store", test_store)
    client = TestClient(main_module.app)

    response = client.post(
        "/api/meeting-specs",
        json={
            "title": "実案件 打ち合わせ",
            "counterparty_name": "山田 太郎",
            "counterparty_email": "yamada@example.com",
            "start_datetime": "2026-08-24T02:00:00.000Z",
            "duration_minutes": 30,
            "evidence_quote": "8月24日11時でお願いします。",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["meeting_spec"]["title"] == "実案件 打ち合わせ"
    assert payload["meeting_spec"]["counterparty"]["email"] == "yamada@example.com"
    assert payload["external_refs"]["jicoo_status"] == "NOT_CREATED"


def test_create_meeting_spec_rejects_non_quarter_hour(tmp_path, monkeypatch):
    test_store = JsonStore(tmp_path / "store.json", "event-type-001")
    monkeypatch.setattr(main_module, "store", test_store)
    client = TestClient(main_module.app)

    response = client.post(
        "/api/meeting-specs",
        json={
            "title": "実案件 打ち合わせ",
            "counterparty_name": "山田 太郎",
            "counterparty_email": "yamada@example.com",
            "start_datetime": "2026-08-24T02:44:00.000Z",
            "duration_minutes": 30,
        },
    )

    assert response.status_code == 422


def test_index_inlines_assets():
    client = TestClient(main_module.app)

    response = client.get("/")

    assert response.status_code == 200
    assert "<style>" in response.text
    assert "<script>" in response.text
    assert "/static/styles.css" not in response.text
    assert "/static/app.js" not in response.text
    assert response.headers["cache-control"] == "no-store, max-age=0"
