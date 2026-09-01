"""TEFAS fon arama/ekleme/detay testleri — market_tefas ağ çağrıları mock'lanır."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(autouse=True)
def _accept_disclaimer_once(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def test_search_returns_empty_for_short_query():
    with TestClient(app) as client:
        res = client.get("/api/funds/search?q=a")
        assert res.status_code == 200
        assert res.json()["items"] == []


def test_search_calls_market_tefas_and_marks_existing():
    fake_results = [
        {"symbol": "AAL", "name": "ATA PORTFÖY PARA PİYASASI (TL) FONU"},
        {"symbol": "GYP", "name": "GARANTİ PORTFÖY PARA PİYASASI FONU"},
    ]
    with patch("app.api.routes_funds.market_tefas.search_funds", return_value=fake_results):
        with TestClient(app) as client:
            res = client.get("/api/funds/search?q=para")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 2
    assert items[0]["symbol"] == "AAL"
    assert items[0]["already_added"] is False


def test_add_and_list_watched_fund():
    with TestClient(app) as client:
        res = client.post("/api/funds/add", json={"symbol": "aal", "name": "ATA Para Piyasası"})
        assert res.status_code == 200
        body = res.json()
        assert body["symbol"] == "AAL"
        assert body["already_existed"] is False

        watched = client.get("/api/funds/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert "AAL" in symbols


def test_add_same_fund_twice_is_idempotent():
    with TestClient(app) as client:
        client.post("/api/funds/add", json={"symbol": "AAL", "name": "ATA Para Piyasası"})
        res2 = client.post("/api/funds/add", json={"symbol": "AAL", "name": "ATA Para Piyasası"})
        assert res2.json()["already_existed"] is True

        watched = client.get("/api/funds/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert symbols.count("AAL") == 1


def test_remove_fund_deactivates_it():
    with TestClient(app) as client:
        client.post("/api/funds/add", json={"symbol": "GYP", "name": "Garanti Para Piyasası"})
        del_res = client.delete("/api/funds/GYP")
        assert del_res.status_code == 200

        watched = client.get("/api/funds/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert "GYP" not in symbols


def test_remove_nonexistent_fund_returns_404():
    with TestClient(app) as client:
        res = client.delete("/api/funds/NOPE")
        assert res.status_code == 404


def test_added_fund_has_fund_asset_class():
    from sqlmodel import Session, select

    import app.db as db
    from app.models import AssetClass, Instrument

    with TestClient(app) as client:
        client.post("/api/funds/add", json={"symbol": "AAL", "name": "ATA Para Piyasası"})

    with Session(db.engine) as session:
        inst = session.exec(select(Instrument).where(Instrument.symbol == "AAL")).first()
        assert inst is not None
        assert inst.asset_class == AssetClass.FUND
        assert inst.data_source == "tefas"


def test_fund_detail_returns_no_signals_when_instrument_missing():
    with TestClient(app) as client:
        res = client.get("/api/funds/NOPE/detail")
    assert res.status_code == 200
    body = res.json()
    assert body["symbol"] == "NOPE"
    assert body["signals"] is None
    assert body["stance"] is None


def test_fund_detail_uses_existing_instrument_signals():
    with TestClient(app) as client:
        client.post("/api/funds/add", json={"symbol": "AAL", "name": "ATA Para Piyasası"})
        res = client.get("/api/funds/AAL/detail")
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "ATA Para Piyasası"
    assert body["signals"] is not None
    assert body["signals"]["trend"] == "yetersiz_veri"  # fiyat verisi yok
    assert body["stance"]["action_label"] == "TUT"
