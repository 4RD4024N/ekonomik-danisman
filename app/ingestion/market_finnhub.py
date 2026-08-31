"""Finnhub API — global/ABD hisse profili ve şirket haberleri.

⚠️ Kapsam sınırı (doğrulandı): Finnhub'ın ücretsiz tier'ı BIST sembollerine erişime
izin vermiyor ("You don't have access to this resource" — hem /stock/profile2 hem
/company-news için). BIST hisseleri için şirket haberi kaynağı KAP'tır
(app/ingestion/market_borsapy.py — fetch_company_news). Finnhub yalnızca ABD/global
hisseler (ör. AAPL, MSFT) için kullanılır; API anahtarı .env -> FINNHUB_API_KEY,
yoksa bu kaynak sessizce devre dışı kalır.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import httpx
import structlog

from app.config import get_settings

log = structlog.get_logger()

NAME = "finnhub"
BASE_URL = "https://finnhub.io/api/v1"


def fetch_company_profile(symbol: str) -> dict | None:
    """Şirket profili: isim, sektör, ülke, piyasa değeri vb. BIST sembolleri
    (.IS suffix'li ya da değil) için None döner — ücretsiz tier desteklemiyor."""
    settings = get_settings()
    if not settings.finnhub_api_key:
        return None

    try:
        resp = httpx.get(
            f"{BASE_URL}/stock/profile2",
            params={"symbol": symbol, "token": settings.finnhub_api_key},
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("finnhub.profile_failed", symbol=symbol, error=str(exc))
        return None

    if not data or "error" in data or not data.get("name"):
        return None
    return data


def fetch_company_news(symbol: str, days_back: int = 14, limit: int = 15) -> list[dict]:
    """Son N gündeki şirket haberleri. BIST sembolleri için [] döner (kapsam dışı)."""
    settings = get_settings()
    if not settings.finnhub_api_key:
        return []

    end = datetime.utcnow().date()
    start = end - timedelta(days=days_back)

    try:
        resp = httpx.get(
            f"{BASE_URL}/company-news",
            params={
                "symbol": symbol,
                "from": start.isoformat(),
                "to": end.isoformat(),
                "token": settings.finnhub_api_key,
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("finnhub.news_failed", symbol=symbol, error=str(exc))
        return []

    if not isinstance(data, list):
        return []

    items = []
    for row in data[:limit]:
        headline = (row.get("headline") or "").strip()
        if not headline:
            continue
        published_at = None
        ts = row.get("datetime")
        if ts:
            try:
                published_at = datetime.utcfromtimestamp(ts).isoformat()
            except (ValueError, OSError):
                published_at = None
        items.append(
            {
                "title": headline,
                "url": row.get("url", ""),
                "source": row.get("source", "Finnhub"),
                "published_at": published_at,
            }
        )
    return items
