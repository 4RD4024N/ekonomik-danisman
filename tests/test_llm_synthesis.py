"""Faz 2: LLM sentez katmanı testleri — gerçek API çağrısı yapılmaz, mock kullanılır.

Amaç: bütçe koruması, API-anahtarı-yok davranışı, gizlilik ayarı (send_portfolio_to_llm)
ve sistemin LLM'siz de doğru çalışmaya devam ettiğini doğrulamak.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock, patch

from sqlmodel import Session, SQLModel, create_engine

from app.analysis.event_extraction import run_event_extraction
from app.analysis.llm_client import (
    BudgetExceeded,
    check_budget,
    current_month_spend,
    estimate_cost,
    record_usage,
)
from app.analysis.llm_synthesis import _portfolio_summary, run_synthesis
from app.analysis.prompts import MODEL_SYNTHESIZE, NewsClassification
from app.models import AssetClass, NewsItem, PortfolioPosition


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def test_estimate_cost_matches_known_pricing():
    # Sonnet 5: $2/$10 per 1M — 1000 girdi + 500 çıktı token
    cost = estimate_cost(MODEL_SYNTHESIZE, input_tokens=1000, output_tokens=500)
    expected = 1000 / 1_000_000 * 2.00 + 500 / 1_000_000 * 10.00
    assert abs(cost - expected) < 1e-9


def test_record_usage_and_current_month_spend():
    engine = _make_engine()
    with Session(engine) as session:
        record_usage(session, model=MODEL_SYNTHESIZE, endpoint="test", input_tokens=100_000, output_tokens=10_000)
        spend = current_month_spend(session)
    assert spend > 0


def test_check_budget_raises_when_exceeded(monkeypatch):
    engine = _make_engine()
    from app import config

    config.get_settings.cache_clear()
    monkeypatch.setenv("LLM_MONTHLY_BUDGET_USD", "0.001")
    config.get_settings.cache_clear()

    with Session(engine) as session:
        record_usage(session, model=MODEL_SYNTHESIZE, endpoint="test", input_tokens=1_000_000, output_tokens=0)
        try:
            check_budget(session)
            assert False, "BudgetExceeded fırlatılmalıydı"
        except BudgetExceeded:
            pass

    config.get_settings.cache_clear()


def test_run_synthesis_returns_none_without_api_key(monkeypatch):
    engine = _make_engine()
    from app import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    config.get_settings.cache_clear()

    with Session(engine) as session:
        report, reason = run_synthesis(session, {"generated_at": "2026-01-01"})
    assert report is None
    assert reason == "no_api_key"

    config.get_settings.cache_clear()


def test_portfolio_summary_respects_privacy_setting(monkeypatch):
    engine = _make_engine()
    from app import config

    with Session(engine) as session:
        session.add(
            PortfolioPosition(
                manual_label="Gizli Pozisyonum",
                asset_class=AssetClass.BIST,
                quantity=10,
                avg_cost=100.0,
            )
        )
        session.commit()

        # send_portfolio_to_llm=false -> yalnızca anonim varlık sınıfı dağılımı
        monkeypatch.setenv("SEND_PORTFOLIO_TO_LLM", "false")
        config.get_settings.cache_clear()
        summary = _portfolio_summary(session)
        assert all("label" not in s for s in summary)
        assert summary == [{"asset_class": "bist", "position_count": 1}]

        # send_portfolio_to_llm=true -> pozisyon etiketi gönderilir
        monkeypatch.setenv("SEND_PORTFOLIO_TO_LLM", "true")
        config.get_settings.cache_clear()
        summary2 = _portfolio_summary(session)
        assert summary2[0]["label"] == "Gizli Pozisyonum"

    config.get_settings.cache_clear()


def test_run_synthesis_with_mocked_client_parses_successfully(monkeypatch):
    engine = _make_engine()
    from app import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-for-test")
    config.get_settings.cache_clear()

    fake_report_dict = {
        "market_regime_summary": "Test özet",
        "asset_class_views": [],
        "portfolio_observations": [],
        "watch_calendar": [],
        "uncertainty_note": "Test not",
    }

    from app.analysis.prompts import SynthesisReport

    fake_parsed = SynthesisReport(**fake_report_dict)
    fake_text_block = MagicMock()
    fake_text_block.type = "text"
    fake_text_block.text = fake_parsed.model_dump_json()
    fake_response = MagicMock()
    fake_response.content = [fake_text_block]
    fake_response.usage = MagicMock(input_tokens=500, output_tokens=200)

    fake_client = MagicMock()
    fake_client.messages.create.return_value = fake_response

    with patch("app.analysis.llm_synthesis.get_client", return_value=fake_client):
        with Session(engine) as session:
            report, reason = run_synthesis(session, {"generated_at": "2026-01-01"})

    assert reason == "ok"
    assert report is not None
    assert report.market_regime_summary == "Test özet"

    config.get_settings.cache_clear()


def test_run_event_extraction_returns_no_key_when_missing(monkeypatch):
    engine = _make_engine()
    from app import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    config.get_settings.cache_clear()

    with Session(engine) as session:
        session.add(NewsItem(source="Test", title="Başlık", url="http://x.invalid/1", raw_hash="h1"))
        session.commit()
        result = run_event_extraction(session)

    assert result["skipped_reason"] == "no_api_key"
    assert result["classified"] == 0

    config.get_settings.cache_clear()


def test_run_event_extraction_with_mocked_client(monkeypatch):
    engine = _make_engine()
    from app import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake-for-test")
    config.get_settings.cache_clear()

    fake_classification = NewsClassification(
        asset_classes=["bist"], event_type="sirket", importance=2, direction="pozitif"
    )
    fake_text_block = MagicMock()
    fake_text_block.type = "text"
    fake_text_block.text = fake_classification.model_dump_json()
    fake_response = MagicMock()
    fake_response.content = [fake_text_block]
    fake_response.usage = MagicMock(input_tokens=100, output_tokens=50)

    fake_client = MagicMock()
    fake_client.messages.create.return_value = fake_response

    with patch("app.analysis.event_extraction.get_client", return_value=fake_client):
        with Session(engine) as session:
            session.add(NewsItem(source="Test", title="Test Başlık", url="http://x.invalid/2", raw_hash="h2"))
            session.commit()
            result = run_event_extraction(session)

    assert result["classified"] == 1
    assert result["skipped_reason"] == ""

    config.get_settings.cache_clear()
