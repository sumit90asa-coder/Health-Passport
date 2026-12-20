import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=6, max_length=128)
    date_of_birth: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=40)
    blood_group: str | None = Field(default=None, max_length=16)
    allergies: str | None = Field(default=None, max_length=1000)
    emergency_contact: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class PatientProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    date_of_birth: str | None = Field(default=None, max_length=32)
    phone: str | None = Field(default=None, max_length=40)
    blood_group: str | None = Field(default=None, max_length=16)
    allergies: str | None = Field(default=None, max_length=1000)
    emergency_contact: str | None = Field(default=None, max_length=200)


class PatientProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_code: str
    name: str
    email: str
    date_of_birth: str | None = None
    phone: str | None = None
    blood_group: str | None = None
    allergies: str | None = None
    emergency_contact: str | None = None
    created_at: datetime
    is_authenticated_session: bool = False


class AuthSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: PatientProfileResponse


class SessionInfoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_agent: str | None = None
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    is_active: bool
    is_current: bool
