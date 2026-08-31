"""yfinance üzerinden fiyat verisi — BIST, döviz, emtia, global hisse, kripto, tahvil getirisi.

Birincil piyasa veri kaynağı (PLAN.md § 3.1). Resmi olmayan bir Yahoo Finance sarmalayıcısı
olduğu için ara sıra bozulabilir; bu yüzden her hata loglanır ve boş liste dönülür, exception
üst katmana sızmaz (bkz. app/ingestion/base.py).
"""

from __future__ import annotations

from datetime import datetime

import structlog
import yfinance as yf

from app.ingestion.base import PricePoint

log = structlog.get_logger()

NAME = "yfinance"


def fetch_history(symbol: str, period: str = "6mo") -> list[PricePoint]:
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval="1d", auto_adjust=False)
    except Exception as exc:  # noqa: BLE001 — kaynak bozulsa bile sistem ayakta kalmalı
        log.warning("yfinance.fetch_failed", symbol=symbol, error=str(exc))
        return []

    if df is None or df.empty:
        log.warning("yfinance.empty_result", symbol=symbol, period=period)
        return []

    points: list[PricePoint] = []
    for idx, row in df.iterrows():
        close = row.get("Close")
        # Henüz kapanmamış bugünkü mum ya da veri boşluğu -> Close NaN gelebilir;
        # close NOT NULL bir alan olduğu için böyle satırlar atlanır (ör. XU100'ün
        # işlem devam ederken çekilen son satırı).
        if close is None or close != close:  # NaN kontrolü: NaN != NaN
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


def fetch_latest_quote(symbol: str) -> PricePoint | None:
    """Son kapanışı hızlıca çekmek için (dashboard kartları için)."""
    points = fetch_history(symbol, period="5d")
    return points[-1] if points else None
