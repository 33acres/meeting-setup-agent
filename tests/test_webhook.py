from __future__ import annotations

import hashlib
import hmac

from app.webhook import verify_signature


def test_verify_signature_accepts_valid_v1_signature():
    body = b'{"event":"host_booking_request_accepted"}'
    secret = "secret"
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert verify_signature(body, f"t=1,v1={digest}", secret)


def test_verify_signature_rejects_invalid_signature():
    body = b'{"event":"host_booking_request_accepted"}'

    assert not verify_signature(body, "v1=bad", "secret")
