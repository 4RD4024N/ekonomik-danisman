"""Portföy modülü (Faz 1d) — pozisyon CRUD + güncel fiyatla değerleme.

Tüm portföy verisi yalnızca localde SQLite'ta tutulur (PLAN.md § 5.4 Gizlilik).
Değerleme, Price tablosundaki en son kapanışı kullanır — güncel olması için önce
/api/ingest/run çağrılmış olmalı; veri yoksa pozisyon "fiyat yok" olarak gösterilir,
hata fırlatılmaz.
"""

from __future__ import annotations

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.db import engine
from app.models import AssetClass, Instrument, PortfolioPosition, Price

log = structlog.get_logger()
router = APIRouter(prefix="/api/portfolio")


class PositionCreate(BaseModel):
    instrument_id: int | None = None
    manual_label: str = ""
    asset_class: AssetClass
    quantity: float
    avg_cost: float
    currency: str = "TRY"
    notes: str = ""


class PositionUpdate(BaseModel):
    quantity: float | None = None
    avg_cost: float | None = None
    notes: str | None = None


def _latest_close(session: Session, instrument_id: int) -> float | None:
    price = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument_id)
        .order_by(Price.date.desc())
        .limit(1)
    ).first()
    return price.close if price else None


def _serialize_position(session: Session, pos: PortfolioPosition) -> dict:
    label = pos.manual_label
    last_price = None
    if pos.instrument_id is not None:
        instrument = session.get(Instrument, pos.instrument_id)
        if instrument is not None:
            label = instrument.name
            last_price = _latest_close(session, pos.instrument_id)

    cost_basis = pos.quantity * pos.avg_cost
    market_value = pos.quantity * last_price if last_price is not None else None
    pnl = (market_value - cost_basis) if market_value is not None else None
    pnl_pct = (pnl / cost_basis * 100) if pnl is not None and cost_basis else None

    return {
        "id": pos.id,
        "instrument_id": pos.instrument_id,
        "label": label or "İsimsiz pozisyon",
        "asset_class": pos.asset_class,
        "quantity": pos.quantity,
        "avg_cost": pos.avg_cost,
        "currency": pos.currency,
        "notes": pos.notes,
        "last_price": last_price,
        "cost_basis": round(cost_basis, 2),
        "market_value": round(market_value, 2) if market_value is not None else None,
        "pnl": round(pnl, 2) if pnl is not None else None,
        "pnl_pct": round(pnl_pct, 2) if pnl_pct is not None else None,
    }


@router.get("")
def list_positions():
    with Session(engine) as session:
        positions = session.exec(select(PortfolioPosition)).all()
        items = [_serialize_position(session, p) for p in positions]

    total_cost = sum(i["cost_basis"] for i in items)
    total_value = sum(i["market_value"] for i in items if i["market_value"] is not None)
    priced_count = sum(1 for i in items if i["market_value"] is not None)

    by_class: dict[str, float] = {}
    for i in items:
        if i["market_value"] is not None:
            by_class[i["asset_class"]] = by_class.get(i["asset_class"], 0.0) + i["market_value"]

    return {
        "items": items,
        "summary": {
            "total_cost_basis": round(total_cost, 2),
            "total_market_value": round(total_value, 2) if priced_count else None,
            "total_pnl": round(total_value - total_cost, 2) if priced_count == len(items) and items else None,
            "positions_count": len(items),
            "priced_count": priced_count,
            "by_asset_class": {k: round(v, 2) for k, v in by_class.items()},
        },
    }


@router.post("")
def create_position(payload: PositionCreate):
    if payload.instrument_id is None and not payload.manual_label.strip():
        raise HTTPException(400, "instrument_id veya manual_label alanlarından biri zorunludur")
    if payload.quantity <= 0:
        raise HTTPException(400, "quantity 0'dan büyük olmalı")
    if payload.avg_cost < 0:
        raise HTTPException(400, "avg_cost negatif olamaz")

    with Session(engine) as session:
        if payload.instrument_id is not None:
            instrument = session.get(Instrument, payload.instrument_id)
            if instrument is None:
                raise HTTPException(404, "instrument_id bulunamadı")

        pos = PortfolioPosition(
            instrument_id=payload.instrument_id,
            manual_label=payload.manual_label.strip(),
            asset_class=payload.asset_class,
            quantity=payload.quantity,
            avg_cost=payload.avg_cost,
            currency=payload.currency,
            notes=payload.notes,
        )
        session.add(pos)
        session.commit()
        session.refresh(pos)
        result = _serialize_position(session, pos)
    log.info("portfolio.position_created", id=result["id"], label=result["label"])
    return result


@router.patch("/{position_id}")
def update_position(position_id: int, payload: PositionUpdate):
    with Session(engine) as session:
        pos = session.get(PortfolioPosition, position_id)
        if pos is None:
            raise HTTPException(404, "Pozisyon bulunamadı")
        if payload.quantity is not None:
            if payload.quantity <= 0:
                raise HTTPException(400, "quantity 0'dan büyük olmalı")
            pos.quantity = payload.quantity
        if payload.avg_cost is not None:
            if payload.avg_cost < 0:
                raise HTTPException(400, "avg_cost negatif olamaz")
            pos.avg_cost = payload.avg_cost
        if payload.notes is not None:
            pos.notes = payload.notes
        session.add(pos)
        session.commit()
        session.refresh(pos)
        result = _serialize_position(session, pos)
    log.info("portfolio.position_updated", id=position_id)
    return result


@router.delete("/{position_id}")
def delete_position(position_id: int):
    with Session(engine) as session:
        pos = session.get(PortfolioPosition, position_id)
        if pos is None:
            raise HTTPException(404, "Pozisyon bulunamadı")
        session.delete(pos)
        session.commit()
    log.info("portfolio.position_deleted", id=position_id)
    return {"deleted": True, "id": position_id}


@router.get("/instruments")
def list_instruments_for_picker():
    """Pozisyon eklerken 'hangi enstrüman' seçimi için basit liste."""
    with Session(engine) as session:
        instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712
        return {
            "items": [
                {"id": i.id, "symbol": i.symbol, "name": i.name, "asset_class": i.asset_class, "currency": i.currency}
                for i in instruments
            ]
        }
