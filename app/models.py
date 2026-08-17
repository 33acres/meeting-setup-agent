from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ConfirmationStatus(StrEnum):
    CANDIDATE = "CANDIDATE"
    CONFIRMED = "CONFIRMED"
    AMBIGUOUS = "AMBIGUOUS"


class JicooStatus(StrEnum):
    NOT_CREATED = "NOT_CREATED"
    REQUESTED = "REQUESTED"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class CommitState(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"


class Evidence(BaseModel):
    quote: str
    reason: str
    source: str | None = None


class Counterparty(BaseModel):
    name: str
    email: EmailStr


class MeetingSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    counterparty: Counterparty
    start_datetime: datetime
    end_datetime: datetime
    timezone: str = "Asia/Tokyo"
    confirmation_status: ConfirmationStatus = ConfirmationStatus.CANDIDATE
    candidates: list[datetime] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class ExternalRefs(BaseModel):
    meeting_spec_id: str
    jicoo_event_type_id: str
    jicoo_booking_uid: str | None = None
    jicoo_status: JicooStatus = JicooStatus.NOT_CREATED
    jicoo_conferencing_url: str | None = None
    error_message: str | None = None


class MeetingRecord(BaseModel):
    meeting_spec: MeetingSpec
    external_refs: ExternalRefs
    commit_state: CommitState = CommitState.NOT_STARTED
    reply_text: str | None = None
    updated_at: datetime = Field(default_factory=datetime.now)


class CommitResult(BaseModel):
    record: MeetingRecord
    message: str


class AvailableSchedule(BaseModel):
    started_at: datetime
    remaining_capacity: int


class ScheduleUpdate(BaseModel):
    started_at: datetime


class MeetingSpecCreate(BaseModel):
    title: str
    counterparty_name: str
    counterparty_email: EmailStr
    start_datetime: datetime
    duration_minutes: int = Field(default=30, ge=15, le=240)
    timezone: str = "Asia/Tokyo"
    evidence_quote: str = ""
    evidence_reason: str = ""

    @field_validator("start_datetime")
    @classmethod
    def validate_quarter_hour(cls, value: datetime) -> datetime:
        if value.minute not in {0, 15, 30, 45} or value.second or value.microsecond:
            raise ValueError("start_datetime must be on a 15-minute boundary")
        return value

    def to_record(self, *, meeting_spec_id: str, event_type_id: str) -> MeetingRecord:
        end_datetime = self.start_datetime + timedelta(minutes=self.duration_minutes)
        evidence = []
        if self.evidence_quote or self.evidence_reason:
            evidence.append(
                Evidence(
                    quote=self.evidence_quote or "ユーザー入力",
                    reason=self.evidence_reason or "入力フォームで作成されたMeetingSpec",
                )
            )
        spec = MeetingSpec(
            id=meeting_spec_id,
            title=self.title,
            counterparty=Counterparty(
                name=self.counterparty_name,
                email=self.counterparty_email,
            ),
            start_datetime=self.start_datetime,
            end_datetime=end_datetime,
            timezone=self.timezone,
            candidates=[self.start_datetime],
            evidence=evidence,
        )
        return MeetingRecord(
            meeting_spec=spec,
            external_refs=ExternalRefs(
                meeting_spec_id=meeting_spec_id,
                jicoo_event_type_id=event_type_id,
            ),
            updated_at=datetime.now(UTC),
        )


class JicooBooking(BaseModel):
    model_config = ConfigDict(extra="allow")

    uid: str
    status: str
    url: str | None = None
    name: str | None = None
    startedAt: datetime | None = None
    email: EmailStr | None = None


class JicooApiError(Exception):
    def __init__(self, status_code: int, message: str, payload: dict[str, Any] | None = None):
        self.status_code = status_code
        self.message = message
        self.payload = payload or {}
        super().__init__(f"Jicoo API error {status_code}: {message}")
