"""Olay çıkarma katmanı — PLAN.md § 4.3 Katman 2 (Haiku ile haber sınıflama).

Henüz sınıflandırılmamış (asset_classes="" ve event_type="") NewsItem kayıtlarını
Haiku'ya gönderip yapılandırılmış bir sınıflama alır: varlık sınıfı, olay tipi,
önem (0-3), ilk yön tahmini. Sonuç NewsItem tablosuna yazılır.

API anahtarı yoksa veya bütçe aşılmışsa bu katman sessizce atlanır — sistem
LLM'siz (Faz 1 deterministik) modda çalışmaya devam eder (PLAN.md § 10 Riskler).
"""

from __future__ import annotations

import structlog
from sqlmodel import Session, select

from app.analysis.llm_client import BudgetExceeded, check_budget, get_client, record_usage
from app.analysis.prompts import CLASSIFY_SYSTEM_PROMPT, MODEL_CLASSIFY, NewsClassification
from app.analysis.structured_output import parse_structured_response, strict_json_schema
from app.models import NewsItem

log = structlog.get_logger()

# Bir çalıştırmada en fazla bu kadar habere bakılır — maliyet/süre kontrolü için.
MAX_ITEMS_PER_RUN = 60

_CLASSIFICATION_SCHEMA = strict_json_schema(NewsClassification)


def _unclassified_news(session: Session, limit: int) -> list[NewsItem]:
    return session.exec(
        select(NewsItem)
        .where(NewsItem.event_type == "")
        .order_by(NewsItem.fetched_at.desc())
        .limit(limit)
    ).all()


def classify_one(client, item: NewsItem, session: Session) -> NewsClassification | None:
    """Tek bir haberi sınıflandırır. Hata durumunda None döner (o haber sınıflanmadan kalır,
    bir sonraki çalıştırmada tekrar denenir)."""
    try:
        response = client.messages.create(
            model=MODEL_CLASSIFY,
            max_tokens=512,
            system=CLASSIFY_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"Başlık: {item.title}\n\nÖzet: {item.summary[:500]}",
                }
            ],
            output_config={"format": {"type": "json_schema", "schema": _CLASSIFICATION_SCHEMA}},
        )
    except Exception as exc:  # noqa: BLE001 — bir haberin sınıflaması başarısız olsa bile devam edilmeli
        log.warning("event_extraction.classify_failed", news_id=item.id, error=str(exc)[:500])
        return None

    usage = response.usage
    record_usage(
        session,
        model=MODEL_CLASSIFY,
        endpoint="news_classification",
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )

    try:
        return parse_structured_response(response, NewsClassification)
    except ValueError as exc:
        log.warning("event_extraction.parse_failed", news_id=item.id, error=str(exc)[:500])
        return None


def run_event_extraction(session: Session, limit: int = MAX_ITEMS_PER_RUN) -> dict:
    """Sınıflandırılmamış haberleri işler. Dönen dict: {processed, classified, skipped_reason}."""
    client = get_client()
    if client is None:
        log.info("event_extraction.skipped_no_key")
        return {"processed": 0, "classified": 0, "skipped_reason": "no_api_key"}

    try:
        check_budget(session)
    except BudgetExceeded as exc:
        log.warning("event_extraction.budget_exceeded", error=str(exc))
        return {"processed": 0, "classified": 0, "skipped_reason": "budget_exceeded"}

    items = _unclassified_news(session, limit)
    if not items:
        return {"processed": 0, "classified": 0, "skipped_reason": ""}

    classified_count = 0
    for item in items:
        result = classify_one(client, item, session)
        if result is None:
            continue
        item.asset_classes = ",".join(result.asset_classes)
        item.event_type = result.event_type or "diger"
        item.importance = max(0, min(3, result.importance))
        item.direction = result.direction or "notr"
        session.add(item)
        classified_count += 1

    session.commit()
    log.info("event_extraction.done", processed=len(items), classified=classified_count)
    return {"processed": len(items), "classified": classified_count, "skipped_reason": ""}
