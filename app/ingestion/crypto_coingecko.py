"""CoinGecko API — kripto fiyat verisi (PLAN.md § 3.1).

API anahtarı opsiyoneldir; anahtarsız da (public tier, düşük rate limit) çalışır.
Anahtar varsa .env -> COINGECKO_API_KEY, "demo" plan header'ı ile gönderilir.
"""

from __future__ import annotations

from datetime import datetime

import httpx
import structlog

from app.config import get_settings
from app.ingestion.base import PricePoint

log = structlog.get_logger()

NAME = "coingecko"
BASE_URL = "https://api.coingecko.com/api/v3"

# yfinance sembolleriyle uyumlu bir eşleme (BTC-USD -> bitcoin)
COIN_ID_MAP = {
    "BTC-USD": "bitcoin",
    "ETH-USD": "ethereum",
}

_PERIOD_DAYS = {"5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730, "max": "max"}


def fetch_history(symbol: str, period: str = "6mo") -> list[PricePoint]:
    coin_id = COIN_ID_MAP.get(symbol, symbol.lower())
    days = _PERIOD_DAYS.get(period, 180)

    settings = get_settings()
    headers = {"x-cg-demo-api-key": settings.coingecko_api_key} if settings.coingecko_api_key else {}

    try:
        resp = httpx.get(
            f"{BASE_URL}/coins/{coin_id}/market_chart",
            params={"vs_currency": "usd", "days": days, "interval": "daily"},
            headers=headers,
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("coingecko.fetch_failed", symbol=symbol, coin_id=coin_id, error=str(exc))
        return []

    prices = data.get("prices", [])
    volumes = dict(data.get("total_volumes", []))

    points: list[PricePoint] = []
    for ts_ms, price in prices:
        try:
            points.append(
                PricePoint(
                    date=datetime.utcfromtimestamp(ts_ms / 1000),
                    close=float(price),
                    volume=float(volumes.get(ts_ms)) if volumes.get(ts_ms) is not None else None,
                )
            )
        except (TypeError, ValueError):
            continue
    return points
