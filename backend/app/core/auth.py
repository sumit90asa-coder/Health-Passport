"""Patient session authentication with isolated development-mode fallback."""

from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import generate_patient_code, hash_session_token
from app.db.session import get_db
from app.models.patient import Patient
from app.models.session import UserSession


def extract_bearer_token(
    authorization: str | None = Header(default=None),
    session_token: str | None = Query(default=None),
) -> str | None:
    if authorization:
        scheme, _, creds = authorization.partition(" ")
        if scheme.lower() == "bearer" and creds.strip():
            return creds.strip()
    if session_token and session_token.strip():
        return session_token.strip()
    return None


def resolve_active_session(db: Session, raw_token: str) -> UserSession:
    token_hash = hash_session_token(raw_token)
    session = (
        db.query(UserSession)
        .options(joinedload(UserSession.patient))
        .filter(UserSession.token_hash == token_hash)
        .first()
    )
    if session is None or not session.is_active():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please sign in again.",
        )
    return session


def get_optional_session(
    db: Session = Depends(get_db),
    token: str | None = Depends(extract_bearer_token),
) -> UserSession | None:
    if token is None:
        return None
    return resolve_active_session(db, token)


def get_current_patient(
    db: Session = Depends(get_db),
    token: str | None = Depends(extract_bearer_token),
    x_patient_email: str | None = Header(default=None),
    x_patient_name: str | None = Header(default=None),
    viewer: str | None = Query(default=None),
) -> Patient:
    if token is not None:
        return resolve_active_session(db, token).patient

    settings = get_settings()
    if settings.app_env.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    email = (x_patient_email or viewer or settings.dev_default_patient_email).strip().lower()
    name = (x_patient_name or settings.dev_default_patient_name).strip()

    patient = db.query(Patient).filter(Patient.email == email).first()
    if patient is None:
        patient = Patient(name=name, email=email, patient_code=generate_patient_code())
        db.add(patient)
        try:
            db.commit()
            db.refresh(patient)
        except IntegrityError:
            db.rollback()
            patient = db.query(Patient).filter(Patient.email == email).one()
    return patient


def get_optional_patient(
    db: Session = Depends(get_db),
    token: str | None = Depends(extract_bearer_token),
    x_patient_email: str | None = Header(default=None),
    x_patient_name: str | None = Header(default=None),
    viewer: str | None = Query(default=None),
) -> Patient | None:
    """Resolve authenticated/dev patient when available, or None for anonymous public-link viewers."""
    if token is not None:
        return resolve_active_session(db, token).patient
    if get_settings().app_env.lower() == "production":
        return None
    return get_current_patient(db, None, x_patient_email, x_patient_name, viewer)
