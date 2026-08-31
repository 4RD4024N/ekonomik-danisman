"""Claude API istemcisi + maliyet takibi/bütçe koruması — PLAN.md § 5.2, § 10 Riskler.

Tüm LLM çağrıları bu modül üzerinden geçer: (1) aylık bütçe kontrolü yapılır — aşılmışsa
çağrı yapılmadan reddedilir, sistem deterministik moda düşer; (2) her çağrının token
kullanımı ve tahmini maliyeti ApiUsage tablosuna kaydedilir.

Model fiyatları (USD / 1M token) — 2026-08 itibarıyla (claude-api skill'inden):
  Sonnet 5: $2.00 / $10.00     Haiku 4.5: $1.00 / $5.00
"""

from __future__ import annotations

from datetime import datetime, timedelta

import anthropic
import structlog
from sqlmodel import Session, func, select

from app.analysis.prompts import MODEL_CLASSIFY, MODEL_SYNTHESIZE
from app.config import get_settings
from app.models import ApiUsage

log = structlog.get_logger()

# USD / 1M token — (input, output)
PRICING = {
    MODEL_SYNTHESIZE: (2.00, 10.00),
    MODEL_CLASSIFY: (1.00, 5.00),
}


class BudgetExceeded(Exception):
    """Aylık LLM bütçesi aşıldığında fırlatılır — çağıran taraf deterministik moda düşmeli."""


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    in_price, out_price = PRICING.get(model, (0.0, 0.0))
    return round(input_tokens / 1_000_000 * in_price + output_tokens / 1_000_000 * out_price, 6)


def current_month_spend(session: Session) -> float:
    start_of_month = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = session.exec(
        select(func.coalesce(func.sum(ApiUsage.cost), 0.0)).where(
            ApiUsage.provider == "anthropic", ApiUsage.ts >= start_of_month
        )
    ).one()
    return float(total)


def check_budget(session: Session) -> None:
    """Bütçe aşılmışsa BudgetExceeded fırlatır. Çağırmadan önce her LLM isteğinde kullanılır."""
    settings = get_settings()
    spend = current_month_spend(session)
    if spend >= settings.llm_monthly_budget_usd:
        raise BudgetExceeded(
            f"Aylık LLM bütçesi aşıldı: ${spend:.2f} / ${settings.llm_monthly_budget_usd:.2f}"
        )


def record_usage(session: Session, model: str, endpoint: str, input_tokens: int, output_tokens: int, status: str = "ok") -> float:
    cost = estimate_cost(model, input_tokens, output_tokens)
    session.add(
        ApiUsage(
            provider="anthropic",
            endpoint=endpoint,
            tokens=input_tokens + output_tokens,
            cost=cost,
            status=status,
        )
    )
    session.commit()
    return cost


def get_client() -> anthropic.Anthropic | None:
    """API anahtarı yoksa None döner — çağıran taraf LLM'siz (deterministik) devam eder."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        return None
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def monthly_usage_summary(session: Session) -> dict:
    settings = get_settings()
    spend = current_month_spend(session)
    return {
        "month_spend_usd": round(spend, 4),
        "budget_usd": settings.llm_monthly_budget_usd,
        "remaining_usd": round(max(settings.llm_monthly_budget_usd - spend, 0.0), 4),
        "budget_exceeded": spend >= settings.llm_monthly_budget_usd,
    }
