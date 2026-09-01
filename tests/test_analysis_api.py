"""/api/analysis endpoint testleri — analiz üretimi, geçmiş listesi, ingest_first."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

import app.db as db
from app.ingestion.base import FetchResult
from app.main import app
from app.models import AssetClass, Instrument, Price


@pytest.fixture(autouse=True)
def _accept(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def _seed(symbol: str, n: int = 30) -> int:
    base = datetime(2026, 1, 1)
    with Session(db.engine) as session:
        inst = Instrument(symbol=symbol, name=symbol, asset_class=AssetClass.BIST, currency="TRY")
        session.add(inst)
        session.commit()
        session.refresh(inst)
        for i in range(n):
            session.add(
                Price(instrument_id=inst.id, date=base + timedelta(days=i), close=100.0 + i, source="t")
            )
        session.commit()
        return inst.id


def test_run_without_ingest_produces_and_saves_analysis():
    _seed("ANL.IS")
    with TestClient(app) as client:
        r = client.post("/api/analysis/run?use_llm=false&ingest_first=false")
        assert r.status_code == 200
        body = r.json()
        assert body["ingest_meta"] is None
        assert body["markdown_report"]
        assert body["id"] >= 1


def test_run_appears_in_history_with_timestamp_and_preview():
    _seed("HIST.IS")
    with TestClient(app) as client:
        client.post("/api/analysis/run?use_llm=false&ingest_first=false")
        client.post("/api/analysis/run?use_llm=false&ingest_first=false")

        r = client.get("/api/analysis/history")
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 2
        # Yeniden eskiye sıralı
        assert items[0]["created_at"] >= items[1]["created_at"]
        for it in items:
            assert "created_at" in it and it["created_at"]
            assert "preview" in it


def test_history_item_can_be_fetched_by_id():
    _seed("BYID.IS")
    with TestClient(app) as client:
        run = client.post("/api/analysis/run?use_llm=false&ingest_first=false").json()
        got = client.get(f"/api/analysis/{run['id']}").json()
        assert got["exists"] is True
        assert got["id"] == run["id"]
        assert got["markdown_report"] == run["markdown_report"]


def test_run_with_ingest_first_calls_ingestion():
    _seed("ING.IS")
    ok = FetchResult(source="test", ok=True, points_fetched=1)
    with (
        patch("app.api.routes_analysis.ingest_all_prices", return_value={"ING.IS": ok}) as mp,
        patch("app.api.routes_analysis.ingest_all_macro", return_value={"VIX": ok}) as mm,
        patch("app.api.routes_analysis.ingest_all_news", return_value={"rss": ok}) as mn,
        patch("app.api.routes_analysis.run_alert_checks", return_value={}),
    ):
        with TestClient(app) as client:
            r = client.post("/api/analysis/run?use_llm=false&ingest_first=true")
        assert r.status_code == 200
        mp.assert_called_once()
        mm.assert_called_once()
        mn.assert_called_once()
        meta = r.json()["ingest_meta"]
        assert meta["prices_ok"] == 1
        assert meta["prices_total"] == 1
        assert meta["macro_ok"] == 1
        assert meta["news_ok"] == 1
        assert "price_rows_written" in meta


def test_data_status_records_last_ingest_per_category():
    _seed("STAT.IS")
    with (
        patch("app.api.routes_analysis.ingest_all_prices", return_value={}),
        patch("app.api.routes_analysis.ingest_all_macro", return_value={}),
        patch("app.api.routes_analysis.ingest_all_news", return_value={}),
        patch("app.api.routes_analysis.run_alert_checks", return_value={}),
    ):
        with TestClient(app) as client:
            # başlangıçta hiçbir kategori kaydı yok
            before = client.get("/api/data-status").json()["categories"]
            assert all(v is None for v in before.values())

            client.post("/api/analysis/run?use_llm=false&ingest_first=true")

            after = client.get("/api/data-status").json()["categories"]
            assert after["analysis"] is not None
            assert after["analysis"]["rows_written"] == 1
            assert after["prices"] is not None  # ingest_first her kategoriyi loglar
            assert "ran_at" in after["analysis"]


def test_run_ingest_first_is_default_true():
    _seed("DEF.IS")
    with (
        patch("app.api.routes_analysis.ingest_all_prices", return_value={}) as mp,
        patch("app.api.routes_analysis.ingest_all_macro", return_value={}),
        patch("app.api.routes_analysis.ingest_all_news", return_value={}),
        patch("app.api.routes_analysis.run_alert_checks", return_value={}),
    ):
        with TestClient(app) as client:
            client.post("/api/analysis/run?use_llm=false")  # ingest_first belirtilmedi
        mp.assert_called_once()
