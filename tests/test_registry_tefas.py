"""registry.fetch_prices_for_instrument()'ın TEFAS dalını doğrular."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

from app.ingestion.base import PricePoint
from app.ingestion.registry import fetch_prices_for_instrument
from app.models import AssetClass, Instrument


def test_fetch_prices_uses_market_tefas_for_tefas_data_source():
    inst = Instrument(
        id=1, symbol="AAL", name="ATA Para Piyasası", asset_class=AssetClass.FUND,
        currency="TRY", data_source="tefas",
    )
    fake_points = [PricePoint(date=datetime(2026, 8, 1), close=3.5)]
    with patch(
        "app.ingestion.registry.market_tefas.fetch_history", return_value=fake_points
    ) as mock_fetch:
        points, result = fetch_prices_for_instrument(inst)
    mock_fetch.assert_called_once_with("AAL")
    assert points == fake_points
    assert result.ok is True
    assert result.source == "tefas"


def test_fetch_prices_tefas_no_fallback_on_failure():
    inst = Instrument(
        id=1, symbol="ZZZ", name="Bilinmeyen Fon", asset_class=AssetClass.FUND,
        currency="TRY", data_source="tefas",
    )
    with patch("app.ingestion.registry.market_tefas.fetch_history", return_value=[]):
        points, result = fetch_prices_for_instrument(inst)
    assert points == []
    assert result.ok is False
    assert result.source == "tefas"
