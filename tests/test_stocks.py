"""BIST hisse arama/ekleme/detay testleri — borsapy ağ çağrıları mock'lanır."""

from __future__ import annotations

from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Instrument


@pytest.fixture(autouse=True)
def _accept_disclaimer_once(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def test_search_returns_empty_for_short_query():
    with TestClient(app) as client:
        res = client.get("/api/stocks/search?q=a")
        assert res.status_code == 200
        assert res.json()["items"] == []


def test_search_calls_borsapy_and_marks_existing():
    fake_results = [
        {"symbol": "ASELS", "description": "ASELSAN ELEKTRONİK SANAYİ"},
        {"symbol": "THYAO", "description": "TÜRK HAVA YOLLARI"},
    ]
    with patch("borsapy.search", return_value=fake_results):
        with TestClient(app) as client:
            res = client.get("/api/stocks/search?q=asel")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 2
    assert items[0]["symbol"] == "ASELS"
    assert items[0]["already_added"] is False


def test_add_and_list_watched_stock():
    with TestClient(app) as client:
        res = client.post("/api/stocks/add", json={"symbol": "asels", "name": "ASELSAN"})
        assert res.status_code == 200
        body = res.json()
        assert body["symbol"] == "ASELS"
        assert body["already_existed"] is False

        watched = client.get("/api/stocks/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert "ASELS" in symbols


def test_add_same_stock_twice_is_idempotent():
    with TestClient(app) as client:
        client.post("/api/stocks/add", json={"symbol": "ASELS", "name": "ASELSAN"})
        res2 = client.post("/api/stocks/add", json={"symbol": "ASELS", "name": "ASELSAN"})
        assert res2.json()["already_existed"] is True

        watched = client.get("/api/stocks/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert symbols.count("ASELS") == 1


def test_remove_stock_deactivates_it():
    with TestClient(app) as client:
        client.post("/api/stocks/add", json={"symbol": "THYAO", "name": "THY"})
        del_res = client.delete("/api/stocks/THYAO")
        assert del_res.status_code == 200

        watched = client.get("/api/stocks/watched")
        symbols = [i["symbol"] for i in watched.json()["items"]]
        assert "THYAO" not in symbols


def test_remove_nonexistent_stock_returns_404():
    with TestClient(app) as client:
        res = client.delete("/api/stocks/NOPE")
        assert res.status_code == 404


def test_stock_detail_handles_missing_fundamentals_gracefully():
    fake_news_df = pd.DataFrame({"Date": [], "Title": [], "URL": []})
    with patch("app.api.routes_stocks.market_borsapy.fetch_fundamentals", return_value=None):
        with patch("app.api.routes_stocks.market_borsapy.fetch_company_news", return_value=[]):
            with TestClient(app) as client:
                res = client.get("/api/stocks/ASELS/detail")
    assert res.status_code == 200
    body = res.json()
    assert body["symbol"] == "ASELS"
    assert body["fundamentals"] is None
    assert body["news"] == []
    assert body["signals"] is None  # DB'de bu sembol için Instrument kaydı yok


def test_stock_detail_uses_existing_instrument_signals():
    import app.db as db
    from sqlmodel import Session

    from app.models import AssetClass

    with Session(db.engine) as session:
        session.add(Instrument(symbol="GARAN", name="Garanti BBVA", asset_class=AssetClass.BIST, currency="TRY", data_source="borsapy"))
        session.commit()

    with patch("app.api.routes_stocks.market_borsapy.fetch_fundamentals", return_value=None):
        with patch("app.api.routes_stocks.market_borsapy.fetch_company_news", return_value=[]):
            with TestClient(app) as client:
                res = client.get("/api/stocks/GARAN/detail")

    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "Garanti BBVA"
    assert body["signals"] is not None
    assert body["signals"]["trend"] == "yetersiz_veri"  # fiyat verisi yok
    # PLAN.md § 5.1.4 — AL/TUT/SAT rozeti: fiyat verisi yoksa TUT
    assert body["stance"]["action_label"] == "TUT"
