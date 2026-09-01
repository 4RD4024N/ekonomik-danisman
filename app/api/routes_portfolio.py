"""Portföy modülü — işlem tabanlı (Transaction) pozisyon yönetimi + güncel fiyatla değerleme.

Faz 1d'de pozisyonlar doğrudan miktar/maliyet girilerek oluşturuluyordu (PATCH ile
düzenleniyordu). Bu artık gerçek bir işlem defterine dönüştürüldü: her pozisyon bir
veya daha fazla BUY/SELL Transaction kaydından oluşur; quantity/avg_cost bu kayıtlardan
ağırlıklı ortalama maliyet yöntemiyle otomatik hesaplanır (recompute_position_from_
transactions). Kullanıcı miktarı elle değiştirmez — "500 TL'ye 10 lot aldım" gibi bir
işlem ekler, sistem geri kalanını hesaplar.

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

from app.analysis.indicators import compute_signals
from app.analysis.portfolio_advice import build_portfolio_advice
from app.analysis.stock_stance import compute_stance
from app.db import engine
from app.models import AssetClass, Instrument, PortfolioPosition, Price, Transaction, TransactionType

log = structlog.get_logger()
router = APIRouter(prefix="/api/portfolio")

# Görünüm hesaplanan (teknik + makro) varlık sınıfları — bunlar için pozisyon
# bazında AL/TUT/SAT rozeti ve gerekçe üretilir. Döviz/emtia/kripto gibi sınıflar
# stock_stance motorunun kapsamı dışında (o motor hisse/endeks odaklı).
_STANCE_ASSET_CLASSES = {AssetClass.BIST, AssetClass.GLOBAL_EQUITY}


class PositionOpen(BaseModel):
    """Yeni bir pozisyon açar — ilk BUY işlemiyle birlikte."""

    instrument_id: int | None = None
    manual_label: str = ""
    asset_class: AssetClass
    quantity: float
    price: float
    currency: str = "TRY"
    notes: str = ""


class TransactionCreate(BaseModel):
    type: TransactionType
    quantity: float
    price: float
    notes: str = ""


def recompute_position_from_transactions(session: Session, position_id: int) -> PortfolioPosition | None:
    """Bir pozisyonun quantity/avg_cost alanlarını, işlem geçmişinden ağırlıklı
    ortalama maliyet yöntemiyle yeniden hesaplar.

    Yöntem: BUY işlemleri mevcut maliyet havuzuna eklenir (miktar + toplam maliyet
    ağırlıklı ortalanır), SELL işlemleri yalnızca miktarı azaltır — avg_cost'u
    DEĞİŞTİRMEZ (standart "ortalama maliyet" muhasebesi; realized P&L ayrı hesaplanabilir
    ama bu ilk sürümde saklanmıyor, yalnızca kalan pozisyonun unrealized P&L'i gösterilir).
    """
    pos = session.get(PortfolioPosition, position_id)
    if pos is None:
        return None

    txs = session.exec(
        select(Transaction).where(Transaction.position_id == position_id).order_by(Transaction.executed_at.asc())
    ).all()

    qty = 0.0
    total_cost = 0.0
    for tx in txs:
        if tx.type == TransactionType.BUY:
            total_cost += tx.quantity * tx.price
            qty += tx.quantity
        else:  # SELL
            if qty > 0:
                avg = total_cost / qty
                sell_qty = min(tx.quantity, qty)
                total_cost -= avg * sell_qty
                qty -= sell_qty

    pos.quantity = qty
    pos.avg_cost = (total_cost / qty) if qty > 0 else 0.0
    session.add(pos)
    session.commit()
    session.refresh(pos)
    return pos


def _latest_close(session: Session, instrument_id: int) -> float | None:
    # En büyük id = aynı gün için en son yazılan satır (çift kayıt güvenliği).
    price = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument_id)
        .order_by(Price.date.desc(), Price.id.desc())
        .limit(1)
    ).first()
    return price.close if price else None


def _position_stance(session: Session, instrument: Instrument) -> dict | None:
    """Portföydeki bir enstrüman için deterministik AL/TUT/SAT rozeti + kısa gerekçe.
    Hisse detay sayfasındaki aynı motoru (compute_stance) kullanır; burada yalnızca
    portföy tablosunda göstermeye yetecek özet alanlar döner. Hesaplanamıyorsa
    (yetersiz fiyat verisi, kapsam dışı sınıf) None döner — hata fırlatmaz."""
    if instrument.asset_class not in _STANCE_ASSET_CLASSES:
        return None
    try:
        sig = compute_signals(session, instrument)
        stance = compute_stance(session, sig, instrument.symbol, instrument.name, instrument.asset_class)
    except Exception:  # noqa: BLE001 — görünüm bir yan bilgidir, portföyü bloke etmesin
        log.warning("portfolio.stance_failed", symbol=instrument.symbol, exc_info=True)
        return None
    return {
        "outlook": stance.outlook,
        "outlook_label": stance.outlook_label,
        "action_label": stance.action_label,
        "action_strength": stance.action_strength,
        "reasons": stance.reasons[:3],
        "counter_points": stance.counter_points[:3],
    }


def _serialize_position(session: Session, pos: PortfolioPosition, *, with_stance: bool = False) -> dict:
    label = pos.manual_label
    last_price = None
    symbol = None
    stance = None
    if pos.instrument_id is not None:
        instrument = session.get(Instrument, pos.instrument_id)
        if instrument is not None:
            label = instrument.name
            symbol = instrument.symbol
            last_price = _latest_close(session, pos.instrument_id)
            if with_stance:
                stance = _position_stance(session, instrument)

    cost_basis = pos.quantity * pos.avg_cost
    market_value = pos.quantity * last_price if last_price is not None else None
    pnl = (market_value - cost_basis) if market_value is not None else None
    pnl_pct = (pnl / cost_basis * 100) if pnl is not None and cost_basis else None

    return {
        "id": pos.id,
        "instrument_id": pos.instrument_id,
        "symbol": symbol,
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
        "stance": stance,
    }


@router.get("")
def list_positions():
    with Session(engine) as session:
        # Miktarı 0'a düşmüş (tamamen satılmış) pozisyonlar listede gösterilmez
        # ama silinmez — geçmişleri Transaction tablosunda kalır.
        positions = session.exec(select(PortfolioPosition).where(PortfolioPosition.quantity > 0)).all()
        items = [_serialize_position(session, p, with_stance=True) for p in positions]

    total_cost = sum(i["cost_basis"] for i in items)
    total_value = sum(i["market_value"] for i in items if i["market_value"] is not None)
    priced_count = sum(1 for i in items if i["market_value"] is not None)

    by_class: dict[str, float] = {}
    # Pozisyon bazında dağılım (her holding = bir dilim) — pasta grafiği için.
    # Yalnızca fiyatı olan pozisyonlar; değer TRY cinsinden (market_value zaten TRY).
    by_position: list[dict] = []
    for i in items:
        if i["market_value"] is not None:
            by_class[i["asset_class"]] = by_class.get(i["asset_class"], 0.0) + i["market_value"]
            by_position.append(
                {
                    "id": i["id"],
                    "label": i["label"],
                    "asset_class": i["asset_class"],
                    "market_value": i["market_value"],
                    "weight_pct": None,  # aşağıda doldurulur
                }
            )

    positioned_total = sum(p["market_value"] for p in by_position)
    for p in by_position:
        p["weight_pct"] = round(p["market_value"] / positioned_total * 100, 2) if positioned_total else None
    by_position.sort(key=lambda p: p["market_value"], reverse=True)

    return {
        "items": items,
        "summary": {
            "total_cost_basis": round(total_cost, 2),
            "total_market_value": round(total_value, 2) if priced_count else None,
            "total_pnl": round(total_value - total_cost, 2) if priced_count == len(items) and items else None,
            "positions_count": len(items),
            "priced_count": priced_count,
            "by_asset_class": {k: round(v, 2) for k, v in by_class.items()},
            "by_position": by_position,
        },
    }


@router.post("")
def open_position(payload: PositionOpen):
    """Yeni bir pozisyon açar — bu, aynı zamanda ilk BUY işlemini de oluşturur.
    Aynı instrument_id için zaten açık bir pozisyon varsa, yeni pozisyon açmak yerine
    o pozisyona BUY işlemi eklemesi için 409 döner (kullanıcı /transaction'ı kullanmalı)."""
    if payload.instrument_id is None and not payload.manual_label.strip():
        raise HTTPException(400, "instrument_id veya manual_label alanlarından biri zorunludur")
    if payload.quantity <= 0:
        raise HTTPException(400, "quantity 0'dan büyük olmalı")
    if payload.price < 0:
        raise HTTPException(400, "price negatif olamaz")

    with Session(engine) as session:
        if payload.instrument_id is not None:
            instrument = session.get(Instrument, payload.instrument_id)
            if instrument is None:
                raise HTTPException(404, "instrument_id bulunamadı")

            existing = session.exec(
                select(PortfolioPosition).where(
                    PortfolioPosition.instrument_id == payload.instrument_id,
                    PortfolioPosition.quantity > 0,
                )
            ).first()
            if existing is not None:
                raise HTTPException(
                    409,
                    f"Bu enstrüman için zaten açık bir pozisyon var (id={existing.id}). "
                    "Miktar eklemek için /api/portfolio/{position_id}/transaction kullanın.",
                )

        pos = PortfolioPosition(
            instrument_id=payload.instrument_id,
            manual_label=payload.manual_label.strip(),
            asset_class=payload.asset_class,
            quantity=0,
            avg_cost=0,
            currency=payload.currency,
            notes=payload.notes,
        )
        session.add(pos)
        session.commit()
        session.refresh(pos)

        session.add(
            Transaction(
                position_id=pos.id,
                type=TransactionType.BUY,
                quantity=payload.quantity,
                price=payload.price,
            )
        )
        session.commit()

        recompute_position_from_transactions(session, pos.id)
        session.refresh(pos)
        result = _serialize_position(session, pos)

    log.info("portfolio.position_opened", id=result["id"], label=result["label"])
    return result


@router.post("/{position_id}/transaction")
def add_transaction(position_id: int, payload: TransactionCreate):
    """Mevcut bir pozisyona alım (BUY) veya satım (SELL) işlemi ekler; pozisyonun
    quantity/avg_cost'u otomatik yeniden hesaplanır."""
    if payload.quantity <= 0:
        raise HTTPException(400, "quantity 0'dan büyük olmalı")
    if payload.price < 0:
        raise HTTPException(400, "price negatif olamaz")

    with Session(engine) as session:
        pos = session.get(PortfolioPosition, position_id)
        if pos is None:
            raise HTTPException(404, "Pozisyon bulunamadı")

        if payload.type == TransactionType.SELL:
            current = recompute_position_from_transactions(session, position_id)
            if current is not None and payload.quantity > current.quantity + 1e-9:
                raise HTTPException(
                    400,
                    f"Satış miktarı ({payload.quantity}) mevcut miktardan ({current.quantity}) fazla olamaz.",
                )

        session.add(
            Transaction(
                position_id=position_id,
                type=payload.type,
                quantity=payload.quantity,
                price=payload.price,
                notes=payload.notes,
            )
        )
        session.commit()

        updated = recompute_position_from_transactions(session, position_id)
        result = _serialize_position(session, updated)

    log.info("portfolio.transaction_added", position_id=position_id, type=payload.type, quantity=payload.quantity)
    return result


@router.get("/{position_id}/transactions")
def list_transactions(position_id: int):
    with Session(engine) as session:
        pos = session.get(PortfolioPosition, position_id)
        if pos is None:
            raise HTTPException(404, "Pozisyon bulunamadı")
        txs = session.exec(
            select(Transaction).where(Transaction.position_id == position_id).order_by(Transaction.executed_at.desc())
        ).all()
        return {
            "items": [
                {
                    "id": t.id,
                    "type": t.type,
                    "quantity": t.quantity,
                    "price": t.price,
                    "executed_at": t.executed_at.isoformat(),
                    "notes": t.notes,
                }
                for t in txs
            ]
        }


@router.delete("/{position_id}")
def delete_position(position_id: int):
    """Pozisyonu ve tüm işlem geçmişini kalıcı olarak siler (portföyden tamamen
    çıkarmak için — kısmi satış için /transaction ile SELL işlemi ekleyin)."""
    with Session(engine) as session:
        pos = session.get(PortfolioPosition, position_id)
        if pos is None:
            raise HTTPException(404, "Pozisyon bulunamadı")
        txs = session.exec(select(Transaction).where(Transaction.position_id == position_id)).all()
        for tx in txs:
            session.delete(tx)
        session.delete(pos)
        session.commit()
    log.info("portfolio.position_deleted", id=position_id)
    return {"deleted": True, "id": position_id}


@router.get("/advice")
def portfolio_advice():
    """Portföy aksiyon planı: her pozisyon için sade "ne yapmalı" + AL/TUT/SAT rozeti,
    ayrıca izleme listesinden alım adayları (deterministik, LLM'siz). PLAN.md § 5.1.4 /
    DISCLAIMER.md § 1.1 — kişiye özel yatırım tavsiyesi değildir."""
    from dataclasses import asdict

    with Session(engine) as session:
        advice = build_portfolio_advice(session)

    return {
        "generated_note": advice.generated_note,
        "summary": advice.summary,
        "holdings": [asdict(h) for h in advice.holdings],
        "buy_candidates": [asdict(c) for c in advice.buy_candidates],
    }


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
