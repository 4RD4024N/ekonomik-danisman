"""FRED (St. Louis Fed) API — ABD/global makro veri (PLAN.md § 3.1).

Kapsam: Fed funds rate, CPI, işsizlik, 10Y tahvil getirisi, VIX vb.
API anahtarı .env -> FRED_API_KEY. Anahtar yoksa bu kaynak sessizce devre dışı kalır
(registry.py bunu kontrol eder).
"""

from __future__ import annotations

from datetime import datetime

import httpx
import structlog

from app.config import get_settings
from app.ingestion.base import MacroPoint

log = structlog.get_logger()

NAME = "fred"
BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# Sık kullanılacak seri kodları — PLAN.md Ek referans
SERIES = {
    "FED_FUNDS_RATE": "FEDFUNDS",       # Effective Federal Funds Rate
    "US_CPI": "CPIAUCSL",               # CPI, All Urban Consumers
    "US_UNEMPLOYMENT": "UNRATE",
    "US_10Y_YIELD": "DGS10",
    "US_2Y_YIELD": "DGS2",
    "VIX": "VIXCLS",
    "DXY": "DTWEXBGS",                  # Trade Weighted Dollar Index (Broad)
}


def fetch_series(series_code: str, start: datetime | None = None) -> list[MacroPoint]:
    settings = get_settings()
    if not settings.fred_api_key:
        log.info("fred.skipped_no_key", series=series_code)
        return []

    params = {
        "series_id": series_code,
        "api_key": settings.fred_api_key,
        "file_type": "json",
    }
    if start:
        params["observation_start"] = start.strftime("%Y-%m-%d")

    try:
        resp = httpx.get(BASE_URL, params=params, timeout=15.0)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("fred.fetch_failed", series=series_code, error=str(exc))
        return []

    points: list[MacroPoint] = []
    for obs in data.get("observations", []):
        if obs.get("value") in (None, ".", ""):
            continue
        try:
            points.append(
                MacroPoint(date=datetime.strptime(obs["date"], "%Y-%m-%d"), value=float(obs["value"]))
            )
        except (KeyError, ValueError):
            continue
    return points
