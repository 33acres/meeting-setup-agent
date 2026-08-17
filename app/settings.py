from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


def normalize_event_type_id(value: str) -> str:
    candidate = value.strip()
    if not candidate:
        return candidate

    parsed = urlparse(candidate)
    if not parsed.scheme or not parsed.netloc:
        return candidate

    parts = [part for part in parsed.path.split("/") if part]
    if "e" in parts:
        index = parts.index("e")
        if index + 1 < len(parts):
            return parts[index + 1]
    return parts[-1] if parts else candidate


class Settings(BaseModel):
    jicoo_api_key: str = os.getenv("JICOO_API_KEY", "")
    jicoo_event_type_id: str = normalize_event_type_id(
        os.getenv("JICOO_EVENT_TYPE_ID", "demo-event-type")
    )
    jicoo_team: str = os.getenv("JICOO_TEAM", "")
    jicoo_webhook_secret: str = os.getenv("JICOO_WEBHOOK_SECRET", "")
    jicoo_base_url: str = os.getenv("JICOO_BASE_URL", "https://api.jicoo.com")
    data_file: Path = Path(os.getenv("DATA_FILE", "data/store.json"))
    static_dir: Path = Path(os.getenv("STATIC_DIR", "static"))
    default_counterparty_email: str = os.getenv(
        "DEFAULT_COUNTERPARTY_EMAIL",
        "no-reply@example.com",
    )


settings = Settings()
