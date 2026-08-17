from __future__ import annotations

import hashlib
import hmac


def verify_signature(body: bytes, signature_header: str | None, secret: str) -> bool:
    if not secret:
        return True
    if not signature_header:
        return False

    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    candidates = _signature_candidates(signature_header)
    return any(hmac.compare_digest(expected, candidate) for candidate in candidates)


def _signature_candidates(header: str) -> list[str]:
    values: list[str] = []
    for part in header.split(","):
        part = part.strip()
        if "=" in part:
            key, value = part.split("=", 1)
            if key.strip() in {"v1", "sha256", "signature"}:
                values.append(value.strip())
        else:
            values.append(part)
    return values
