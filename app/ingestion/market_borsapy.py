"""borsapy üzerinden BIST hisse verisi — arama, fiyat geçmişi, temel veriler, KAP haberleri.

yfinance de BIST hisselerini `.IS` sonekiyle çekebiliyor (ör. THYAO.IS) ama borsapy
Türkiye'ye özel üç şeyi ücretsiz ve anahtarsız sağlıyor:
  1. search_bist(query): şirket ismi VEYA sembolle arama ("aselsan" -> ASELS,
     "THY" -> THYAO) — TradingView + KAP verisi birleştirilmiş.
  2. fast_info: piyasa değeri, P/B, 52 hafta yüksek/düşük, halka açıklık, yabancı
     oranı gibi temel veriler (yfinance'in Türk hisseleri için zayıf kaldığı alan).
  3. .news: KAP'tan (Kamuyu Aydınlatma Platformu — Türkiye'nin resmi şirket duyuru
     sistemi) şirkete özel bildirimler — Finnhub gibi ücretli/kısıtlı bir üçüncü
     taraf yerine, resmi ve tamamen ücretsiz bir kaynak.

Fiyat geçmişi için de birincil kaynak — yfinance'in `.IS` sembolleri BIST'te bazen
tutarsız/eksik veri döndürebiliyor; borsapy KAP/TradingView tabanlı olduğu için daha
güvenilir. yfinance yine de Stooq gibi bir yedek olarak registry.py'de devrede kalır.
"""

from __future__ import annotations

from datetime import datetime

import structlog

from app.ingestion.base import PricePoint

log = structlog.get_logger()

NAME = "borsapy"


def search_stocks(query: str, limit: int = 15) -> list[dict]:
    """Şirket ismi veya sembolle BIST hissesi arar. Hata durumunda [] döner."""
    if not query or not query.strip():
        return []
    try:
        import borsapy as bp

        results = bp.search(query.strip(), type="stock", exchange="BIST", limit=limit, full_info=True)
    except Exception as exc:  # noqa: BLE001 — arama başarısız olsa da sistem çökmemeli
        log.warning("borsapy.search_failed", query=query, error=str(exc))
        return []

    return [
        {
            "symbol": r.get("symbol", ""),
            "name": r.get("description", r.get("symbol", "")),
        }
        for r in results
        if r.get("symbol")
    ]


def fetch_history(symbol: str, period: str = "6mo") -> list[PricePoint]:
    """BIST sembolü (ör. 'ASELS', suffix'siz) için günlük OHLCV geçmişi."""
    try:
        import borsapy as bp

        df = bp.Ticker(symbol).history(period=period, interval="1d")
    except Exception as exc:  # noqa: BLE001
        log.warning("borsapy.fetch_history_failed", symbol=symbol, error=str(exc))
        return []

    if df is None or df.empty:
        return []

    points: list[PricePoint] = []
    for idx, row in df.iterrows():
        close = row.get("Close")
        if close is None or close != close:  # NaN kontrolü
            continue
        try:
            points.append(
                PricePoint(
                    date=idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx,
                    open=float(row.get("Open")) if row.get("Open") == row.get("Open") else None,
                    high=float(row.get("High")) if row.get("High") == row.get("High") else None,
                    low=float(row.get("Low")) if row.get("Low") == row.get("Low") else None,
                    close=float(close),
                    volume=float(row.get("Volume")) if row.get("Volume") == row.get("Volume") else None,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return points


def fetch_fundamentals(symbol: str) -> dict | None:
    """Piyasa değeri, F/K, P/B, 52 hafta yüksek/düşük gibi temel veriler."""
    try:
        import borsapy as bp

        fi = bp.Ticker(symbol).fast_info
    except Exception as exc:  # noqa: BLE001
        log.warning("borsapy.fundamentals_failed", symbol=symbol, error=str(exc))
        return None

    if fi is None:
        return None

    return {
        "last_price": getattr(fi, "last_price", None),
        "market_cap": getattr(fi, "market_cap", None),
        "pe_ratio": getattr(fi, "pe_ratio", None),
        "pb_ratio": getattr(fi, "pb_ratio", None),
        "year_high": getattr(fi, "year_high", None),
        "year_low": getattr(fi, "year_low", None),
        "fifty_day_average": getattr(fi, "fifty_day_average", None),
        "two_hundred_day_average": getattr(fi, "two_hundred_day_average", None),
        "free_float": getattr(fi, "free_float", None),
        "foreign_ratio": getattr(fi, "foreign_ratio", None),
        "volume": getattr(fi, "volume", None),
    }


def fetch_company_news(symbol: str, limit: int = 15) -> list[dict]:
    """KAP'tan şirkete özel son bildirimler (ücretsiz, anahtarsız)."""
    try:
        import borsapy as bp

        df = bp.Ticker(symbol).news
    except Exception as exc:  # noqa: BLE001
        log.warning("borsapy.news_failed", symbol=symbol, error=str(exc))
        return []

    if df is None or df.empty:
        return []

    items: list[dict] = []
    for _, row in df.head(limit).iterrows():
        title = str(row.get("Title", "")).strip()
        url = str(row.get("URL", "")).strip()
        if not title:
            continue
        published_at = None
        raw_date = row.get("Date")
        if raw_date:
            try:
                published_at = datetime.strptime(str(raw_date), "%d.%m.%Y %H:%M:%S").isoformat()
            except ValueError:
                published_at = None
        items.append({"title": title, "url": url, "published_at": published_at})
    return items
