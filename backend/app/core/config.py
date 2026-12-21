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

    # Telephone AI Calling Agent (demo Patient ID-only mode strictly disabled in production)
    calling_demo_mode: bool = True
    sarvam_calling_api_key: str = ""
    sarvam_calling_tts_model: str = "bulbul:v3"
    calling_webhook_secret: str = ""
    calling_session_ttl_seconds: int = 900
    calling_max_id_retries: int = 3
    calling_public_base_url: str = ""
    exotel_account_sid: str = ""
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_phone_number: str = ""

    # Twilio Programmable Voice + Media Streams (local ngrok demo)
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    twilio_webhook_base_url: str = ""
    twilio_webhook_path: str = "/api/v1/voice-agent/twilio/incoming"
    twilio_media_stream_path: str = "/api/v1/voice-agent/twilio/stream"
    twilio_validate_signature: bool = True
    # Explicit local-only opt-in for Twilio Try out Voice sandbox webhooks that omit X-Twilio-Signature.
    # Strictly ignored when APP_ENV=production or CALLING_DEMO_MODE=false.
    twilio_allow_unsigned_demo: bool = False
    # Use turn-by-turn TwiML <Gather input="dtmf speech"> (works on free Twilio Trial accounts).
    # Set false on upgraded accounts to use bidirectional <Connect><Stream> Media Streams.
    twilio_use_gather_mode: bool = True
    twilio_allowed_countries: str = "IN,US"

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
