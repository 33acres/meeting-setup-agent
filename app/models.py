from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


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
