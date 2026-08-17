from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()


class Settings(BaseModel):
    jicoo_api_key: str = os.getenv("JICOO_API_KEY", "")
    jicoo_event_type_id: str = os.getenv("JICOO_EVENT_TYPE_ID", "demo-event-type")
    jicoo_webhook_secret: str = os.getenv("JICOO_WEBHOOK_SECRET", "")
    jicoo_base_url: str = os.getenv("JICOO_BASE_URL", "https://api.jicoo.com")
    data_file: Path = Path(os.getenv("DATA_FILE", "data/store.json"))


settings = Settings()
