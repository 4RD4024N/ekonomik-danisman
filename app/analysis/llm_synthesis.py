"""LLM sentez katmanı — PLAN.md § 4.3 Katman 3 (Sonnet).

Girdi: deterministik rapor (indicators + macro_regime + correlations) + önem
sırasına dizilmiş EventCluster listesi + kullanıcının portföy pozisyonları.
Çıktı: SynthesisReport (yapılandırılmış JSON) — asset class görünümleri, portföy
gözlemleri, izlenecek olaylar takvimi, belirsizlik notu.

API anahtarı yoksa veya bütçe aşılmışsa None döner — çağıran taraf (report.py)
LLM'siz deterministik raporla devam eder; sistem hiçbir zaman LLM'e bağımlı hale
gelmez (PLAN.md § 10 Riskler, "LLM bozulsa/kapalıysa sistem deterministik raporla
çalışmaya devam eder").
"""

from __future__ import annotations

import json

import structlog
from sqlmodel import Session, select

from app.analysis.llm_client import BudgetExceeded, check_budget, get_client, record_usage
from app.analysis.prompts import MODEL_SYNTHESIZE, SYNTHESIS_SYSTEM_PROMPT, SynthesisReport
from app.analysis.structured_output import parse_structured_response, strict_json_schema
from app.config import get_settings
from app.models import EventCluster, PortfolioPosition

log = structlog.get_logger()

MAX_EVENTS_IN_PROMPT = 12  # önem sırasına göre en üstteki N olay — kısa/odaklı prompt tutar


def _top_events(session: Session, limit: int = MAX_EVENTS_IN_PROMPT) -> list[EventCluster]:
    return session.exec(
        select(EventCluster)
        .order_by(EventCluster.importance.desc(), EventCluster.source_count.desc())
        .limit(limit)
    ).all()


def _portfolio_summary(session: Session) -> list[dict]:
    """PLAN.md § 5.4 Gizlilik: send_portfolio_to_llm=false ise yalnızca anonim
    varlık-sınıfı dağılımı gönderilir, pozisyon etiketleri/miktarları gönderilmez."""
    settings = get_settings()
    positions = session.exec(select(PortfolioPosition)).all()
    if not positions:
        return []

    if not settings.send_portfolio_to_llm:
        by_class: dict[str, int] = {}
        for p in positions:
            by_class[p.asset_class] = by_class.get(p.asset_class, 0) + 1
        return [{"asset_class": k, "position_count": v} for k, v in by_class.items()]

    return [
        {
            "label": p.manual_label or f"instrument #{p.instrument_id}",
            "asset_class": p.asset_class,
            "quantity": p.quantity,
        }
        for p in positions
    ]


def _build_user_prompt(deterministic: dict, events: list[EventCluster], portfolio: list[dict]) -> str:
    events_summary = [
        {
            "title": e.canonical_title,
            "event_type": e.event_type,
            "importance": e.importance,
            "source_count": e.source_count,
        }
        for e in events
    ]
    payload = {
        "deterministic_market_data": deterministic,
        "top_events": events_summary,
        "portfolio": portfolio,
    }
    return (
        "Aşağıdaki deterministik piyasa verisi, önem sırasına dizilmiş güncel olaylar ve "
        "kullanıcının portföyünden bir sentez raporu üret:\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def run_synthesis(session: Session, deterministic: dict) -> tuple[SynthesisReport | None, str]:
    """Sentez raporu üretir. Başarısızsa (None, sebep) döner.

    Not: client.messages.parse() yerine doğrudan messages.create() + output_config
    kullanılıyor — bkz. app/analysis/structured_output.py docstring'i (parse()'ın
    nested şemalarda additionalProperties: false eklememesi kesik JSON'a yol açmıştı,
    canlı testte doğrulandı)."""
    client = get_client()
    if client is None:
        log.info("llm_synthesis.skipped_no_key")
        return None, "no_api_key"

    try:
        check_budget(session)
    except BudgetExceeded as exc:
        log.warning("llm_synthesis.budget_exceeded", error=str(exc))
        return None, "budget_exceeded"

    events = _top_events(session)
    portfolio = _portfolio_summary(session)
    user_prompt = _build_user_prompt(deterministic, events, portfolio)
    schema = strict_json_schema(SynthesisReport)

    try:
        response = client.messages.create(
            model=MODEL_SYNTHESIZE,
            max_tokens=16000,
            system=SYNTHESIS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
    except Exception as exc:  # noqa: BLE001 — LLM hatası sistemi çökertmemeli
        log.warning("llm_synthesis.request_failed", error=str(exc)[:500])
        return None, "request_failed"

    usage = response.usage
    record_usage(
        session,
        model=MODEL_SYNTHESIZE,
        endpoint="synthesis",
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )

    try:
        parsed = parse_structured_response(response, SynthesisReport)
    except ValueError as exc:
        log.warning("llm_synthesis.parse_failed", error=str(exc)[:500])
        return None, "parse_failed"

    log.info("llm_synthesis.done", input_tokens=usage.input_tokens, output_tokens=usage.output_tokens)
    return parsed, "ok"
