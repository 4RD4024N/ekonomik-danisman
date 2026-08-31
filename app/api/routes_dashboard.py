"""Dashboard verisi ve manuel veri çekme tetikleyicisi (Faz 1a)."""

from __future__ import annotations

import structlog
from fastapi import APIRouter
from sqlmodel import Session, select

from app.analysis.alert_rules import run_alert_checks
from app.db import engine
from app.ingestion.news_registry import ingest_all_news
from app.ingestion.registry import ingest_all_macro, ingest_all_prices
from app.models import Instrument, MacroObservation, MacroSeries, NewsItem, Price

log = structlog.get_logger()
router = APIRouter()


@router.post("/api/ingest/run")
def run_ingest():
    """Manuel 'Şimdi Analiz Et' öncesi/panelinden tetiklenen veri çekme.
    Tüm aktif enstrümanların fiyatlarını ve çekirdek makro serileri günceller.
    Bir kaynak başarısız olsa bile diğerleri işlenir; sonuç özeti döner.
    """
    with Session(engine) as session:
        price_results = ingest_all_prices(session)
        macro_results = ingest_all_macro(session)
        news_results = ingest_all_news(session)
        alert_results = run_alert_checks(session)

    def _serialize(results):
        return {k: {"ok": v.ok, "fetched": v.points_fetched, "source": v.source, "error": v.error} for k, v in results.items()}

    return {
        "prices": _serialize(price_results),
        "macro": _serialize(macro_results),
        "news": _serialize(news_results),
        "alerts_created": sum(alert_results.values()),
    }


@router.get("/api/dashboard/market-summary")
def market_summary():
    """Her aktif enstrüman için son iki kapanış ve % değişim (dashboard kartları için)."""
    with Session(engine) as session:
        instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712
        summary = []
        for inst in instruments:
            last_two = session.exec(
                select(Price)
                .where(Price.instrument_id == inst.id)
                .order_by(Price.date.desc())
                .limit(2)
            ).all()
            entry = {
                "symbol": inst.symbol,
                "name": inst.name,
                "asset_class": inst.asset_class,
                "currency": inst.currency,
                "last_close": None,
                "prev_close": None,
                "change_pct": None,
                "as_of": None,
            }
            if last_two:
                entry["last_close"] = last_two[0].close
                entry["as_of"] = last_two[0].date.isoformat()
                if len(last_two) == 2 and last_two[1].close:
                    entry["prev_close"] = last_two[1].close
                    entry["change_pct"] = round(
                        (last_two[0].close - last_two[1].close) / last_two[1].close * 100, 2
                    )
            summary.append(entry)
        return {"instruments": summary}


@router.get("/api/news")
def list_news(limit: int = 30):
    """En son haberler, yayın tarihine göre (yoksa çekilme tarihine göre) azalan sırada."""
    with Session(engine) as session:
        items = session.exec(
            select(NewsItem)
            .order_by(NewsItem.published_at.desc().nulls_last(), NewsItem.fetched_at.desc())
            .limit(min(limit, 100))
        ).all()
        return {
            "items": [
                {
                    "id": n.id,
                    "source": n.source,
                    "title": n.title,
                    "summary": n.summary[:280],
                    "url": n.url,
                    "published_at": n.published_at.isoformat() if n.published_at else None,
                    "fetched_at": n.fetched_at.isoformat(),
                }
                for n in items
            ]
        }


@router.get("/api/dashboard/macro-summary")
def macro_summary():
    """Her makro seri için son gözlem (dashboard kartları için)."""
    with Session(engine) as session:
        series_list = session.exec(select(MacroSeries)).all()
        summary = []
        for s in series_list:
            last_obs = session.exec(
                select(MacroObservation)
                .where(MacroObservation.series_id == s.id)
                .order_by(MacroObservation.date.desc())
                .limit(1)
            ).first()
            summary.append(
                {
                    "code": s.code,
                    "name": s.name,
                    "source": s.source,
                    "last_value": last_obs.value if last_obs else None,
                    "as_of": last_obs.date.isoformat() if last_obs else None,
                }
            )
        return {"series": summary}
