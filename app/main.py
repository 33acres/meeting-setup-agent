from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.jicoo import JicooClient
from app.models import JicooBooking, MeetingSpecCreate, ScheduleUpdate
from app.service import MeetingService
from app.settings import settings
from app.store import JsonStore
from app.webhook import verify_signature

app = FastAPI(title="Meeting Setup Agent")
store = JsonStore(settings.data_file, settings.jicoo_event_type_id)
service = MeetingService(store, JicooClient(settings))

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index() -> HTMLResponse:
    html = _render_index()
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store, max-age=0",
        },
    )


def _render_index() -> str:
    template = settings.static_dir.joinpath("index.html").read_text(encoding="utf-8")
    styles = settings.static_dir.joinpath("styles.css").read_text(encoding="utf-8")
    script = settings.static_dir.joinpath("app.js").read_text(encoding="utf-8")
    return (
        template.replace('<link rel="stylesheet" href="/static/styles.css" />', f"<style>{styles}</style>")
        .replace('<script src="/static/app.js"></script>', f"<script>{script}</script>")
    )


@app.get("/api/meeting-specs")
async def list_meeting_specs() -> list[dict[str, Any]]:
    return [record.model_dump(mode="json") for record in store.list_records()]


@app.post("/api/meeting-specs")
async def create_meeting_spec(body: MeetingSpecCreate) -> dict[str, Any]:
    meeting_spec_id = store.next_meeting_spec_id()
    record = body.to_record(
        meeting_spec_id=meeting_spec_id,
        event_type_id=settings.jicoo_event_type_id,
        default_counterparty_email=settings.default_counterparty_email,
    )
    return store.create(record).model_dump(mode="json")


@app.get("/api/meeting-specs/{meeting_spec_id}")
async def get_meeting_spec(meeting_spec_id: str) -> dict[str, Any]:
    record = store.get(meeting_spec_id)
    if record is None:
        raise HTTPException(status_code=404, detail="MeetingSpec not found")
    return record.model_dump(mode="json")


@app.post("/api/meeting-specs/{meeting_spec_id}/commit")
async def commit_meeting_spec(meeting_spec_id: str) -> dict[str, Any]:
    try:
        result = await service.commit(meeting_spec_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return result.model_dump(mode="json")


@app.get("/api/meeting-specs/{meeting_spec_id}/available-schedules")
async def available_schedules(meeting_spec_id: str) -> dict[str, Any]:
    try:
        schedules = await service.available_schedules(meeting_spec_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"schedules": [schedule.model_dump(mode="json") for schedule in schedules]}


@app.patch("/api/meeting-specs/{meeting_spec_id}/schedule")
async def update_schedule(meeting_spec_id: str, body: ScheduleUpdate) -> dict[str, Any]:
    try:
        record = store.update_schedule(meeting_spec_id, body.started_at)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return record.model_dump(mode="json")


@app.post("/api/jicoo/webhook")
async def jicoo_webhook(request: Request) -> dict[str, Any]:
    body = await request.body()
    signature = request.headers.get("Jicoo-Webhook-Signature")
    if not verify_signature(body, signature, settings.jicoo_webhook_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    payload = await request.json()
    event_type = payload.get("event") or payload.get("type")
    booking_payload = payload.get("booking") or payload.get("data") or {}
    booking = JicooBooking.model_validate(booking_payload)

    try:
        record = await service.apply_webhook(booking.uid, event_type, booking)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return record.model_dump(mode="json")


@app.post("/api/jicoo/poll")
async def poll_jicoo() -> dict[str, Any]:
    updated = await service.poll_requested()
    return {"updated": [record.model_dump(mode="json") for record in updated]}
