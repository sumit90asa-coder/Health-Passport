"""Replaceable telephony adapter (Exotel AgentStream compatible)."""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from app.voice_agent.config import get_calling_config


@dataclass(frozen=True)
class IncomingCallEvent:
    call_sid: str
    from_number: str
    to_number: str
    provider: str = "exotel"


def verify_webhook_secret(provided_secret: str | None) -> bool:
    """Constant-time webhook token verification when CALLING_WEBHOOK_SECRET is configured."""
    expected = get_calling_config().webhook_secret
    if not expected:
        # In demo/dev without a configured secret, allow local webhook tests.
        return not get_calling_config().is_production
    if not provided_secret:
        return False
    return hmac.compare_digest(provided_secret.strip(), expected)


def build_exotel_stream_response(call_sid: str, stream_wss_url: str) -> dict:
    """Return provider-neutral Exotel AgentStream metadata for incoming call webhook."""
    return {
        "provider": "exotel",
        "call_sid": call_sid,
        "stream_url": stream_wss_url,
        "audio_format": {"encoding": "pcm_s16le", "sample_rate": 8000, "channels": 1},
    }
