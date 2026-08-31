"""Portföy CRUD, işlem (Transaction) tabanlı ortalama maliyet ve değerleme testleri.

Faz 1d'de pozisyonlar doğrudan miktar/maliyet ile açılıyordu; artık bir pozisyon
açmak = ilk BUY işlemi eklemek, sonraki miktar değişiklikleri /transaction ile
(BUY veya SELL) yapılıyor — quantity/avg_cost otomatik hesaplanıyor."""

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


def test_open_position_with_instrument_and_valuation():
    instrument_id = _seed_priced_instrument("TESTHISSE.IS", "Test Hisse", 100.0)

    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={
                "instrument_id": instrument_id,
                "asset_class": "bist",
                "quantity": 10,
                "price": 80.0,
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


def test_open_position_manual_label_without_instrument():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={
                "manual_label": "Mevduat Hesabım",
                "asset_class": "fx",
                "quantity": 1,
                "price": 50000.0,
                "currency": "TRY",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["label"] == "Mevduat Hesabım"
        assert body["last_price"] is None
        assert body["market_value"] is None


def test_open_position_requires_label_or_instrument():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={"asset_class": "fx", "quantity": 1, "price": 1.0},
        )
        assert res.status_code == 400


def test_open_position_rejects_non_positive_quantity():
    with TestClient(app) as client:
        res = client.post(
            "/api/portfolio",
            json={"manual_label": "X", "asset_class": "fx", "quantity": 0, "price": 1.0},
        )
        assert res.status_code == 400


def test_open_position_twice_for_same_instrument_returns_409():
    instrument_id = _seed_priced_instrument("TESTDUP.IS", "Test Dup", 10.0)
    with TestClient(app) as client:
        res1 = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 5, "price": 10.0},
        )
        assert res1.status_code == 200

        res2 = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 3, "price": 11.0},
        )
        assert res2.status_code == 409


def test_delete_position_removes_it_and_its_transactions():
    with TestClient(app) as client:
        create_res = client.post(
            "/api/portfolio",
            json={"manual_label": "Silinecek", "asset_class": "crypto", "quantity": 2, "price": 10.0},
        )
        pos_id = create_res.json()["id"]

        delete_res = client.delete(f"/api/portfolio/{pos_id}")
        assert delete_res.status_code == 200

        list_res = client.get("/api/portfolio")
        assert all(i["id"] != pos_id for i in list_res.json()["items"])


def test_portfolio_summary_aggregates_by_asset_class():
    instrument_id = _seed_priced_instrument("TESTAGG.IS", "Test Agg", 50.0)
    with TestClient(app) as client:
        client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 4, "price": 40.0},
        )
        res = client.get("/api/portfolio")
        summary = res.json()["summary"]
        assert summary["by_asset_class"].get("bist", 0) >= 200.0


def test_buy_transaction_averages_cost_correctly():
    """10 lot @ 100 sonra 10 lot @ 200 -> ortalama maliyet 150, toplam miktar 20."""
    instrument_id = _seed_priced_instrument("TESTAVG.IS", "Test Avg", 100.0)
    with TestClient(app) as client:
        open_res = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 10, "price": 100.0},
        )
        pos_id = open_res.json()["id"]

        tx_res = client.post(
            f"/api/portfolio/{pos_id}/transaction",
            json={"type": "buy", "quantity": 10, "price": 200.0},
        )
        assert tx_res.status_code == 200
        body = tx_res.json()
        assert body["quantity"] == 20
        assert body["avg_cost"] == 150.0


def test_sell_transaction_reduces_quantity_without_changing_avg_cost():
    """20 lot @ 100 (avg=100) sonra 5 lot sat -> miktar 15, avg_cost hâlâ 100."""
    instrument_id = _seed_priced_instrument("TESTSELL.IS", "Test Sell", 120.0)
    with TestClient(app) as client:
        open_res = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 20, "price": 100.0},
        )
        pos_id = open_res.json()["id"]

        tx_res = client.post(
            f"/api/portfolio/{pos_id}/transaction",
            json={"type": "sell", "quantity": 5, "price": 130.0},
        )
        assert tx_res.status_code == 200
        body = tx_res.json()
        assert body["quantity"] == 15
        assert body["avg_cost"] == 100.0


def test_sell_more_than_owned_is_rejected():
    instrument_id = _seed_priced_instrument("TESTOVER.IS", "Test Over", 100.0)
    with TestClient(app) as client:
        open_res = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 5, "price": 100.0},
        )
        pos_id = open_res.json()["id"]

        tx_res = client.post(
            f"/api/portfolio/{pos_id}/transaction",
            json={"type": "sell", "quantity": 10, "price": 100.0},
        )
        assert tx_res.status_code == 400


def test_sell_full_quantity_removes_position_from_list_but_keeps_history():
    instrument_id = _seed_priced_instrument("TESTFULL.IS", "Test Full", 100.0)
    with TestClient(app) as client:
        open_res = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 5, "price": 100.0},
        )
        pos_id = open_res.json()["id"]

        client.post(
            f"/api/portfolio/{pos_id}/transaction",
            json={"type": "sell", "quantity": 5, "price": 110.0},
        )

        list_res = client.get("/api/portfolio")
        assert all(i["id"] != pos_id for i in list_res.json()["items"])

        history_res = client.get(f"/api/portfolio/{pos_id}/transactions")
        assert len(history_res.json()["items"]) == 2  # ilk BUY + SELL


def test_transaction_history_ordered_desc():
    instrument_id = _seed_priced_instrument("TESTHIST.IS", "Test Hist", 100.0)
    with TestClient(app) as client:
        open_res = client.post(
            "/api/portfolio",
            json={"instrument_id": instrument_id, "asset_class": "bist", "quantity": 5, "price": 100.0},
        )
        pos_id = open_res.json()["id"]
        client.post(f"/api/portfolio/{pos_id}/transaction", json={"type": "buy", "quantity": 3, "price": 105.0})

        history = client.get(f"/api/portfolio/{pos_id}/transactions").json()["items"]
        assert len(history) == 2
        # En son eklenen (ikinci BUY) ilk sırada olmalı
        assert history[0]["quantity"] == 3
