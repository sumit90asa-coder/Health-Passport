import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_patient, get_optional_session
from app.core.security import (
    generate_patient_code,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.db.session import get_db
from app.models.patient import Patient
from app.models.session import UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    PatientProfileResponse,
    PatientProfileUpdate,
    RegisterRequest,
    SessionInfoResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])
_SESSION_DURATION_DAYS = 7


def _normalize_optional(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    return cleaned or None


def _serialize_profile(patient: Patient, is_authenticated: bool) -> PatientProfileResponse:
    return PatientProfileResponse(
        id=patient.id,
        patient_code=patient.patient_code,
        name=patient.name,
        email=patient.email,
        date_of_birth=patient.date_of_birth,
        phone=patient.phone,
        blood_group=patient.blood_group,
        allergies=patient.allergies,
        emergency_contact=patient.emergency_contact,
        created_at=patient.created_at,
        is_authenticated_session=is_authenticated,
    )


def _create_session(
    db: Session, patient: Patient, user_agent: str | None
) -> tuple[UserSession, str]:
    raw_token = generate_session_token()
    now = datetime.now(timezone.utc)
    session = UserSession(
        patient_id=patient.id,
        token_hash=hash_session_token(raw_token),
        user_agent=(user_agent or "")[:250] or None,
        expires_at=now + timedelta(days=_SESSION_DURATION_DAYS),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session, raw_token


def _unique_patient_code(db: Session) -> str:
    for _ in range(10):
        code = generate_patient_code()
        if db.query(Patient).filter(Patient.patient_code == code).first() is None:
            return code
    return generate_patient_code()


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def register_patient(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    user_agent: str | None = Header(default=None),
) -> AuthSessionResponse:
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Full name must be at least 2 characters.")

    existing = db.query(Patient).filter(Patient.email == email).first()
    if existing is not None and existing.password_hash is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    pw_hash = hash_password(payload.password)
    if existing is not None:
        existing.name = name
        existing.password_hash = pw_hash
        existing.date_of_birth = _normalize_optional(payload.date_of_birth)
        existing.phone = _normalize_optional(payload.phone)
        existing.blood_group = _normalize_optional(payload.blood_group)
        existing.allergies = _normalize_optional(payload.allergies)
        existing.emergency_contact = _normalize_optional(payload.emergency_contact)
        patient = existing
    else:
        patient = Patient(
            patient_code=_unique_patient_code(db),
            name=name,
            email=email,
            password_hash=pw_hash,
            date_of_birth=_normalize_optional(payload.date_of_birth),
            phone=_normalize_optional(payload.phone),
            blood_group=_normalize_optional(payload.blood_group),
            allergies=_normalize_optional(payload.allergies),
            emergency_contact=_normalize_optional(payload.emergency_contact),
        )
        db.add(patient)

    db.commit()
    db.refresh(patient)

    session, raw_token = _create_session(db, patient, user_agent)
    return AuthSessionResponse(
        access_token=raw_token,
        expires_at=session.expires_at,
        user=_serialize_profile(patient, is_authenticated=True),
    )


@router.post("/login", response_model=AuthSessionResponse)
def login_patient(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    user_agent: str | None = Header(default=None),
) -> AuthSessionResponse:
    email = payload.email.strip().lower()
    patient = db.query(Patient).filter(Patient.email == email).first()
    if (
        patient is None
        or patient.password_hash is None
        or not verify_password(payload.password, patient.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    session, raw_token = _create_session(db, patient, user_agent)
    return AuthSessionResponse(
        access_token=raw_token,
        expires_at=session.expires_at,
        user=_serialize_profile(patient, is_authenticated=True),
    )


@router.post("/logout")
def logout_patient(
    db: Session = Depends(get_db),
    session: UserSession | None = Depends(get_optional_session),
) -> dict[str, str]:
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=PatientProfileResponse)
def get_my_profile(
    patient: Patient = Depends(get_current_patient),
    session: UserSession | None = Depends(get_optional_session),
) -> PatientProfileResponse:
    return _serialize_profile(patient, is_authenticated=session is not None)


@router.patch("/me", response_model=PatientProfileResponse)
def update_my_profile(
    payload: PatientProfileUpdate,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    session: UserSession | None = Depends(get_optional_session),
) -> PatientProfileResponse:
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates and updates["name"] is not None:
        cleaned_name = updates["name"].strip()
        if len(cleaned_name) < 2:
            raise HTTPException(status_code=422, detail="Name must be at least 2 characters.")
        patient.name = cleaned_name
    for field in ("date_of_birth", "phone", "blood_group", "allergies", "emergency_contact"):
        if field in updates:
            setattr(patient, field, _normalize_optional(updates[field]))

    db.commit()
    db.refresh(patient)
    return _serialize_profile(patient, is_authenticated=session is not None)


@router.get("/sessions", response_model=list[SessionInfoResponse])
def list_my_sessions(
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    current_session: UserSession | None = Depends(get_optional_session),
) -> list[SessionInfoResponse]:
    if current_session is None:
        return []
    rows = (
        db.query(UserSession)
        .filter(UserSession.patient_id == patient.id)
        .order_by(UserSession.created_at.desc())
        .all()
    )
    return [
        SessionInfoResponse(
            id=row.id,
            user_agent=row.user_agent,
            created_at=row.created_at,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
            is_active=row.is_active(),
            is_current=row.id == current_session.id,
        )
        for row in rows
    ]


@router.delete("/sessions/{session_id}")
def revoke_my_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    patient: Patient = Depends(get_current_patient),
    current_session: UserSession | None = Depends(get_optional_session),
) -> dict[str, str]:
    if current_session is None:
        raise HTTPException(status_code=401, detail="Authentication required.")
    target = (
        db.query(UserSession)
        .filter(UserSession.id == session_id, UserSession.patient_id == patient.id)
        .first()
    )
    if target is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if target.revoked_at is None:
        target.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": "revoked"}
