from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from app.models import JicooApiError, JicooBooking, MeetingSpec
from app.settings import Settings


class JicooClient:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._team_header_value: str | None = settings.jicoo_team or None

    async def list_bookings(
        self,
        *,
        event_type_id: str,
        started_at: datetime,
        email: str,
    ) -> list[JicooBooking]:
        payload = await self._request(
            "GET",
            "/v1/bookings",
            params={
                "eventTypeId": event_type_id,
                "startedAt": _jicoo_datetime(started_at),
                "email": email,
            },
        )
        items = payload.get("bookings") or payload.get("data") or payload.get("items") or []
        return [JicooBooking.model_validate(item) for item in items]

    async def create_booking(self, *, event_type_id: str, meeting_spec: MeetingSpec) -> JicooBooking:
        payload = await self._request(
            "POST",
            "/v1/bookings",
            json={
                "eventTypeId": event_type_id,
                "timeZone": meeting_spec.timezone,
                "startedAt": _jicoo_datetime(meeting_spec.start_datetime),
                "email": str(meeting_spec.counterparty.email),
                "name": meeting_spec.title,
                "location": None,
            },
        )
        booking_payload = payload.get("booking") or payload.get("data") or payload
        return JicooBooking.model_validate(booking_payload)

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


def _jicoo_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        return value.isoformat(timespec="milliseconds")
    utc_value = value.astimezone(UTC)
    return utc_value.isoformat(timespec="milliseconds").replace("+00:00", "Z")
