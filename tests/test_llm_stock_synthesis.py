"""Hisseye özel LLM sentezi (llm_stock_synthesis) testleri — mock'lu, gerçek API yok."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from sqlmodel import Session, SQLModel, create_engine

from app.analysis.llm_stock_synthesis import run_stock_synthesis
from app.analysis.prompts import StockSynthesis
from app.analysis.stock_stance import StockStance
from app.models import AssetClass


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def test_run_stock_synthesis_returns_none_without_api_key(monkeypatch):
    engine = _make_engine()
    from app import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    config.get_settings.cache_clear()

    stance = StockStance(symbol="ASELS", outlook="notr", outlook_label="Nötr")
    with Session(engine) as session:
        result, reason = run_stock_synthesis(session, "ASELS", "Aselsan", AssetClass.BIST, {}, stance, [])
    assert result is None
    assert reason == "no_api_key"

    config.get_settings.cache_clear()


def test_run_stock_synthesis_with_mocked_client():
    engine = _make_engine()
    from app import config

    import os

    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-fake-for-test"
    config.get_settings.cache_clear()

    fake_result = StockSynthesis(
        outlook_summary="Test özet",
        drivers=["Test gerekçe"],
        risks=["Test risk"],
        relevant_news_summary="Test haber özeti",
        uncertainty_note="Test not",
    )
    fake_text_block = MagicMock()
    fake_text_block.type = "text"
    fake_text_block.text = fake_result.model_dump_json()
    fake_response = MagicMock()
    fake_response.content = [fake_text_block]
    fake_response.usage = MagicMock(input_tokens=200, output_tokens=100)

    fake_client = MagicMock()
    fake_client.messages.create.return_value = fake_response

    stance = StockStance(symbol="ASELS", outlook="yukari", outlook_label="Yukarı eğilimli", reasons=["a"], related_news=[])

    with patch("app.analysis.llm_stock_synthesis.get_client", return_value=fake_client):
        with Session(engine) as session:
            result, reason = run_stock_synthesis(
                session, "ASELS", "Aselsan", AssetClass.BIST, {"trend": "yukari"}, stance, []
            )

    assert reason == "ok"
    assert result is not None
    assert result.outlook_summary == "Test özet"

    os.environ.pop("ANTHROPIC_API_KEY", None)
    config.get_settings.cache_clear()
