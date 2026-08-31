"""Stooq CSV endpoint'i — yfinance'e yedek piyasa veri kaynağı (PLAN.md § 3.1).

Stooq sembol formatı yfinance'ten farklıdır (ör. USD/TRY -> usdtry, S&P500 -> ^spx).
Bu modül kendi sembol setiyle çağrılır; registry.py yfinance başarısız olursa buna düşer.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime

import httpx
import structlog

from app.ingestion.base import PricePoint

log = structlog.get_logger()

NAME = "stooq"
BASE_URL = "https://stooq.com/q/d/l/"


def fetch_history(symbol: str, period: str = "6mo") -> list[PricePoint]:
    """symbol örnekleri: 'usdtry', 'xu100', '^spx', 'xauusd'."""
    try:
        resp = httpx.get(BASE_URL, params={"s": symbol, "i": "d"}, timeout=15.0)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("stooq.fetch_failed", symbol=symbol, error=str(exc))
        return []

    text = resp.text.strip()
    if not text or text.startswith("No data") or "<html" in text.lower():
        log.warning("stooq.empty_or_invalid", symbol=symbol)
        return []

    points: list[PricePoint] = []
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        try:
            points.append(
                PricePoint(
                    date=datetime.strptime(row["Date"], "%Y-%m-%d"),
                    open=float(row["Open"]) if row.get("Open") not in (None, "") else None,
                    high=float(row["High"]) if row.get("High") not in (None, "") else None,
                    low=float(row["Low"]) if row.get("Low") not in (None, "") else None,
                    close=float(row["Close"]),
                    volume=float(row["Volume"]) if row.get("Volume") not in (None, "") else None,
                )
            )
        except (KeyError, ValueError):
            continue

    if period != "max" and points:
        points = _trim_to_period(points, period)
    return points


def _trim_to_period(points: list[PricePoint], period: str) -> list[PricePoint]:
    days_map = {"5d": 5, "1mo": 31, "3mo": 93, "6mo": 186, "1y": 366, "2y": 731}
    days = days_map.get(period)
    if not days:
        return points
    cutoff = points[-1].date.toordinal() - days
    return [p for p in points if p.date.toordinal() >= cutoff]
