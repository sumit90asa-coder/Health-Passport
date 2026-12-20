from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str
    code: str = "error"


class HealthResponse(BaseModel):
    status: str
    database: str
    environment: str
