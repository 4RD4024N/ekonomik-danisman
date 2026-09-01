"""Uyarılar API — kural motorunun ürettiği uyarıları listeleme/okundu işaretleme.

⚠️ Uyarılar bir yatırım tavsiyesi değildir; yalnızca eşik tabanlı, kural tabanlı
bilgilendirme bildirimleridir (DISCLAIMER.md).
"""

from __future__ import annotations

from datetime import datetime

import structlog
from fastapi import APIRouter, HTTPException
from sqlmodel import Session, func, select

from app.analysis.alert_rules import run_alert_checks
from app.analysis.ingest_log import last_ingest, record_ingest
from app.db import engine
from app.models import Alert

log = structlog.get_logger()
router = APIRouter(prefix="/api/alerts")


def _serialize(a: Alert) -> dict:
    return {
        "id": a.id,
        "type": a.type,
        "title": a.title,
        "detail": a.detail,
        "severity": a.severity,
        "instrument_id": a.instrument_id,
        "related_url": a.related_url,
        "created_at": a.created_at.isoformat(),
        "read": a.read_at is not None,
    }


@router.get("")
def list_alerts(limit: int = 50, unread_only: bool = False):
    with Session(engine) as session:
        query = select(Alert).order_by(Alert.created_at.desc()).limit(min(limit, 200))
        if unread_only:
            query = query.where(Alert.read_at == None)  # noqa: E711
        alerts = session.exec(query).all()
        unread_count = session.exec(
            select(func.count()).select_from(Alert).where(Alert.read_at == None)  # noqa: E711
        ).one()
        return {
            "items": [_serialize(a) for a in alerts],
            "unread_count": unread_count,
            "meta": last_ingest(session, "alerts"),
        }


@router.post("/run")
def run_checks():
    """Manuel tetikleme — mevcut veritabanı durumundan uyarı üretir (yeni veri
    çekmez, /api/ingest/run ile ayrı çağrılmalı)."""
    with Session(engine) as session:
        results = run_alert_checks(session)
        record_ingest(session, "alerts", rows_written=sum(results.values()))
    return {"created": results, "total": sum(results.values())}


@router.post("/{alert_id}/read")
def mark_read(alert_id: int):
    with Session(engine) as session:
        alert = session.get(Alert, alert_id)
        if alert is None:
            raise HTTPException(404, "Uyarı bulunamadı")
        if alert.read_at is None:
            alert.read_at = datetime.utcnow()
            session.add(alert)
            session.commit()
    return {"marked_read": True, "id": alert_id}


@router.post("/read-all")
def mark_all_read():
    with Session(engine) as session:
        unread = session.exec(select(Alert).where(Alert.read_at == None)).all()  # noqa: E711
        for a in unread:
            a.read_at = datetime.utcnow()
            session.add(a)
        session.commit()
    return {"marked_read": len(unread)}
