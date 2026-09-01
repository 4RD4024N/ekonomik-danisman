"""Dashboard verisi ve manuel veri çekme tetikleyicisi (Faz 1a)."""

from __future__ import annotations

import json

import structlog
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.analysis.alert_rules import run_alert_checks
from app.db import engine
from app.ingestion.news_registry import ingest_all_news
from app.ingestion.registry import ingest_all_macro, ingest_all_prices
from app.models import Instrument, MacroObservation, MacroSeries, NewsItem, Price

log = structlog.get_logger()
router = APIRouter()


def _serialize_results(results):
    return {
        k: {"ok": v.ok, "fetched": v.points_fetched, "source": v.source, "error": v.error}
        for k, v in results.items()
    }


@router.post("/api/ingest/run")
def run_ingest():
    """Manuel 'Şimdi Analiz Et' öncesi/panelinden tetiklenen veri çekme.
    Tüm aktif enstrümanların fiyatlarını ve çekirdek makro serileri günceller.
    Bir kaynak başarısız olsa bile diğerleri işlenir; sonuç özeti döner.

    Not: F5'siz canlı güncelleme isteyen dashboard.html artık bunun yerine
    /api/ingest/stream (SSE) kullanıyor; bu endpoint geriye uyumluluk için
    korunuyor (bkz. PLAN.md § 5.3.2)."""
    with Session(engine) as session:
        price_results = ingest_all_prices(session)
        macro_results = ingest_all_macro(session)
        news_results = ingest_all_news(session)
        alert_results = run_alert_checks(session)

    return {
        "prices": _serialize_results(price_results),
        "macro": _serialize_results(macro_results),
        "news": _serialize_results(news_results),
        "alerts_created": sum(alert_results.values()),
    }


def _sse_event(stage: str, payload: dict) -> str:
    return f"data: {json.dumps({'stage': stage, **payload}, ensure_ascii=False)}\n\n"


@router.get("/api/ingest/stream")
def ingest_stream():
    """SSE (Server-Sent Events) ile canlı veri çekme — kullanıcı talebi: "veri çek
    butonuna tıklanınca f5 e basmasam bile veri çekildikçe ilgili yerler dolmalı"
    (PLAN.md § 5.3.2). /api/ingest/run ile aynı işi yapar (fiyat -> makro -> haber
    -> uyarı, sırayla, tek Session içinde) ama her aşama bitince ayrı bir SSE
    event'i yollar — böylece dashboard.html F5 gerekmeden her bölümü aşama aşama
    güncelleyebilir. EventSource yalnızca GET destekler, bu yüzden POST değil GET."""

    def gen():
        with Session(engine) as session:
            price_results = ingest_all_prices(session)
            yield _sse_event("prices", {"result": _serialize_results(price_results)})

            macro_results = ingest_all_macro(session)
            yield _sse_event("macro", {"result": _serialize_results(macro_results)})

            news_results = ingest_all_news(session)
            yield _sse_event("news", {"result": _serialize_results(news_results)})

            alert_results = run_alert_checks(session)
            yield _sse_event("alerts", {"created": sum(alert_results.values())})

        yield _sse_event("done", {})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


SPARKLINE_DAYS = 14


@router.get("/api/dashboard/market-summary")
def market_summary():
    """Her aktif enstrüman için son iki kapanış, % değişim ve son 14 günlük kapanış
    serisi (mini sparkline grafiği için — PLAN.md § 5.3.3, kullanıcı talebi:
    "arayüzü daha kaliteli ve animasyonlu hale getir")."""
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
            sparkline_rows = session.exec(
                select(Price)
                .where(Price.instrument_id == inst.id)
                .order_by(Price.date.desc())
                .limit(SPARKLINE_DAYS)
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
                "sparkline": [p.close for p in reversed(sparkline_rows)],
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
