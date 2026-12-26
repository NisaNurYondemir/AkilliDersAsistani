from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Sunucu ayarları. Değerler ortam değişkenlerinden veya server/.env dosyasından okunur."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://ders:ders@localhost:5433/ders_asistani"
    jwt_secret: str = "gelistirme-icin-degistirin-uretimde-uzun-rastgele-metin"
    token_days: int = 30
    upload_dir: Path = Path("uploads")
    max_upload_mb: int = 50

    gemini_api_key: str = ""
    # Ücretsiz katmanda her modelin kotası ayrıdır; biri dolunca sıradaki denenir.
    gemini_models: str = "gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite"
    daily_ai_limit: int = 0  # kişi başı günlük yapay zeka isteği; 0 = sınırsız
    daily_chat_limit: int = 0  # kişi başı günlük soru (sohbet); hazırlama haklarından ayrı sayılır

    embeddings: str = "gemini"  # gemini veya yerel (requirements-yerel.txt gerekir)
    ocr_engine: str = "auto"  # auto, tesseract, gemini veya kapali
    tessdata_dir: str = ""  # boşsa server/tessdata kullanılır

    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]
    # Web uygulamasının derlenmiş hâli (app/dist); klasör varsa sunucu onu da yayınlar.
    web_dir: Path = Path(__file__).resolve().parents[2] / "app" / "dist"


@lru_cache
def get_settings() -> Settings:
    return Settings()
