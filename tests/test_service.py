from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.models import (
    Counterparty,
    ExternalRefs,
    JicooApiError,
    JicooBooking,
    JicooStatus,
    MeetingRecord,
    MeetingSpec,
)
from app.service import MeetingService
from app.store import JsonStore


class FakeJicooClient:
    def __init__(self):
        self.list_calls = 0
        self.create_calls = 0
        self.get_calls = 0
        self.existing: list[JicooBooking] = []
        self.created_status = "request"
        self.raise_on_create: JicooApiError | None = None
        self.last_create_name: str | None = None
        self.polled_status = "open"

    async def list_bookings(self, *, event_type_id: str, started_at, email: str):
        self.list_calls += 1
        return self.existing

    async def create_booking(self, *, event_type_id: str, meeting_spec: MeetingSpec):
        self.create_calls += 1
        self.last_create_name = meeting_spec.title
        if self.raise_on_create:
            raise self.raise_on_create
        return JicooBooking(uid="booking-001", status=self.created_status, url="https://zoom.example/1")

    async def get_booking(self, uid: str):
        self.get_calls += 1
        return JicooBooking(uid=uid, status=self.polled_status, url="https://zoom.example/confirmed")


def make_service(tmp_path):
    store = JsonStore(tmp_path / "store.json", "event-type-001")
    store.upsert(
        MeetingRecord(
            meeting_spec=MeetingSpec(
                id="spec-001",
                title="株式会社サンプル 田中様 打ち合わせ",
                counterparty=Counterparty(name="田中 太郎", email="tanaka@example.com"),
                start_datetime=datetime(2026, 8, 20, 1, 0, tzinfo=UTC),
                end_datetime=datetime(2026, 8, 20, 1, 30, tzinfo=UTC),
                timezone="Asia/Tokyo",
            ),
            external_refs=ExternalRefs(
                meeting_spec_id="spec-001",
                jicoo_event_type_id="event-type-001",
            ),
        )
    )
    client = FakeJicooClient()
    return MeetingService(store, client), client, store


@pytest.mark.asyncio
async def test_commit_creates_requested_booking_and_does_not_generate_reply(tmp_path):
    service, client, _store = make_service(tmp_path)

    result = await service.commit("spec-001")

    assert result.record.external_refs.jicoo_status == JicooStatus.REQUESTED
    assert result.record.reply_text is None
    assert client.list_calls == 1
    assert client.create_calls == 1
    assert client.last_create_name == "株式会社サンプル 田中様 打ち合わせ"


@pytest.mark.asyncio
async def test_commit_reuses_existing_booking_for_double_submit_guard(tmp_path):
    service, client, _store = make_service(tmp_path)
    client.existing = [JicooBooking(uid="booking-existing", status="request")]

    result = await service.commit("spec-001")

    assert result.record.external_refs.jicoo_booking_uid == "booking-existing"
    assert result.record.external_refs.jicoo_status == JicooStatus.REQUESTED
    assert client.create_calls == 0


@pytest.mark.asyncio
async def test_commit_409_keeps_booking_uncreated(tmp_path):
    service, client, _store = make_service(tmp_path)
    client.raise_on_create = JicooApiError(409, "startedAt is not available")

    result = await service.commit("spec-001")

    assert result.record.external_refs.jicoo_booking_uid is None
    assert result.record.external_refs.jicoo_status == JicooStatus.NOT_CREATED
    assert "埋まっています" in result.message


@pytest.mark.asyncio
async def test_webhook_accept_generates_reply(tmp_path):
    service, _client, store = make_service(tmp_path)
    await service.commit("spec-001")

    record = await service.apply_webhook(
        "booking-001",
        "host_booking_request_accepted",
        JicooBooking(uid="booking-001", status="open", url="https://zoom.example/open"),
    )

    assert record.external_refs.jicoo_status == JicooStatus.CONFIRMED
    assert "https://zoom.example/open" in (record.reply_text or "")
    assert store.get("spec-001").external_refs.jicoo_status == JicooStatus.CONFIRMED


@pytest.mark.asyncio
async def test_polling_updates_requested_record_when_webhook_is_missing(tmp_path):
    service, _client, _store = make_service(tmp_path)
    await service.commit("spec-001")

    updated = await service.poll_requested()

    assert len(updated) == 1
    assert updated[0].external_refs.jicoo_status == JicooStatus.CONFIRMED
    assert "https://zoom.example/confirmed" in (updated[0].reply_text or "")


@pytest.mark.asyncio
async def test_timeout_retry_checks_list_before_create(tmp_path):
    service, client, _store = make_service(tmp_path)
    created_at = datetime(2026, 8, 20, 1, 0, tzinfo=UTC)
    client.existing = [
        JicooBooking(
            uid="booking-timeout-recovered",
            status="request",
            url="https://zoom.example/recovered",
            startedAt=created_at,
            email="tanaka@example.com",
        )
    ]

    result = await service.commit("spec-001")

    assert result.record.external_refs.jicoo_booking_uid == "booking-timeout-recovered"
    assert client.list_calls == 1
    assert client.create_calls == 0
