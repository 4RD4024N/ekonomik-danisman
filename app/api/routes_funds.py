"""TEFAS fon arama, izleme listesine ekleme ve fon detay sayfası.

Kullanıcı fon kodu veya isimle arayıp (ör. "para piyasası", "AAL") bir TEFAS
fonunu izlenen enstrümanlar listesine ekleyebilir. Detay sayfası fiyat + teknik
sinyaller (mevcut indicators.py motoru, asset-class agnostik) + kural tabanlı
görünüm (stock_stance.py) gösterir — borsapy'ye özgü temel veriler (P/B, piyasa
değeri) ve KAP bildirimleri fonlar için anlamlı olmadığından yok (bkz. routes_stocks.py
için karşılaştırma, aynı desen).
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.analysis.indicators import compute_signals
from app.analysis.stock_stance import compute_stance
from app.db import engine
from app.ingestion import market_tefas
from app.models import AssetClass, Instrument, Price

PRICE_HISTORY_DAYS = 180  # ~6 ay — fund_detail.html'deki fiyat grafiği için


def _fetch_price_history(session: Session, instrument: Instrument) -> list[dict]:
    rows = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument.id)
        .order_by(Price.date.desc())
        .limit(PRICE_HISTORY_DAYS)
    ).all()
    return [{"date": p.date.date().isoformat(), "close": p.close} for p in reversed(rows)]

log = structlog.get_logger()
router = APIRouter(prefix="/api/funds")


@router.get("/search")
def search_funds(q: str):
    if not q or len(q.strip()) < 2:
        return {"items": []}
    results = market_tefas.search_funds(q, limit=15)

    with Session(engine) as session:
        existing_symbols = {
            i.symbol for i in session.exec(select(Instrument).where(Instrument.data_source == market_tefas.NAME)).all()
        }
    for r in results:
        r["already_added"] = r["symbol"] in existing_symbols

    return {"items": results}


class AddFundRequest(BaseModel):
    symbol: str
    name: str = ""


@router.post("/add")
def add_fund(payload: AddFundRequest):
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
            asset_class=AssetClass.FUND,
            currency="TRY",
            data_source=market_tefas.NAME,
        )
        session.add(instrument)
        session.commit()
        session.refresh(instrument)

    log.info("funds.added", symbol=symbol, name=name)
    return {"id": instrument.id, "symbol": instrument.symbol, "name": instrument.name, "already_existed": False}


@router.delete("/{symbol}")
def remove_fund(symbol: str):
    symbol = symbol.strip().upper()
    with Session(engine) as session:
        instrument = session.exec(
            select(Instrument).where(Instrument.symbol == symbol, Instrument.data_source == market_tefas.NAME)
        ).first()
        if instrument is None:
            raise HTTPException(404, "Fon izleme listesinde bulunamadı")
        instrument.active = False
        session.add(instrument)
        session.commit()
    return {"removed": True, "symbol": symbol}


@router.get("/watched")
def list_watched_funds():
    """Kullanıcının izleme listesine eklediği TEFAS fonları."""
    with Session(engine) as session:
        instruments = session.exec(
            select(Instrument).where(Instrument.data_source == market_tefas.NAME, Instrument.active == True)  # noqa: E712
        ).all()
        return {
            "items": [
                {"id": i.id, "symbol": i.symbol, "name": i.name}
                for i in instruments
            ]
        }


@router.get("/{symbol}/detail")
def fund_detail(symbol: str):
    """Bir fonun detay sayfası: teknik sinyaller + kural tabanlı görünüm (varsa,
    DB'deki fiyat geçmişinden). Fonlar için borsapy fundamentals/KAP haberleri yok."""
    symbol = symbol.strip().upper()

    with Session(engine) as session:
        instrument = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
        signals = None
        stance = None
        price_history: list[dict] = []
        if instrument is not None:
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

    return {
        "symbol": symbol,
        "name": instrument.name if instrument else symbol,
        "instrument_id": instrument.id if instrument else None,
        "watched": instrument is not None and instrument.active,
        "signals": signals,
        "stance": stance,
        "price_history": price_history,
    }
