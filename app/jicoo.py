from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from app.models import JicooApiError, JicooBooking, MeetingSpec
from app.settings import Settings


class JicooClient:
    def __init__(self, settings: Settings):
        self.settings = settings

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
                "startedAt": started_at.isoformat(),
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
                "startedAt": meeting_spec.start_datetime.isoformat(),
                "endedAt": meeting_spec.end_datetime.isoformat(),
                "timezone": meeting_spec.timezone,
                "name": meeting_spec.title,
                "guests": [
                    {
                        "name": meeting_spec.counterparty.name,
                        "email": str(meeting_spec.counterparty.email),
                    }
                ],
            },
        )
        booking_payload = payload.get("booking") or payload
        return JicooBooking.model_validate(booking_payload)

    async def get_booking(self, uid: str) -> JicooBooking:
        payload = await self._request("GET", f"/v1/bookings/{uid}")
        booking_payload = payload.get("booking") or payload
        return JicooBooking.model_validate(booking_payload)

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        if not self.settings.jicoo_api_key:
            raise JicooApiError(401, "JICOO_API_KEY is not configured")

        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self.settings.jicoo_api_key}"
        headers["Accept"] = "application/json"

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
