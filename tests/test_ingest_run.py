"""'Şimdi Veri Çek' — POST /api/ingest/run testleri.

Eskiden bir SSE endpoint'i (/api/ingest/stream) vardı; EventSource + proxy
kırılganlığı yüzünden akış ilk aşamadan sonra kopup haberler hiç gelmiyordu, bu
yüzden düz senkron POST'a dönüldü. ingest fonksiyonları mock'lanır — gerçek ağ yok.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.ingestion.base import FetchResult
from app.main import app


@pytest.fixture(autouse=True)
def _accept_disclaimer_once(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def test_ingest_run_returns_flat_counters_for_all_categories():
    fake_prices = {
        "XU100.IS": FetchResult(source="yfinance", ok=True, points_fetched=5, rows_written=1),
        "USDTRY=X": FetchResult(source="yfinance", ok=True, points_fetched=5, rows_written=1),
    }
    fake_macro = {"VIX": FetchResult(source="fred", ok=True, points_fetched=3, rows_written=2)}
    fake_news = {
        "BBC": FetchResult(source="BBC", ok=True, points_fetched=10, rows_written=4),
        "AA": FetchResult(source="AA", ok=False, error="no_data"),
    }

    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=fake_prices), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=fake_macro), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=fake_news), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={"price_move": 2}):
        with TestClient(app) as client:
            res = client.post("/api/ingest/run")

    assert res.status_code == 200
    body = res.json()
    assert body["price_rows_written"] == 2
    assert body["price_sources_ok"] == 2
    assert body["price_sources_total"] == 2
    assert body["macro_rows_written"] == 2
    assert body["news_rows_written"] == 4
    assert body["news_sources_ok"] == 1
    assert body["news_sources_total"] == 2
    assert body["alerts_created"] == 2
    # kaynak-bazlı döküm de dönüyor
    assert body["detail"]["news"]["BBC"]["ok"] is True
    assert body["detail"]["news"]["AA"]["ok"] is False


def test_ingest_run_handles_all_sources_failing_gracefully():
    empty: dict = {}
    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=empty), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=empty), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=empty), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={}):
        with TestClient(app) as client:
            res = client.post("/api/ingest/run")

    assert res.status_code == 200
    body = res.json()
    assert body["price_rows_written"] == 0
    assert body["news_rows_written"] == 0
    assert body["news_sources_total"] == 0
    assert body["alerts_created"] == 0


def test_ingest_run_writes_ingest_log_rows_for_freshness_bar():
    """Her kategori için IngestLog satırı yazılmalı — panelin 'veri durumu' çubuğu
    ve /api/data-status bunu okur."""
    fake = {"x": FetchResult(source="x", ok=True, points_fetched=1, rows_written=1)}
    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=fake), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=fake), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=fake), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={"r": 1}):
        with TestClient(app) as client:
            client.post("/api/ingest/run")
            status = client.get("/api/data-status").json()

    cats = status["categories"]
    for key in ("prices", "macro", "news", "alerts"):
        assert cats[key] is not None, f"{key} için IngestLog satırı yazılmadı"
