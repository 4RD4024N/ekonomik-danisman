"""Dashboard verisi ve manuel veri çekme tetikleyicisi (Faz 1a)."""

from __future__ import annotations

import structlog
from fastapi import APIRouter
from sqlmodel import Session, select

from app.analysis.alert_rules import run_alert_checks
from app.analysis.ingest_log import all_last_ingests, last_ingest, record_ingest
from app.analysis.price_series import load_daily_prices
from app.db import engine
from app.ingestion.news_registry import ingest_all_news
from app.ingestion.registry import ingest_all_macro, ingest_all_prices
from app.models import Instrument, MacroObservation, MacroSeries, NewsItem, Price

log = structlog.get_logger()
router = APIRouter()


def _serialize_results(results):
    return {
        k: {
            "ok": v.ok,
            "fetched": v.points_fetched,   # kaynaktan dönen toplam nokta
            "written": v.rows_written,     # DB'ye yazılan/güncellenen satır
            "source": v.source,
            "error": v.error,
        }
        for k, v in results.items()
    }


def _log_category(session: Session, category: str, results) -> None:
    """Bir ingest sonucu sözlüğünden IngestLog satırı yazar."""
    vals = list(results.values())
    record_ingest(
        session,
        category,
        rows_written=sum(getattr(v, "rows_written", 0) for v in vals),
        sources_ok=sum(1 for v in vals if v.ok),
        sources_total=len(vals),
    )


@router.post("/api/ingest/run")
def run_ingest():
    """Panelden "Şimdi Veri Çek" ile tetiklenen tam veri çekme: fiyat -> makro ->
    haber -> uyarı, sırayla, tek Session içinde. Bir kaynak başarısız olsa bile
    diğerleri işlenir (dayanıklılık — PLAN.md § 5.4).

    ~30-60 sn sürer (16 RSS feed + fiyat + makro kaynakları sırayla çekilir).
    İstemci bu boyunca spinner gösterir; yanıt dönünce tüm bölümler tek seferde
    tazelenir. (Eskiden SSE ile aşama aşama akıtılıyordu; EventSource + proxy
    kırılganlığı yüzünden akış ilk aşamadan sonra kopup haberler hiç gelmiyordu —
    bkz. commit mesajı.)

    Yanıt düz sayaç alanları döner ki panel "✓ Güncellendi: N fiyat, M haber…"
    mesajını doğrudan gösterebilsin."""
    with Session(engine) as session:
        price_results = ingest_all_prices(session)
        _log_category(session, "prices", price_results)
        macro_results = ingest_all_macro(session)
        _log_category(session, "macro", macro_results)
        news_results = ingest_all_news(session)
        _log_category(session, "news", news_results)
        alert_results = run_alert_checks(session)
        record_ingest(session, "alerts", rows_written=sum(alert_results.values()))

        def _ok(results):
            return sum(1 for v in results.values() if v.ok)

        def _written(results):
            return sum(v.rows_written for v in results.values())

        return {
            "price_rows_written": _written(price_results),
            "price_sources_ok": _ok(price_results),
            "price_sources_total": len(price_results),
            "macro_rows_written": _written(macro_results),
            "macro_sources_ok": _ok(macro_results),
            "macro_sources_total": len(macro_results),
            "news_rows_written": _written(news_results),
            "news_sources_ok": _ok(news_results),
            "news_sources_total": len(news_results),
            "alerts_created": sum(alert_results.values()),
            # ayrıntılı kaynak-bazlı döküm (hata ayıklama / ileride kullanım için)
            "detail": {
                "prices": _serialize_results(price_results),
                "macro": _serialize_results(macro_results),
                "news": _serialize_results(news_results),
            },
        }


SPARKLINE_DAYS = 14


@router.get("/api/data-status")
def data_status():
    """Her veri kategorisinin en son ne zaman çekildiği/güncellendiği + kaç satır
    yazıldığı. UI'da "veriler ne kadar taze" göstergesi için."""
    with Session(engine) as session:
        return {"categories": all_last_ingests(session)}


@router.get("/api/dashboard/market-summary")
def market_summary():
    """Her aktif enstrüman için son iki kapanış, % değişim ve son 14 günlük kapanış
    serisi (mini sparkline grafiği için — PLAN.md § 5.3.3, kullanıcı talebi:
    "arayüzü daha kaliteli ve animasyonlu hale getir")."""
    with Session(engine) as session:
        instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712
        summary = []
        for inst in instruments:
            df = load_daily_prices(session, inst.id, limit_days=SPARKLINE_DAYS)
            entry = {
                "symbol": inst.symbol,
                "name": inst.name,
                "asset_class": inst.asset_class,
                "currency": inst.currency,
                "last_close": None,
                "prev_close": None,
                "change_pct": None,
                "as_of": None,
                "sparkline": [float(c) for c in df["close"]],
            }
            if len(df) >= 1:
                entry["last_close"] = float(df["close"].iloc[-1])
                entry["as_of"] = df["date"].iloc[-1].isoformat()
                if len(df) >= 2 and df["close"].iloc[-2]:
                    entry["prev_close"] = float(df["close"].iloc[-2])
                    entry["change_pct"] = round(
                        (df["close"].iloc[-1] - df["close"].iloc[-2]) / df["close"].iloc[-2] * 100, 2
                    )
            summary.append(entry)
        return {"instruments": summary, "meta": last_ingest(session, "prices")}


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
            ],
            "meta": last_ingest(session, "news"),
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
        return {"series": summary, "meta": last_ingest(session, "macro")}
