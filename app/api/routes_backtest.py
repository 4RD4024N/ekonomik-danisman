"""Backtest API — deterministik sinyallerin tarihsel davranışı (PLAN.md § 5.3).

⚠️ Bu bir yatırım tavsiyesi değildir; geçmiş performans gelecek performansın
göstergesi değildir. Sonuçlar yalnızca sinyallerin geçmişteki istatistiksel
davranışının şeffaf bir özetidir (DISCLAIMER.md).
"""

from __future__ import annotations

from dataclasses import asdict

import structlog
from fastapi import APIRouter
from sqlmodel import Session

from app.analysis.backtest import aggregate_by_signal, backtest_all_instruments
from app.db import engine

log = structlog.get_logger()
router = APIRouter(prefix="/api/backtest")


def _outcome_to_dict(outcome) -> dict:
    d = asdict(outcome)
    d.pop("_raw_returns", None)  # ham getiri listesi API'ye sızmasın — yalnızca özet
    return d


@router.get("/run")
def run_backtest():
    """Tüm izlenen enstrümanlar için backtest çalıştırır. Mevcut Price verisi
    üzerinde çalışır — yeni veri çekmez (hızlı, DB'de biriken veri kadar sonuç verir)."""
    with Session(engine) as session:
        results = backtest_all_instruments(session)
        aggregated = aggregate_by_signal(results)

    return {
        "instruments": [
            {
                "symbol": r.symbol,
                "name": r.name,
                "total_price_points": r.total_price_points,
                "signals": [
                    {
                        "signal_name": s.signal_name,
                        "signal_label": s.signal_label,
                        "outcomes": [_outcome_to_dict(o) for o in s.outcomes],
                    }
                    for s in r.signals
                ],
            }
            for r in results
        ],
        "aggregate": [asdict(a) for a in aggregated],
    }
