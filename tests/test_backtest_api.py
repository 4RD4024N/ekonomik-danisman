"""Backtest API route testi — /api/backtest/run uçtan uca."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import app.db as db
from app.main import app
from app.models import AssetClass, Instrument, Price


@pytest.fixture(autouse=True)
def _accept_disclaimer_once(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def test_backtest_run_returns_valid_shape_with_no_price_data():
    """Hiç fiyat verisi olmadan bile (seed enstrümanları var ama Price boş) hata
    fırlatmamalı, boş/None sonuçlar dönmeli."""
    with TestClient(app) as client:
        res = client.get("/api/backtest/run")
    assert res.status_code == 200
    body = res.json()
    assert "instruments" in body
    assert "aggregate" in body
    assert isinstance(body["instruments"], list)
    assert isinstance(body["aggregate"], list)


def test_backtest_run_does_not_leak_raw_returns_field():
    """_raw_returns iç alanı hiçbir zaman JSON yanıtına sızmamalı."""
    with Session(db.engine) as session:
        existing = session.exec(select(Instrument).where(Instrument.symbol == "TESTBT")).first()
        if existing is None:
            inst = Instrument(symbol="TESTBT", name="Test BT", asset_class=AssetClass.BIST, currency="TRY")
            session.add(inst)
            session.commit()
            session.refresh(inst)
        else:
            inst = existing
        base_date = datetime(2024, 1, 1)
        for i in range(250):
            session.add(Price(instrument_id=inst.id, date=base_date + timedelta(days=i), close=100.0 + i * 0.3))
        session.commit()

    with TestClient(app) as client:
        res = client.get("/api/backtest/run")
    assert res.status_code == 200
    body_text = res.text
    assert "_raw_returns" not in body_text
    assert "raw_returns" not in body_text
