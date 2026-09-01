"""TEFAS fon veri kaynağı testleri — pytefas.Crawler ağ çağrıları mock'lanır.

Kullanıcı talebi: "farklı fonlar ile ilgili mesela gyp-1 gibi para piyasası
fonları eurobond gibi şeyleri de belirtmeli" (PLAN.md § 5.2.1)."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

import pandas as pd
import pytest
from pytefas import TefasAPIError

from app.ingestion import market_tefas


def _fake_history_df():
    return pd.DataFrame(
        {
            "date": [pd.Timestamp("2026-08-01"), pd.Timestamp("2026-08-02")],
            "kind": ["YAT", "YAT"],
            "fund_code": ["AAL", "AAL"],
            "fund_name": ["ATA PORTFÖY PARA PİYASASI (TL) FONU"] * 2,
            "price": [3.500123, 3.501456],
        }
    )


def _fake_search_df():
    return pd.DataFrame(
        {
            "date": [pd.Timestamp("2026-08-28")] * 3,
            "kind": ["YAT"] * 3,
            "fund_code": ["AAL", "GYP", "XYZ"],
            "fund_name": [
                "ATA PORTFÖY PARA PİYASASI (TL) FONU",
                "GARANTİ PORTFÖY PARA PİYASASI FONU",
                "ALAKASIZ HİSSE SENEDİ FONU",
            ],
            "price": [3.5, 1.2, 10.0],
        }
    )


def test_fetch_history_maps_dataframe_to_pricepoints():
    with patch("pytefas.Crawler.fetch", return_value=_fake_history_df()):
        points = market_tefas.fetch_history("AAL", period="1mo")
    assert len(points) == 2
    assert points[0].close == pytest.approx(3.500123)
    assert points[0].date == datetime(2026, 8, 1)
    assert points[0].open is None  # TEFAS OHLC vermiyor


def test_fetch_history_returns_empty_on_empty_dataframe():
    with patch("pytefas.Crawler.fetch", return_value=pd.DataFrame()):
        points = market_tefas.fetch_history("ZZZINVALID")
    assert points == []


def test_fetch_history_returns_empty_on_api_error():
    def raise_error(self, *args, **kwargs):
        raise TefasAPIError("TEFAS API hata döndürdü")

    with patch("pytefas.Crawler.fetch", raise_error):
        points = market_tefas.fetch_history("AAL")
    assert points == []


def test_fetch_history_empty_symbol_returns_empty_without_network_call():
    with patch("pytefas.Crawler.fetch") as mock_fetch:
        points = market_tefas.fetch_history("")
    assert points == []
    mock_fetch.assert_not_called()


def test_search_funds_matches_by_code_and_name():
    with patch("pytefas.Crawler.fetch", return_value=_fake_search_df()):
        results = market_tefas.search_funds("para piyasası")
    symbols = [r["symbol"] for r in results]
    assert "AAL" in symbols
    assert "GYP" in symbols
    assert "XYZ" not in symbols


def test_search_funds_empty_query_returns_empty_without_network_call():
    """Kısa sorgu reddi routes_funds.py route seviyesinde yapılıyor (routes_stocks.py
    ile aynı desen) — modül fonksiyonunun kendi koruması yalnızca boş/whitespace
    sorgu için."""
    with patch("pytefas.Crawler.fetch") as mock_fetch:
        results = market_tefas.search_funds("")
    assert results == []
    mock_fetch.assert_not_called()


def test_search_funds_returns_empty_when_all_days_empty():
    with patch("pytefas.Crawler.fetch", return_value=pd.DataFrame()):
        results = market_tefas.search_funds("para piyasası")
    assert results == []
