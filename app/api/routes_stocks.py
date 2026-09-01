"""BIST hisse arama, izleme listesine ekleme ve hisse detay sayfası (borsapy).

Kullanıcı şirket ismi veya sembolle arayıp (ör. "aselsan" veya "ASELS", "THY" veya
"THYAO") BIST hissesini izlenen enstrümanlar listesine ekleyebilir. Detay sayfası
fiyat + teknik sinyaller (mevcut indicators.py motoru) + temel veriler (P/B, piyasa
değeri, 52 hafta aralığı) + KAP'tan şirkete özel son bildirimleri gösterir.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.analysis.indicators import compute_signals
from app.analysis.llm_stock_synthesis import run_stock_synthesis
from app.analysis.stock_stance import compute_stance
from app.db import engine
from app.ingestion import market_borsapy
from app.models import AssetClass, Instrument, Price

log = structlog.get_logger()
router = APIRouter(prefix="/api/stocks")


@router.get("/search")
def search_stocks(q: str):
    if not q or len(q.strip()) < 2:
        return {"items": []}
    results = market_borsapy.search_stocks(q, limit=15)

    # Zaten izleniyor mu işaretle
    with Session(engine) as session:
        existing_symbols = {
            i.symbol for i in session.exec(select(Instrument).where(Instrument.data_source == market_borsapy.NAME)).all()
        }
    for r in results:
        r["already_added"] = r["symbol"] in existing_symbols

    return {"items": results}


class AddStockRequest(BaseModel):
    symbol: str
    name: str = ""


@router.post("/add")
def add_stock(payload: AddStockRequest):
    symbol = payload.symbol.strip().upper()
    if not symbol:
        raise HTTPException(400, "symbol zorunludur")

    with Session(engine) as session:
        existing = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
        if existing is not None:
            if not existing.active:
                existing.active = True
                session.add(existing)
                session.commit()
            return {"id": existing.id, "symbol": existing.symbol, "name": existing.name, "already_existed": True}

        name = payload.name.strip() or symbol
        instrument = Instrument(
            symbol=symbol,
            name=name,
            asset_class=AssetClass.BIST,
            currency="TRY",
            data_source=market_borsapy.NAME,
        )
        session.add(instrument)
        session.commit()
        session.refresh(instrument)

    log.info("stocks.added", symbol=symbol, name=name)
    return {"id": instrument.id, "symbol": instrument.symbol, "name": instrument.name, "already_existed": False}


@router.delete("/{symbol}")
def remove_stock(symbol: str):
    symbol = symbol.strip().upper()
    with Session(engine) as session:
        instrument = session.exec(
            select(Instrument).where(Instrument.symbol == symbol, Instrument.data_source == market_borsapy.NAME)
        ).first()
        if instrument is None:
            raise HTTPException(404, "Hisse izleme listesinde bulunamadı")
        instrument.active = False
        session.add(instrument)
        session.commit()
    return {"removed": True, "symbol": symbol}


@router.get("/watched")
def list_watched_stocks():
    """Kullanıcının izleme listesine eklediği bireysel BIST hisseleri."""
    with Session(engine) as session:
        instruments = session.exec(
            select(Instrument).where(Instrument.data_source == market_borsapy.NAME, Instrument.active == True)  # noqa: E712
        ).all()
        return {
            "items": [
                {"id": i.id, "symbol": i.symbol, "name": i.name}
                for i in instruments
            ]
        }


PRICE_HISTORY_DAYS = 180  # ~6 ay — stock_detail.html'deki fiyat grafiği için


def _fetch_price_history(session: Session, instrument: Instrument) -> list[dict]:
    rows = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument.id)
        .order_by(Price.date.desc())
        .limit(PRICE_HISTORY_DAYS)
    ).all()
    return [{"date": p.date.date().isoformat(), "close": p.close} for p in reversed(rows)]


def _compute_signals_and_stance(session: Session, instrument: Instrument):
    """Hem /detail hem /ai-synthesis endpoint'lerinde kullanılan ortak hesaplama."""
    sig = compute_signals(session, instrument)
    signals = {
        "last_close": sig.last_close,
        "change_pct_1d": sig.change_pct_1d,
        "trend": sig.trend,
        "ma50": sig.ma50,
        "ma200": sig.ma200,
        "rsi14": sig.rsi14,
        "rsi_signal": sig.rsi_signal,
        "macd_cross": sig.macd_cross,
        "atr_pct": sig.atr_pct,
    }
    stance_obj = compute_stance(session, sig, instrument.symbol, instrument.name, instrument.asset_class)
    return signals, stance_obj


@router.get("/{symbol}/detail")
def stock_detail(symbol: str):
    """Bir hissenin detay sayfası: teknik sinyaller (varsa, DB'den) + temel veriler +
    KAP'tan son bildirimler (canlı çekilir, DB'ye yazılmaz — hafif bir görünüm)."""
    symbol = symbol.strip().upper()

    with Session(engine) as session:
        instrument = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
        signals = None
        stance = None
        price_history: list[dict] = []
        if instrument is not None:
            signals, stance_obj = _compute_signals_and_stance(session, instrument)
            stance = {
                "outlook": stance_obj.outlook,
                "outlook_label": stance_obj.outlook_label,
                "action_label": stance_obj.action_label,
                "action_strength": stance_obj.action_strength,
                "reasons": stance_obj.reasons,
                "counter_points": stance_obj.counter_points,
                "related_news": [
                    {"title": n.title, "source": n.source, "url": n.url, "published_at": n.published_at}
                    for n in stance_obj.related_news
                ],
            }
            price_history = _fetch_price_history(session, instrument)

    fundamentals = market_borsapy.fetch_fundamentals(symbol)
    news = market_borsapy.fetch_company_news(symbol, limit=15)

    return {
        "symbol": symbol,
        "name": instrument.name if instrument else symbol,
        "instrument_id": instrument.id if instrument else None,
        "watched": instrument is not None and instrument.active,
        "signals": signals,
        "stance": stance,
        "price_history": price_history,
        "fundamentals": fundamentals,
        "news": news,
    }


@router.post("/{symbol}/ai-synthesis")
def stock_ai_synthesis(symbol: str):
    """İsteğe bağlı LLM derinleştirmesi — kullanıcı tıkladığında çalışır (otomatik değil).
    stock_stance.py'nin deterministik görünümünü niteliksel bir yorumla zenginleştirir.
    API anahtarı yoksa/bütçe aşıldıysa/hata olursa 'reason' alanıyla birlikte llm=None döner
    — bu bir hata değil, sistem deterministik görünümle çalışmaya devam eder."""
    symbol = symbol.strip().upper()

    with Session(engine) as session:
        instrument = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
        if instrument is None:
            raise HTTPException(404, "Bu hisse izleme listenizde değil — önce /stocks üzerinden ekleyin.")

        signals, stance_obj = _compute_signals_and_stance(session, instrument)
        kap_news = market_borsapy.fetch_company_news(symbol, limit=10)

        llm_result, reason = run_stock_synthesis(
            session, symbol, instrument.name, instrument.asset_class, signals, stance_obj, kap_news
        )

    return {
        "symbol": symbol,
        "llm": llm_result.model_dump() if llm_result else None,
        "reason": reason,
    }
