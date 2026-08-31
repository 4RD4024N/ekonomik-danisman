"""Uygulama ayarları — .env dosyasından okunur.

Bkz. .env.example. Hiçbir anahtar kod içine gömülmez; hepsi burada,
pydantic-settings ile .env'den yüklenir.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Veri kaynağı API anahtarları (hepsi opsiyonel — eksikse o kaynak devre dışı kalır)
    evds_api_key: str = ""  # eski kalıcı EVDS API anahtarı — TCMB'nin yeni EVDS sürümünde artık geçersiz
    evds_username: str = ""  # yeni EVDS (evds3) web girişi — otomatik token yenileme için
    evds_password: str = ""
    fred_api_key: str = ""
    finnhub_api_key: str = ""
    coingecko_api_key: str = ""
    anthropic_api_key: str = ""

    # Uygulama
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    # Zamanlama
    daily_briefing_time: str = "08:30"  # HH:MM, yerel saat

    # LLM bütçe & gizlilik
    llm_monthly_budget_usd: float = 10.0
    send_portfolio_to_llm: bool = True

    # Veritabanı
    database_path: Path = DATA_DIR / "app.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"


@lru_cache
def get_settings() -> Settings:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()
