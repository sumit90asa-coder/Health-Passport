"""Isolated server-side call session manager with TTL expiration and cleanup."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

from app.voice_agent.config import get_calling_config

CallStage = Literal[
    "language_select",
    "awaiting_patient_id",
    "confirming_patient_id",
    "ready",
    "ended",
]


@dataclass
class CallTurn:
    role: Literal["caller", "agent"]
    text: str
    language: str


@dataclass
class CallSession:
    call_sid: str
    language: str = "en"
    stage: CallStage = "language_select"
    pending_patient_code: str | None = None
    patient_id: uuid.UUID | None = None
    patient_code: str | None = None
    id_retries: int = 0
    silence_count: int = 0
    last_answer_en: str | None = None
    last_answer_spoken: str | None = None
    last_citations: list[dict] = field(default_factory=list)
    history: list[CallTurn] = field(default_factory=list)
    created_at: float = field(default_factory=time.monotonic)
    updated_at: float = field(default_factory=time.monotonic)
    expires_at: float = field(default_factory=lambda: time.monotonic() + 900)
    # Minimal flag for safe barge-in/interruption tracking.
    active_response_id: int = 0

    def is_expired(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        return self.stage == "ended" or t >= self.expires_at

    def add_turn(self, role: Literal["caller", "agent"], text: str) -> None:
        self.history.append(CallTurn(role=role, text=text, language=self.language))
        # Keep history bounded in memory.
        if len(self.history) > 24:
            self.history = self.history[-24:]
        self.updated_at = time.monotonic()

    def next_response_id(self) -> int:
        self.active_response_id += 1
        return self.active_response_id


class CallSessionManager:
    """Thread-safe in-memory call session store (never caches patient data across calls)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, CallSession] = {}

    def create(self, call_sid: str) -> CallSession:
        ttl = get_calling_config().session_ttl_seconds
        now = time.monotonic()
        with self._lock:
            self._purge_expired_locked(now)
            session = CallSession(
                call_sid=call_sid,
                created_at=now,
                updated_at=now,
                expires_at=now + ttl,
            )
            self._sessions[call_sid] = session
            return session

    def get(self, call_sid: str) -> CallSession | None:
        now = time.monotonic()
        with self._lock:
            self._purge_expired_locked(now)
            session = self._sessions.get(call_sid)
            if session is None or session.is_expired(now):
                self._sessions.pop(call_sid, None)
                return None
            return session

    def end(self, call_sid: str) -> None:
        """Securely wipe session context, history, and patient reference on call end."""
        with self._lock:
            session = self._sessions.pop(call_sid, None)
            if session is not None:
                session.stage = "ended"
                session.patient_id = None
                session.patient_code = None
                session.pending_patient_code = None
                session.history.clear()
                session.last_citations.clear()
                session.last_answer_en = None
                session.last_answer_spoken = None

    def _purge_expired_locked(self, now: float) -> None:
        expired = [sid for sid, sess in self._sessions.items() if sess.is_expired(now)]
        for sid in expired:
            self._sessions.pop(sid, None)


session_manager = CallSessionManager()
