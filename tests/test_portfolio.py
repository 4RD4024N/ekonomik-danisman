"""Faz 1d: portföy CRUD ve değerleme testleri."""

from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

import app.db as db
from app.main import app
from app.models import AssetClass, Instrument, Price


@pytest.fixture(autouse=True)
def _accept_disclaimer_once(fresh_db):
    # fresh_db parametresi: bu fixture'ın conftest.py'deki DB izolasyonundan SONRA
    # çalıştığını garantiler (pytest, bağımlılık grafiğine göre sıralar).
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def _seed_priced_instrument(symbol: str, name: str, close: float) -> int:
    with Session(db.engine) as session:
        existing = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
        if existing is None:
            inst = Instrument(symbol=symbol, name=name, asset_class=AssetClass.BIST, currency="TRY")
            session.add(inst)
            session.commit()
            session.refresh(inst)
        else:
            inst = existing
        session.add(Price(instrument_id=inst.id, date=datetime(2026, 1, 1), close=close))
        session.commit()
        return inst.id


def test_create_position_with_instrument_and_valuation():
    instrument_id = _seed_priced_instrument("TESTHISSE.IS", "Test Hisse", 100.0)

    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={
                "instrument_id": instrument_id,
                "asset_class": "bist",
                "quantity": 10,
                "avg_cost": 80.0,
                "currency": "TRY",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["label"] == "Test Hisse"
        assert body["last_price"] == 100.0
        assert body["cost_basis"] == 800.0
        assert body["market_value"] == 1000.0
        assert body["pnl"] == 200.0
        assert body["pnl_pct"] == 25.0


def test_create_position_manual_label_without_instrument():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={
                "manual_label": "Mevduat Hesabım",
                "asset_class": "fx",
                "quantity": 1,
                "avg_cost": 50000.0,
                "currency": "TRY",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["label"] == "Mevduat Hesabım"
        assert body["last_price"] is None
        assert body["market_value"] is None


def test_create_position_requires_label_or_instrument():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={"asset_class": "fx", "quantity": 1, "avg_cost": 1.0},
        )
        assert res.status_code == 400


def test_create_position_rejects_non_positive_quantity():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={"manual_label": "X", "asset_class": "fx", "quantity": 0, "avg_cost": 1.0},
        )
        assert res.status_code == 400


def test_update_and_delete_position():
    with TestClient(app) as client:
        create_res = client.post(
            "/api/portfolio",
            json={"manual_label": "Silinecek", "asset_class": "crypto", "quantity": 2, "avg_cost": 10.0},
        )
        pos_id = create_res.json()["id"]

        update_res = client.patch(f"/api/portfolio/{pos_id}", json={"quantity": 5})
        assert update_res.status_code == 200
        assert update_res.json()["quantity"] == 5

        delete_res = client.delete(f"/api/portfolio/{pos_id}")
        assert delete_res.status_code == 200

        list_res = client.get("/api/portfolio")
        assert all(i["id"] != pos_id for i in list_res.json()["items"])


def test_portfolio_summary_aggregates_by_asset_class():
    instrument_id = _seed_priced_instrument("TESTAGG.IS", "Test Agg", 50.0)
    with TestClient(app) as client:
        client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 4, "avg_cost": 40.0},
        )
        res = client.get("/api/portfolio")
        summary = res.json()["summary"]
        assert summary["by_asset_class"].get("bist", 0) >= 200.0
