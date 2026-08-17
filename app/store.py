from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.models import (
    CommitState,
    Counterparty,
    Evidence,
    ExternalRefs,
    JicooStatus,
    MeetingRecord,
    MeetingSpec,
)


class JsonStore:
    def __init__(self, path: Path, event_type_id: str):
        self.path = path
        self.event_type_id = event_type_id
        self._lock = threading.RLock()
        self._commit_locks: dict[str, threading.Lock] = {}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write_records([self._demo_record()])

    def list_records(self) -> list[MeetingRecord]:
        with self._lock:
            return self._read_records()

    def get(self, meeting_spec_id: str) -> MeetingRecord | None:
        with self._lock:
            return next(
                (record for record in self._read_records() if record.meeting_spec.id == meeting_spec_id),
                None,
            )

    def upsert(self, record: MeetingRecord) -> MeetingRecord:
        with self._lock:
            records = self._read_records()
            for index, existing in enumerate(records):
                if existing.meeting_spec.id == record.meeting_spec.id:
                    record.updated_at = datetime.now(UTC)
                    records[index] = record
                    self._write_records(records)
                    return record
            record.updated_at = datetime.now(UTC)
            records.append(record)
            self._write_records(records)
            return record

    def update_schedule(self, meeting_spec_id: str, started_at: datetime) -> MeetingRecord:
        with self._lock:
            record = self.get(meeting_spec_id)
            if record is None:
                raise KeyError(f"MeetingSpec not found: {meeting_spec_id}")
            duration = record.meeting_spec.end_datetime - record.meeting_spec.start_datetime
            record.meeting_spec.start_datetime = started_at
            record.meeting_spec.end_datetime = started_at + duration
            record.meeting_spec.candidates = [started_at]
            record.external_refs = ExternalRefs(
                meeting_spec_id=record.meeting_spec.id,
                jicoo_event_type_id=self.event_type_id,
            )
            record.commit_state = CommitState.NOT_STARTED
            record.reply_text = None
            return self.upsert(record)

    def create(self, record: MeetingRecord) -> MeetingRecord:
        with self._lock:
            return self.upsert(record)

    def next_meeting_spec_id(self) -> str:
        return f"meeting-{uuid.uuid4().hex[:12]}"

    def find_by_booking_uid(self, booking_uid: str) -> MeetingRecord | None:
        with self._lock:
            return next(
                (
                    record
                    for record in self._read_records()
                    if record.external_refs.jicoo_booking_uid == booking_uid
                ),
                None,
            )

    def requested_records(self) -> list[MeetingRecord]:
        with self._lock:
            return [
                record
                for record in self._read_records()
                if record.external_refs.jicoo_status == JicooStatus.REQUESTED
            ]

    def commit_lock(self, meeting_spec_id: str) -> threading.Lock:
        with self._lock:
            if meeting_spec_id not in self._commit_locks:
                self._commit_locks[meeting_spec_id] = threading.Lock()
            return self._commit_locks[meeting_spec_id]

    def _read_records(self) -> list[MeetingRecord]:
        if not self.path.exists():
            return []
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return [self._normalize_record(MeetingRecord.model_validate(item)) for item in raw]

    def _write_records(self, records: list[MeetingRecord]) -> None:
        payload = [record.model_dump(mode="json") for record in records]
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _demo_record(self) -> MeetingRecord:
        start = datetime.now(UTC).replace(microsecond=0) + timedelta(days=3)
        start = start.replace(hour=1, minute=0, second=0)
        end = start + timedelta(minutes=30)
        spec = MeetingSpec(
            id="demo-meeting-001",
            title="株式会社サンプル 田中様 打ち合わせ",
            counterparty=Counterparty(name="田中 太郎", email="tanaka@example.com"),
            start_datetime=start,
            end_datetime=end,
            timezone="Asia/Tokyo",
            candidates=[start],
            evidence=[
                Evidence(
                    quote="来週水曜の10時でお願いします。",
                    reason="相手が具体的な曜日と時刻に同意しているため",
                    source="conversation:message-12",
                )
            ],
        )
        refs = ExternalRefs(
            meeting_spec_id=spec.id,
            jicoo_event_type_id=self.event_type_id,
        )
        return MeetingRecord(meeting_spec=spec, external_refs=refs)

    def _normalize_record(self, record: MeetingRecord) -> MeetingRecord:
        if (
            record.external_refs.jicoo_event_type_id == "demo-event-type"
            and self.event_type_id != "demo-event-type"
        ):
            record.external_refs.jicoo_event_type_id = self.event_type_id
        return record
