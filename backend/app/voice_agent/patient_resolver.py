"""Normalize spoken/DTMF Patient IDs and resolve against existing PostgreSQL Patient table."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.models.patient import Patient
from app.voice_agent.config import ensure_demo_mode_allowed

_SPOKEN_WORD_MAP = {
    "dash": "-",
    "hyphen": "-",
    "minus": "-",
    "space": "",
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}


def normalize_patient_code(raw: str) -> str:
    """Normalize spoken character-by-character or keypad input to canonical Patient.patient_code.

    Examples:
        'h p dash k 6 6 z 7 s' -> 'HP-K66Z7S'
        'HP K66Z7S'            -> 'HP-K66Z7S'
        'hp-7k9m2p.'           -> 'HP-7K9M2P'
        'HP1001'               -> 'HP1001'
    """
    tokens = re.findall(r"[A-Za-z0-9-]+", (raw or "").strip())
    mapped = [_SPOKEN_WORD_MAP.get(tok.lower(), tok.upper()) for tok in tokens]
    compact = "".join(mapped)
    compact = re.sub(r"[^A-Z0-9-]", "", compact)
    # Match Health Passport's HP-XXXXXX generated format when caller omits the dash.
    if re.fullmatch(r"HP[A-Z0-9]{6}", compact):
        return f"{compact[:2]}-{compact[2:]}"
    return compact


def resolve_patient_by_code(db: Session, raw_code: str) -> Patient | None:
    """Look up an existing registered Patient strictly inside demonstration mode.

    Never leaks other patient identities or matches partial substrings.
    """
    ensure_demo_mode_allowed()
    code = normalize_patient_code(raw_code)
    if not code or len(code) < 3 or len(code) > 24:
        return None

    patient = db.query(Patient).filter(Patient.patient_code == code).first()
    if patient is None and "-" in code:
        # Handle codes stored without a hyphen (e.g. HP1001).
        patient = db.query(Patient).filter(Patient.patient_code == code.replace("-", "")).first()
    return patient
