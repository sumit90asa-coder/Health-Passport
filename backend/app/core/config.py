from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    database_url: str = (
        "postgresql+psycopg://health_passport:health_passport@localhost:5432/health_passport"
    )
    storage_dir: str = str(Path(__file__).resolve().parents[3] / "storage")
    max_upload_size_mb: int = 15
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Development-only identity (NOT production authentication)
    dev_default_patient_email: str = "demo.patient@example.invalid"
    dev_default_patient_name: str = "Alex Rivera (Synthetic)"

    # OCR
    ocr_enabled: bool = True
    ocr_engine: str = "paddleocr"
    ocr_min_text_chars: int = 40
    ocr_lang: str = "en"
    deepseek_ocr_model: str = "deepseek-ai/DeepSeek-OCR"
    deepseek_ocr_api_url: str = ""
    deepseek_ocr_api_url: str = ""

    # Replaceable LLM provider (leave empty to use deterministic fallback)
    llm_provider: str = "none"
    llm_api_key: str = ""
    llm_model: str = ""

    # Hybrid handwriting OCR (cloud providers strictly opt-in; never exposed to frontend)
    allow_cloud_ocr: bool = False
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-3.8-flash"
    google_vision_api_key: str = ""
    handwriting_confidence_threshold: float = 0.80

    # Sarvam AI speech-to-text (Saaras v4 remote API; never exposed to frontend)
    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str = "transcribe"
    sarvam_stt_hinglish_mode: str = "codemix"
    stt_max_seconds: int = 30
    stt_timeout_seconds: float = 25.0

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        raw = Path(self.storage_dir)
        if raw.is_absolute():
            return raw.resolve()
        # Resolve relative paths against project root (health-passport/) instead of backend/.
        repo_root = Path(__file__).resolve().parents[3]
        return (repo_root / raw).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
