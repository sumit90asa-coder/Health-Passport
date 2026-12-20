"""Isolated development-only patient identity dependency.

shortcut: accepts optional X-Patient-Email / X-Patient-Name headers in development mode
instead of real JWT/session authentication. Replace with verified auth tokens before
any non-local or multi-user deployment.
"""

from fastapi import Depends, Header, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.patient import Patient


def get_current_patient(
    db: Session = Depends(get_db),
    x_patient_email: str | None = Header(default=None),
    x_patient_name: str | None = Header(default=None),
    viewer: str | None = Query(default=None),
) -> Patient:
    settings = get_settings()
    email = (x_patient_email or viewer or settings.dev_default_patient_email).strip().lower()
    name = (x_patient_name or settings.dev_default_patient_name).strip()

    patient = db.query(Patient).filter(Patient.email == email).first()
    if patient is None:
        patient = Patient(name=name, email=email)
        db.add(patient)
        try:
            db.commit()
            db.refresh(patient)
        except IntegrityError:
            db.rollback()
            patient = db.query(Patient).filter(Patient.email == email).one()
    return patient
