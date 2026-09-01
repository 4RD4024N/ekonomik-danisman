"""IngestLog yardımcıları — her veri kategorisinin "en son ne zaman güncellendiği".

record_ingest(...) : bir ingest çalışması sonunda çağrılır, yeni bir log satırı yazar.
last_ingest(...)   : bir kategorinin en son log kaydını döner (UI için).
all_last_ingests() : tüm kategorilerin son kayıtlarını tek sözlükte döner.
"""

from __future__ import annotations

from sqlmodel import Session, select

from app.models import IngestLog

CATEGORIES = ("prices", "macro", "news", "alerts", "analysis")


def record_ingest(
    session: Session,
    category: str,
    *,
    rows_written: int = 0,
    sources_ok: int = 0,
    sources_total: int = 0,
    detail: str = "",
) -> IngestLog:
    row = IngestLog(
        category=category,
        rows_written=rows_written,
        sources_ok=sources_ok,
        sources_total=sources_total,
        detail=detail,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _serialize(row: IngestLog | None) -> dict | None:
    if row is None:
        return None
    return {
        "ran_at": row.ran_at.isoformat(),
        "rows_written": row.rows_written,
        "sources_ok": row.sources_ok,
        "sources_total": row.sources_total,
        "detail": row.detail,
    }


def last_ingest(session: Session, category: str) -> dict | None:
    row = session.exec(
        select(IngestLog).where(IngestLog.category == category).order_by(IngestLog.ran_at.desc()).limit(1)
    ).first()
    return _serialize(row)


def all_last_ingests(session: Session) -> dict[str, dict | None]:
    out: dict[str, dict | None] = {}
    for cat in CATEGORIES:
        out[cat] = last_ingest(session, cat)
    return out
