"""Varsayılan izlenecek enstrüman listesi — PLAN.md Bölüm 11 madde 6.

Kullanıcı bunları Ayarlar sayfasından değiştirebilir/genişletebilir.
"""

from __future__ import annotations

from sqlmodel import Session, select

from app.models import AssetClass, Instrument

DEFAULT_INSTRUMENTS: list[dict] = [
    {"symbol": "XU100.IS", "name": "BIST 100", "asset_class": AssetClass.BIST, "currency": "TRY"},
    {"symbol": "USDTRY=X", "name": "USD/TRY", "asset_class": AssetClass.FX, "currency": "TRY"},
    {"symbol": "EURTRY=X", "name": "EUR/TRY", "asset_class": AssetClass.FX, "currency": "TRY"},
    {"symbol": "GC=F", "name": "Ons Altın (Gold Futures)", "asset_class": AssetClass.COMMODITY, "currency": "USD"},
    {"symbol": "BZ=F", "name": "Brent Petrol", "asset_class": AssetClass.COMMODITY, "currency": "USD"},
    {"symbol": "BTC-USD", "name": "Bitcoin", "asset_class": AssetClass.CRYPTO, "currency": "USD"},
    {"symbol": "ETH-USD", "name": "Ethereum", "asset_class": AssetClass.CRYPTO, "currency": "USD"},
    {"symbol": "^GSPC", "name": "S&P 500", "asset_class": AssetClass.GLOBAL_EQUITY, "currency": "USD"},
    {"symbol": "^NDX", "name": "Nasdaq 100", "asset_class": AssetClass.GLOBAL_EQUITY, "currency": "USD"},
    {"symbol": "^TNX", "name": "US 10Y Tahvil Getirisi", "asset_class": AssetClass.RATE_BOND, "currency": "USD"},
    {"symbol": "DX-Y.NYB", "name": "Dolar Endeksi (DXY)", "asset_class": AssetClass.FX, "currency": "USD"},
]


def seed_default_instruments(session: Session) -> int:
    """Eksik olan varsayılan enstrümanları ekler. Kaç tanesinin eklendiğini döner."""
    added = 0
    for item in DEFAULT_INSTRUMENTS:
        existing = session.exec(
            select(Instrument).where(Instrument.symbol == item["symbol"])
        ).first()
        if existing is None:
            session.add(Instrument(**item))
            added += 1
    if added:
        session.commit()
    return added
