"""ingest_all_prices upsert davranışı — gün-içi/geç düzeltmeleri yakalar mı?

Kullanıcı sorunu: "veri çek'e bassam bile aynı verileri görüyorum" — çünkü
eski kod aynı gün için mevcut satırı ATLIYORDU. Artık son RECENT_UPSERT_DAYS
günün kapanışı, kaynaktaki güncel değerle güncelleniyor.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from sqlmodel import Session, select

import app.db as db
from app.ingestion.base import PricePoint
from app.ingestion.registry import ingest_all_prices
from app.models import AssetClass, Instrument, Price


@pytest.fixture(autouse=True)
def _db(fresh_db):
    yield


def _instrument(symbol: str) -> int:
    with Session(db.engine) as s:
        inst = Instrument(symbol=symbol, name=symbol, asset_class=AssetClass.BIST, currency="TRY")
        s.add(inst)
        s.commit()
        s.refresh(inst)
        return inst.id


def _seed_prices(iid: int, days: dict[int, float]) -> None:
    """days: {gün_öncesi: kapanış} — bugünden geriye."""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    with Session(db.engine) as s:
        for ago, close in days.items():
            s.add(Price(instrument_id=iid, date=today - timedelta(days=ago), close=close, source="seed"))
        s.commit()


def _closes(iid: int) -> dict:
    with Session(db.engine) as s:
        rows = s.exec(select(Price).where(Price.instrument_id == iid)).all()
        return {r.date.date(): r.close for r in rows}


def test_todays_price_is_updated_not_skipped():
    iid = _instrument("UPS.IS")
    _seed_prices(iid, {0: 100.0, 1: 99.0, 5: 90.0})
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    # Kaynak bugün için FARKLI (güncel) bir fiyat dönüyor
    fresh = [
        PricePoint(date=today - timedelta(days=5), close=90.0),
        PricePoint(date=today - timedelta(days=1), close=99.0),
        PricePoint(date=today, close=105.5),  # 100.0 -> 105.5 güncellenmeli
    ]
    with patch("app.ingestion.registry.fetch_prices_for_instrument") as mf:
        from app.ingestion.base import FetchResult

        mf.return_value = (fresh, FetchResult(source="mock", ok=True))
        with Session(db.engine) as s:
            res = ingest_all_prices(s)

    assert _closes(iid)[today.date()] == 105.5
    assert res["UPS.IS"].rows_written == 1  # yalnızca bugün güncellendi


def test_old_price_not_touched_only_recent_window():
    iid = _instrument("OLD.IS")
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    _seed_prices(iid, {30: 50.0, 0: 100.0})

    fresh = [
        PricePoint(date=today - timedelta(days=30), close=999.0),  # çok eski — DOKUNULMAMALI
        PricePoint(date=today, close=100.0),  # aynı — değişiklik yok
    ]
    with patch("app.ingestion.registry.fetch_prices_for_instrument") as mf:
        from app.ingestion.base import FetchResult

        mf.return_value = (fresh, FetchResult(source="mock", ok=True))
        with Session(db.engine) as s:
            ingest_all_prices(s)

    assert _closes(iid)[(today - timedelta(days=30)).date()] == 50.0  # değişmedi


def test_new_day_is_added():
    iid = _instrument("NEW.IS")
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    _seed_prices(iid, {1: 100.0})

    fresh = [
        PricePoint(date=today - timedelta(days=1), close=100.0),
        PricePoint(date=today, close=101.0),  # yeni gün
    ]
    with patch("app.ingestion.registry.fetch_prices_for_instrument") as mf:
        from app.ingestion.base import FetchResult

        mf.return_value = (fresh, FetchResult(source="mock", ok=True))
        with Session(db.engine) as s:
            res = ingest_all_prices(s)

    assert today.date() in _closes(iid)
    assert res["NEW.IS"].rows_written == 1


def test_tz_aware_source_date_matches_naive_db_row():
    """borsapy tz-aware datetime döner; DB satırları naive. Eşleşme kurulmalı."""
    from zoneinfo import ZoneInfo

    iid = _instrument("TZ.IS")
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    _seed_prices(iid, {0: 100.0})

    aware_today = today.replace(hour=9, tzinfo=ZoneInfo("Europe/Istanbul"))
    fresh = [PricePoint(date=aware_today, close=123.0)]
    with patch("app.ingestion.registry.fetch_prices_for_instrument") as mf:
        from app.ingestion.base import FetchResult

        mf.return_value = (fresh, FetchResult(source="mock", ok=True))
        with Session(db.engine) as s:
            res = ingest_all_prices(s)

    assert _closes(iid)[today.date()] == 123.0  # yeni satır DEĞİL, güncelleme
    assert res["TZ.IS"].rows_written == 1
