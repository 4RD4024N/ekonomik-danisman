"""Veri kaynağı soyutlaması — PLAN.md § 3.3, § 8.

Her piyasa/makro veri sağlayıcısı bu arayüzü uygular. Bu sayede:
- Bir kaynak bozulursa diğerleri çalışmaya devam eder (graceful degradation).
- Ücretsiz -> ücretli geçiş (Faz 3) sadece registry.py'de sağlayıcı değişimiyle yapılır.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class PricePoint:
    date: datetime
    close: float
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: float | None = None


@dataclass(slots=True)
class MacroPoint:
    date: datetime
    value: float


@dataclass(slots=True)
class FetchResult:
    """Bir ingestion çağrısının sonucu — kısmi hatalarda bile diğer kaynaklar etkilenmesin diye
    exception fırlatmak yerine bu sarmalayıcı kullanılır.

    points_fetched : kaynaktan dönen toplam nokta sayısı (bilgi amaçlı)
    rows_written   : DB'ye gerçekten yazılan/güncellenen satır sayısı (kullanıcıya bunu göster)
    """

    source: str
    ok: bool
    points_fetched: int = 0
    rows_written: int = 0
    error: str = ""


class MarketDataSource(Protocol):
    """Fiyat/OHLCV verisi sağlayan kaynaklar için arayüz (yfinance, Stooq...)."""

    name: str

    def fetch_history(self, symbol: str, period: str = "6mo") -> list[PricePoint]:
        """Belirtilen sembol için geçmiş günlük kapanış serisini döner.
        Hata durumunda [] döner, exception yutulur (loglanır) — çağıran taraf devam edebilsin.
        """
        ...


class MacroDataSource(Protocol):
    """Makro seri sağlayan kaynaklar için arayüz (TCMB EVDS, FRED...)."""

    name: str

    def fetch_series(self, series_code: str, start: datetime | None = None) -> list[MacroPoint]:
        ...
