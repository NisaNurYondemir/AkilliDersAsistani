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
    llm_provider: str = "gemini"  # gemini (ücretsiz) veya claude
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"
    ocr_engine: str = "auto"  # auto, tesseract, gemini veya kapali
    tessdata_dir: str = ""  # boşsa server/tessdata kullanılır
    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
