"""Backtest API — deterministik sinyallerin tarihsel davranışı (PLAN.md § 5.3).

⚠️ Bu bir yatırım tavsiyesi değildir; geçmiş performans gelecek performansın
göstergesi değildir. Sonuçlar yalnızca sinyallerin geçmişteki istatistiksel
davranışının şeffaf bir özetidir (DISCLAIMER.md).
"""

from __future__ import annotations

from dataclasses import asdict

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.analysis.backtest import aggregate_by_signal, backtest_all_instruments
from app.analysis.evaluation import run_evaluation
from app.analysis.scoring.scorers import ALL_SCORERS
from app.analysis.stock_stance import (
    DEFAULT_STANCE_SCORER,
    SETTING_STANCE_SCORER,
    get_active_scorer_name,
)
from app.db import engine
from app.models import Setting

log = structlog.get_logger()
router = APIRouter(prefix="/api/backtest")

# Her scorer için kısa bir açıklama — Lab sayfasında gösterilir.
_SCORER_DESCRIPTIONS = {
    "baseline": "Mevcut motor: trend + golden cross + RSI aşırılık + MACD kesişimi (tam sayı toplamı).",
    "weighted": "Sürekli, ağırlıklı skor — sinyal büyüklüğüyle orantılı katkı (eşik yerine).",
    "expanded": "weighted + ADX (trend gücü), Bollinger %B, ROC momentum, 52-hafta konumu, OBV hacim onayı.",
    "regime_aware": "expanded + makro rejime (VIX, TCMB/Fed faiz yönü) göre ağırlık/eşik kaydırma.",
    "mean_reversion": "Ortalamaya dönüş: aşırı satım = AL, aşırı alım = SAT. Yatay/choppy piyasa için.",
    "trend_gated": "expanded, ama yalnızca ADX belirgin trend teyit ederse yön sinyali verir (aksi TUT).",
    "adaptive": "Rejim tespiti: trendli piyasada trend takibi, yatayda ortalamaya dönüş — ADX'e göre geçiş.",
    "news_aware": "mean_reversion + kural tabanlı Türkçe haber/KAP yön sözlüğünden küçük bir bileşen.",
    "ensemble": "weighted + expanded + regime_aware + mean_reversion oy birleşimi (konsensüs bonuslu).",
}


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


@router.get("/evaluate")
def evaluate_scorers():
    """Görünüm skorlama yöntemlerini walk-forward + zaman-serisi k-fold ile
    karşılaştırır (Lab sayfası). Hangi motor geçmişte daha isabetli yön tutturmuş?

    ⚠️ Geçmiş isabet gelecek performansı garanti etmez; sonuçlar mevcut (sınırlı)
    fiyat geçmişine ve o dönemin piyasa rejimine bağlıdır."""
    with Session(engine) as session:
        rep = run_evaluation(session)
        active = get_active_scorer_name(session)

    def _m(m) -> dict:
        return {
            "n_signals": m.n_signals,
            "n_al": m.n_al,
            "n_sat": m.n_sat,
            "n_tut": m.n_tut,
            "directional_accuracy": m.directional_accuracy,
            "strong_accuracy": m.strong_accuracy,
            "avg_signal_return": m.avg_signal_return,
            "return_per_signal_vol": m.return_per_signal_vol,
            "coverage": m.coverage,
            "vs_buy_hold": m.vs_buy_hold,
        }

    return {
        "horizons": rep.horizons,
        "instruments_evaluated": rep.instruments_evaluated,
        "total_days_scored": rep.total_days_scored,
        "active_scorer": active,
        "notes": rep.notes,
        "scorer_descriptions": _SCORER_DESCRIPTIONS,
        "ranking": rep.ranking,
        "by_scorer": [
            {
                "scorer": r.scorer,
                "horizon": r.horizon,
                "overall": _m(r.overall),
                "in_sample": _m(r.in_sample),
                "out_of_sample": _m(r.out_of_sample),
                "cv_accuracy_mean": r.cv_accuracy_mean,
                "cv_accuracy_std": r.cv_accuracy_std,
            }
            for r in rep.by_scorer
        ],
    }


class ScorerChoice(BaseModel):
    scorer: str


@router.get("/scorer")
def get_scorer_choice():
    with Session(engine) as session:
        return {
            "active": get_active_scorer_name(session),
            "default": DEFAULT_STANCE_SCORER,
            "available": list(ALL_SCORERS.keys()),
            "descriptions": _SCORER_DESCRIPTIONS,
        }


@router.post("/scorer")
def set_scorer_choice(payload: ScorerChoice):
    """Aktif görünüm motorunu değiştirir (tüm AL/TUT/SAT rozetleri bunu kullanır)."""
    if payload.scorer not in ALL_SCORERS:
        raise HTTPException(400, f"Bilinmeyen scorer: {payload.scorer}")
    with Session(engine) as session:
        row = session.exec(select(Setting).where(Setting.key == SETTING_STANCE_SCORER)).first()
        if row is None:
            session.add(Setting(key=SETTING_STANCE_SCORER, value=payload.scorer))
        else:
            row.value = payload.scorer
            session.add(row)
        session.commit()
    log.info("backtest.scorer_changed", scorer=payload.scorer)
    return {"active": payload.scorer}
