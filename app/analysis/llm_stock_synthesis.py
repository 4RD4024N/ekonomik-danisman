"""LLM ile hisseye özel derinleştirme — kullanıcının stock_stance.py'nin (deterministik,
anlık) üzerine isteğe bağlı olarak talep ettiği niteliksel sentez.

/stocks/{symbol} sayfasındaki "İncele (AI)" butonuyla tetiklenir — otomatik çalışmaz,
her tıklama küçük bir API maliyeti oluşturur (Haiku sınıflamadan farklı olarak burada
Sonnet kullanılır çünkü tek bir isteğe bağlı çağrı, PLAN.md § 5.2 bütçe ilkesiyle uyumlu).

API anahtarı yoksa veya bütçe aşılmışsa None döner — çağıran taraf (routes_stocks.py)
"AI sentezi kullanılamıyor" mesajı gösterir, stock_stance.py'nin deterministik görünümü
her durumda çalışmaya devam eder.
"""

from __future__ import annotations

import json

import structlog
from sqlmodel import Session

from app.analysis.llm_client import BudgetExceeded, check_budget, get_client, record_usage
from app.analysis.macro_regime import compute_macro_regime
from app.analysis.prompts import MODEL_SYNTHESIZE, STOCK_SYNTHESIS_SYSTEM_PROMPT, StockSynthesis
from app.analysis.stock_stance import StockStance
from app.analysis.structured_output import parse_structured_response, strict_json_schema
from app.models import AssetClass

log = structlog.get_logger()


def _regime_summary_for_prompt(session: Session, asset_class: str) -> dict:
    regime = compute_macro_regime(session)
    summary: dict = {"risk_sentiment": regime.risk_sentiment, "volatility_regime": regime.volatility_regime}
    if asset_class == AssetClass.BIST and regime.tcmb_policy:
        summary["tcmb_policy_rate"] = regime.tcmb_policy.last_value
        summary["tcmb_direction"] = regime.tcmb_policy.direction
    if regime.fed_funds:
        summary["fed_funds_rate"] = regime.fed_funds.last_value
        summary["fed_direction"] = regime.fed_funds.direction
    if regime.vix:
        summary["vix"] = regime.vix.last_value
    return summary


def _build_user_prompt(symbol: str, company_name: str, technical: dict, macro: dict, news: list[dict], kap_news: list[dict]) -> str:
    payload = {
        "symbol": symbol,
        "company_name": company_name,
        "technical_signals": technical,
        "macro_context": macro,
        "related_general_news": news,
        "kap_disclosures": kap_news,
    }
    return (
        f"{company_name} ({symbol}) hissesi için aşağıdaki teknik veriler, makro bağlam ve "
        "ilgili haberler/KAP bildirimlerinden bir görünüm sentezi üret:\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def run_stock_synthesis(
    session: Session,
    symbol: str,
    company_name: str,
    asset_class: str,
    technical: dict,
    stance: StockStance,
    kap_news: list[dict],
) -> tuple[StockSynthesis | None, str]:
    """Tek bir hisse için LLM sentezi üretir. Başarısızsa (None, sebep) döner."""
    client = get_client()
    if client is None:
        log.info("llm_stock_synthesis.skipped_no_key", symbol=symbol)
        return None, "no_api_key"

    try:
        check_budget(session)
    except BudgetExceeded as exc:
        log.warning("llm_stock_synthesis.budget_exceeded", symbol=symbol, error=str(exc))
        return None, "budget_exceeded"

    macro = _regime_summary_for_prompt(session, asset_class)
    related_news = [{"title": n.title, "source": n.source} for n in stance.related_news]
    user_prompt = _build_user_prompt(symbol, company_name, technical, macro, related_news, kap_news[:10])
    schema = strict_json_schema(StockSynthesis)

    try:
        response = client.messages.create(
            model=MODEL_SYNTHESIZE,
            max_tokens=4096,
            system=STOCK_SYNTHESIS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
    except Exception as exc:  # noqa: BLE001 — LLM hatası sistemi çökertmemeli
        log.warning("llm_stock_synthesis.request_failed", symbol=symbol, error=str(exc)[:500])
        return None, "request_failed"

    usage = response.usage
    record_usage(
        session,
        model=MODEL_SYNTHESIZE,
        endpoint="stock_synthesis",
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )

    try:
        parsed = parse_structured_response(response, StockSynthesis)
    except ValueError as exc:
        log.warning("llm_stock_synthesis.parse_failed", symbol=symbol, error=str(exc)[:500])
        return None, "parse_failed"

    log.info("llm_stock_synthesis.done", symbol=symbol, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
    return parsed, "ok"
