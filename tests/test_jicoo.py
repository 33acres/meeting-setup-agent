from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from app.jicoo import JicooClient
from app.models import Counterparty, MeetingSpec
from app.settings import Settings


@pytest.mark.asyncio
async def test_create_booking_uses_jicoo_headers_and_body():
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/organization_team":
            assert request.headers["X-Jicoo-Api-Key"] == "api-key"
            return httpx.Response(200, json={"data": {"slug": "team-slug", "uid": "team-uid"}})
        if request.url.path == "/v1/event_types/42u7qtlY":
            assert request.headers["X-Jicoo-Team"] == "team-slug"
            return httpx.Response(404, json={"data": None, "errors": {}})
        if request.url.path == "/v1/event_types":
            assert request.headers["X-Jicoo-Team"] == "team-slug"
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "uid": "I10wobzhsXdW",
                            "slug": "42u7qtlY",
                            "locations": [{"locationId": "zoom"}],
                        }
                    ]
                },
            )

        assert request.url.path == "/v1/bookings"
        assert request.headers["X-Jicoo-Api-Key"] == "api-key"
        assert request.headers["X-Jicoo-Team"] == "team-slug"
        payload = request.read()
        assert b'"eventTypeId":"I10wobzhsXdW"' in payload
        assert b'"timeZone":"Asia/Tokyo"' in payload
        assert b'"email":"tanaka@example.com"' in payload
        assert b'"locationId":"zoom"' in payload
        assert b'"name":"' in payload
        assert b'"guests"' not in payload
        return httpx.Response(201, json={"data": {"uid": "booking-001", "status": "request"}})

    client = JicooClient(
        Settings(
            jicoo_api_key="api-key",
            jicoo_event_type_id="event-type-001",
            jicoo_base_url="https://jicoo.test",
        )
    )

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def fake_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    httpx.AsyncClient = fake_async_client
    try:
        booking = await client.create_booking(
            event_type_id="42u7qtlY",
            meeting_spec=MeetingSpec(
                id="spec-001",
                title="株式会社サンプル 田中様 打ち合わせ",
                counterparty=Counterparty(name="田中 太郎", email="tanaka@example.com"),
                start_datetime=datetime(2026, 8, 20, 1, 0, tzinfo=UTC),
                end_datetime=datetime(2026, 8, 20, 1, 30, tzinfo=UTC),
                timezone="Asia/Tokyo",
            ),
        )
    finally:
        httpx.AsyncClient = original_client

    assert booking.uid == "booking-001"
