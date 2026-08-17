from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from app.models import AvailableSchedule, JicooApiError, JicooBooking, MeetingSpec
from app.settings import Settings


class JicooClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._team_header_value: str | None = settings.jicoo_team or None
        self._event_type_cache: dict[str, ResolvedEventType] = {}

    async def list_bookings(
        self,
        *,
        event_type_id: str,
        started_at: datetime,
        email: str,
    ) -> list[JicooBooking]:
        event_type = await self._resolve_event_type(event_type_id)
        payload = await self._request(
            "GET",
            "/v1/bookings",
            params={
                "eventTypeId": event_type.event_type_id,
                "startedAt": _jicoo_datetime(started_at),
                "email": email,
            },
        )
        items = payload.get("bookings") or payload.get("data") or payload.get("items") or []
        return [JicooBooking.model_validate(item) for item in items]

    async def create_booking(self, *, event_type_id: str, meeting_spec: MeetingSpec) -> JicooBooking:
        event_type = await self._resolve_event_type(event_type_id)
        payload = await self._request(
            "POST",
            "/v1/bookings",
            json={
                "eventTypeId": event_type.event_type_id,
                "timeZone": meeting_spec.timezone,
                "startedAt": _jicoo_datetime(meeting_spec.start_datetime),
                "email": str(meeting_spec.counterparty.email),
                "name": meeting_spec.title,
                "locationId": event_type.location_id,
            },
        )
        booking_payload = payload.get("booking") or payload.get("data") or payload
        return JicooBooking.model_validate(booking_payload)

    async def available_schedules(
        self,
        *,
        event_type_id: str,
        period_start: datetime,
        period_end: datetime,
    ) -> list[AvailableSchedule]:
        event_type = await self._resolve_event_type(event_type_id)
        payload = await self._request(
            "GET",
            f"/v1/event_types/{event_type.event_type_id}/available_schedules",
            params={
                "periodStart": _jicoo_datetime(period_start),
                "periodEnd": _jicoo_datetime(period_end),
            },
        )
        items = payload.get("data") or []
        schedules: list[AvailableSchedule] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            schedules.append(
                AvailableSchedule(
                    started_at=datetime.fromisoformat(item["startedAt"]),
                    remaining_capacity=int(item.get("remainingCapacity") or 0),
                )
            )
        return schedules

    async def get_booking(self, uid: str) -> JicooBooking:
        payload = await self._request("GET", f"/v1/bookings/{uid}")
        booking_payload = payload.get("booking") or payload.get("data") or payload
        return JicooBooking.model_validate(booking_payload)

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self.settings.jicoo_api_key:
            raise JicooApiError(401, "JICOO_API_KEY is not configured")

        headers = kwargs.pop("headers", {})
        headers["X-Jicoo-Api-Key"] = self.settings.jicoo_api_key
        headers["X-Jicoo-Team"] = await self._get_team_header_value()
        headers["Accept"] = "application/json"
        if "json" in kwargs:
            headers["Content-Type"] = "application/json"

        async with httpx.AsyncClient(base_url=self.settings.jicoo_base_url, timeout=20) as client:
            response = await client.request(method, path, headers=headers, **kwargs)

        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"errorMessage": response.text}
            message = payload.get("errorMessage") or payload.get("message") or response.text
            raise JicooApiError(response.status_code, message, payload)

        return response.json()

    async def _get_team_header_value(self) -> str:
        if self._team_header_value:
            return self._team_header_value

        async with httpx.AsyncClient(base_url=self.settings.jicoo_base_url, timeout=20) as client:
            response = await client.get(
                "/v1/organization_team",
                headers={
                    "X-Jicoo-Api-Key": self.settings.jicoo_api_key,
                    "Accept": "application/json",
                },
            )

        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"errorMessage": response.text}
            message = payload.get("errorMessage") or payload.get("message") or response.text
            raise JicooApiError(response.status_code, message, payload)

        payload = response.json().get("data") or {}
        team = payload.get("slug") or payload.get("uid")
        if not team:
            raise JicooApiError(400, "Jicoo organization team was not found")

        self._team_header_value = team
        return team

    async def _resolve_event_type(self, value: str) -> ResolvedEventType:
        if value in self._event_type_cache:
            return self._event_type_cache[value]

        try:
            payload = await self._request("GET", f"/v1/event_types/{value}")
            event_type = _event_type_from_payload(payload)
        except JicooApiError as exc:
            if exc.status_code != 404:
                raise
            payload = await self._request("GET", "/v1/event_types")
            event_type = _match_event_type(payload, value)

        self._event_type_cache[value] = event_type
        self._event_type_cache[event_type.event_type_id] = event_type
        if event_type.slug:
            self._event_type_cache[event_type.slug] = event_type
        return event_type


@dataclass(frozen=True)
class ResolvedEventType:
    event_type_id: str
    location_id: str
    slug: str | None = None


def _jicoo_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        return value.isoformat(timespec="milliseconds")
    utc_value = value.astimezone(UTC)
    return utc_value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _event_type_from_payload(payload: dict[str, Any]) -> ResolvedEventType:
    item = payload.get("data") or payload
    if not isinstance(item, dict):
        raise JicooApiError(400, "Jicoo event type response was invalid")
    return _event_type_from_item(item)


def _match_event_type(payload: dict[str, Any], value: str) -> ResolvedEventType:
    items = payload.get("data") or payload.get("eventTypes") or payload.get("items") or []
    if not isinstance(items, list):
        raise JicooApiError(400, "Jicoo event type list response was invalid")
    for item in items:
        if not isinstance(item, dict):
            continue
        candidates = {item.get("uid"), item.get("eventTypeId"), item.get("id"), item.get("slug")}
        if value in candidates:
            return _event_type_from_item(item)
    raise JicooApiError(404, f"Jicoo event type was not found: {value}")


def _event_type_from_item(item: dict[str, Any]) -> ResolvedEventType:
    event_type_id = item.get("eventTypeId") or item.get("uid") or item.get("id")
    locations = item.get("locations") or []
    location_id = None
    if isinstance(locations, list) and locations:
        first = locations[0]
        if isinstance(first, dict):
            location_id = first.get("locationId") or first.get("id")
    if not event_type_id:
        raise JicooApiError(400, "Jicoo event type id was not found")
    if not location_id:
        raise JicooApiError(400, "Jicoo event type locationId was not found")
    return ResolvedEventType(
        event_type_id=str(event_type_id),
        location_id=str(location_id),
        slug=str(item["slug"]) if item.get("slug") else None,
    )
