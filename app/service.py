from __future__ import annotations

from datetime import timedelta
from typing import Protocol

from app.models import (
    AvailableSchedule,
    CommitResult,
    CommitState,
    ExternalRefs,
    JicooApiError,
    JicooBooking,
    JicooStatus,
    MeetingRecord,
)
from app.store import JsonStore


class BookingClient(Protocol):
    async def list_bookings(self, *, event_type_id: str, started_at, email: str) -> list[JicooBooking]:
        ...

    async def create_booking(self, *, event_type_id: str, meeting_spec) -> JicooBooking:
        ...

    async def get_booking(self, uid: str) -> JicooBooking:
        ...

    async def available_schedules(
        self,
        *,
        event_type_id: str,
        period_start,
        period_end,
    ) -> list[AvailableSchedule]:
        ...


class MeetingService:
    def __init__(self, store: JsonStore, client: BookingClient):
        self.store = store
        self.client = client

    async def commit(self, meeting_spec_id: str) -> CommitResult:
        lock = self.store.commit_lock(meeting_spec_id)
        if not lock.acquire(blocking=False):
            record = self._require_record(meeting_spec_id)
            return CommitResult(record=record, message="Commit is already running.")

        try:
            record = self._require_record(meeting_spec_id)
            if record.external_refs.jicoo_status in {JicooStatus.REQUESTED, JicooStatus.CONFIRMED}:
                return CommitResult(record=record, message="Booking was already created.")

            record.commit_state = CommitState.RUNNING
            self.store.upsert(record)

            refs = record.external_refs
            spec = record.meeting_spec
            existing = await self.client.list_bookings(
                event_type_id=refs.jicoo_event_type_id,
                started_at=spec.start_datetime,
                email=str(spec.counterparty.email),
            )
            duplicate = self._matching_booking(existing, record)
            if duplicate:
                record.external_refs = ExternalRefs(
                    meeting_spec_id=spec.id,
                    jicoo_event_type_id=refs.jicoo_event_type_id,
                    jicoo_booking_uid=duplicate.uid,
                    jicoo_status=self._map_status(duplicate.status),
                    jicoo_conferencing_url=duplicate.url,
                )
                record.commit_state = CommitState.DONE
                record.reply_text = self._build_reply(record) if duplicate.status == "open" else None
                self.store.upsert(record)
                return CommitResult(record=record, message="Existing booking was reused.")

            booking = await self.client.create_booking(
                event_type_id=refs.jicoo_event_type_id,
                meeting_spec=spec,
            )
            record.external_refs = ExternalRefs(
                meeting_spec_id=spec.id,
                jicoo_event_type_id=refs.jicoo_event_type_id,
                jicoo_booking_uid=booking.uid,
                jicoo_status=JicooStatus.REQUESTED,
                jicoo_conferencing_url=booking.url,
            )
            record.commit_state = CommitState.DONE
            record.reply_text = None
            self.store.upsert(record)
            return CommitResult(record=record, message="Booking request was created.")
        except JicooApiError as exc:
            record = self._require_record(meeting_spec_id)
            record.commit_state = CommitState.FAILED
            if exc.status_code == 409:
                record.external_refs.error_message = "選ばれた日時は既に埋まっています。候補を見直してください。"
            else:
                record.external_refs.jicoo_status = JicooStatus.FAILED
                record.external_refs.error_message = exc.message
            self.store.upsert(record)
            return CommitResult(record=record, message=record.external_refs.error_message or exc.message)
        finally:
            lock.release()

    async def apply_webhook(self, booking_uid: str, event_type: str, booking: JicooBooking) -> MeetingRecord:
        record = self.store.find_by_booking_uid(booking_uid)
        if record is None:
            raise KeyError(f"Booking uid not found: {booking_uid}")

        if event_type == "host_booking_request_accepted":
            record.external_refs.jicoo_status = JicooStatus.CONFIRMED
            record.external_refs.jicoo_conferencing_url = booking.url
            record.reply_text = self._build_reply(record)
        elif event_type == "host_booking_request_declined":
            record.external_refs.jicoo_status = JicooStatus.CANCELLED
            record.reply_text = None

        self.store.upsert(record)
        return record

    async def poll_requested(self) -> list[MeetingRecord]:
        updated: list[MeetingRecord] = []
        for record in self.store.requested_records():
            uid = record.external_refs.jicoo_booking_uid
            if not uid:
                continue
            booking = await self.client.get_booking(uid)
            mapped = self._map_status(booking.status)
            if mapped == record.external_refs.jicoo_status:
                continue
            record.external_refs.jicoo_status = mapped
            record.external_refs.jicoo_conferencing_url = booking.url
            record.reply_text = self._build_reply(record) if mapped == JicooStatus.CONFIRMED else None
            self.store.upsert(record)
            updated.append(record)
        return updated

    async def available_schedules(self, meeting_spec_id: str) -> list[AvailableSchedule]:
        record = self._require_record(meeting_spec_id)
        start = record.meeting_spec.start_datetime
        return await self.client.available_schedules(
            event_type_id=record.external_refs.jicoo_event_type_id,
            period_start=start,
            period_end=start + timedelta(days=7),
        )

    def _require_record(self, meeting_spec_id: str) -> MeetingRecord:
        record = self.store.get(meeting_spec_id)
        if record is None:
            raise KeyError(f"MeetingSpec not found: {meeting_spec_id}")
        return record

    def _matching_booking(
        self,
        bookings: list[JicooBooking],
        record: MeetingRecord,
    ) -> JicooBooking | None:
        spec = record.meeting_spec
        for booking in bookings:
            if booking.startedAt and booking.startedAt != spec.start_datetime:
                continue
            if booking.email and str(booking.email) != str(spec.counterparty.email):
                continue
            return booking
        return None

    def _map_status(self, status: str) -> JicooStatus:
        return {
            "request": JicooStatus.REQUESTED,
            "open": JicooStatus.CONFIRMED,
            "cancel": JicooStatus.CANCELLED,
        }.get(status, JicooStatus.FAILED)

    def _build_reply(self, record: MeetingRecord) -> str:
        spec = record.meeting_spec
        url = record.external_refs.jicoo_conferencing_url or ""
        return (
            f"{spec.counterparty.name}様\n\n"
            f"日程のご調整ありがとうございます。\n"
            f"以下の内容で確定いたしました。\n\n"
            f"件名: {spec.title}\n"
            f"日時: {spec.start_datetime.isoformat()} - {spec.end_datetime.isoformat()} "
            f"({spec.timezone})\n"
            f"URL: {url}\n\n"
            f"当日はよろしくお願いいたします。"
        )
