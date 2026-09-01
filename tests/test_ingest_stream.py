"""SSE canlı veri çekme testleri — kullanıcı talebi: "veri çek butonuna
tıklanınca f5 e basmasam bile veri çekildikçe ilgili yerler dolmalı"
(PLAN.md § 5.3.1). ingest fonksiyonları mock'lanır — gerçek ağ çağrısı yok."""

from __future__ import annotations

import json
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


def _parse_sse_events(raw_text: str) -> list[dict]:
    events = []
    for line in raw_text.splitlines():
        if line.startswith("data:"):
            events.append(json.loads(line[len("data:"):].strip()))
    return events


def test_ingest_stream_emits_all_stages_in_order():
    fake_price_result = {"XU100.IS": FetchResult(source="yfinance", ok=True, points_fetched=5)}
    fake_macro_result = {"VIX": FetchResult(source="fred", ok=True, points_fetched=3)}
    fake_news_result = {"rss1": FetchResult(source="rss1", ok=True, points_fetched=2)}

    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=fake_price_result), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=fake_macro_result), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=fake_news_result), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={"price_move": 2}):
        with TestClient(app) as client:
            with client.stream("GET", "/api/ingest/stream") as response:
                assert response.status_code == 200
                assert response.headers["content-type"].startswith("text/event-stream")
                raw = "".join(response.iter_text())

    events = _parse_sse_events(raw)
    stages = [e["stage"] for e in events]
    assert stages == ["prices", "macro", "news", "alerts", "done"]

    prices_event = events[0]
    assert prices_event["result"]["XU100.IS"]["ok"] is True
    assert prices_event["result"]["XU100.IS"]["fetched"] == 5

    alerts_event = events[3]
    assert alerts_event["created"] == 2


def test_ingest_stream_handles_all_sources_failing_gracefully():
    empty_result: dict = {}
    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=empty_result), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=empty_result), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=empty_result), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={}):
        with TestClient(app) as client:
            with client.stream("GET", "/api/ingest/stream") as response:
                assert response.status_code == 200
                raw = "".join(response.iter_text())

    events = _parse_sse_events(raw)
    assert [e["stage"] for e in events] == ["prices", "macro", "news", "alerts", "done"]
    assert events[3]["created"] == 0


def test_ingest_run_endpoint_still_works_for_backward_compatibility():
    """POST /api/ingest/run korunuyor (geriye uyumluluk) — SSE endpoint'i yeni,
    eskisi kaldırılmadı."""
    empty_result: dict = {}
    with patch("app.api.routes_dashboard.ingest_all_prices", return_value=empty_result), \
         patch("app.api.routes_dashboard.ingest_all_macro", return_value=empty_result), \
         patch("app.api.routes_dashboard.ingest_all_news", return_value=empty_result), \
         patch("app.api.routes_dashboard.run_alert_checks", return_value={}):
        with TestClient(app) as client:
            res = client.post("/api/ingest/run")
    assert res.status_code == 200
    body = res.json()
    assert body["alerts_created"] == 0
    assert body["prices"] == {}
