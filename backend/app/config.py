"""Muhit o'zgaruvchilari. Maxfiy qiymatlar faqat .env / server muhitida turadi."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://aqillik:aqillik@127.0.0.1:5432/aqillik"
    environment: str = "development"  # development | production
    # Hodisa havolalari shu manzil bilan quriladi (Telegram xabarlarida)
    public_url: str = "http://localhost:8000"
    allowed_hosts: str = "*"

    session_hours: int = 12
    session_idle_minutes: int = 120
    login_max_failures: int = 5
    login_window_minutes: int = 15

    storage_dir: Path = BASE_DIR / "storage"
    models_dir: Path = BASE_DIR / "models"
    frontend_dist: Path = BASE_DIR.parent / "frontend" / "dist"

    max_image_mb: int = 5
    max_video_mb: int = 50
    max_import_mb: int = 5

    # Muddati o'tgan dalil va biometrikani har kuni o'chirish
    auto_retention: bool = True

    # Biometrik shablonlarni shifrlash kaliti (Fernet). Bo'sh bo'lsa ro'yxatga olish o'chiq.
    biometric_key: str = ""
    faceid_provider: str = "auto"  # auto | off
    face_match_max_distance: float = 0.45
    face_liveness_min_score: float = 0.80

    # Kamera "onlayn" hisoblanishi uchun oxirgi heartbeat yoshi (soniya)
    camera_online_seconds: int = 90
    bot_online_seconds: int = 120
    # Shuncha vaqt kadr kelmasa, hodisa ochiladi va Telegramga xabar ketadi
    camera_alert_seconds: int = 180

    # 1C OData (ixtiyoriy). Parol faqat shu yerda turadi.
    onec_org_slug: str = ""
    onec_odata_url: str = ""
    onec_user: str = ""
    onec_password: str = ""
    onec_mapping_file: Path = BASE_DIR / "onec_mapping.json"

    # AI izoh yozuvchi (ixtiyoriy). Bo'sh bo'lsa xulosa server qoidalari bilan tuziladi va saytda shunday yoziladi
    ai_provider: str = ""           # anthropic
    ai_api_key: str = ""
    ai_model: str = "claude-opus-5-6"
    ai_base_url: str = ""           # faqat proksi yoki sinov uchun
    ai_timeout_seconds: float = 90
    report_worker: bool = True

    ingest_rate_per_minute: int = Field(default=240)
    face_rate_per_minute: int = Field(default=30)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
