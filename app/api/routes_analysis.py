"""Deterministik analiz raporu üretimi ve geçmişi (Faz 1c).

Faz 2'de bu endpoint'ler LLM sentezi ile zenginleştirilecek (Analysis.llm_json).
Şimdilik tamamen deterministik: teknik göstergeler + makro rejim + korelasyon uyarıları.
"""

from __future__ import annotations

import json

import structlog
from fastapi import APIRouter
from sqlmodel import Session, select

from app.analysis.report import build_deterministic_report, build_markdown_report
from app.db import engine
from app.models import Analysis

log = structlog.get_logger()
router = APIRouter(prefix="/api/analysis")


@router.post("/run")
def run_analysis():
    """Mevcut veritabanı durumundan deterministik bir rapor üretir ve kaydeder.
    Not: veri güncel değilse önce /api/ingest/run çağrılmalı — bu endpoint yeni veri
    çekmez, yalnızca zaten çekilmiş veriyi analiz eder (hızlı, tekrarlanabilir)."""
    with Session(engine) as session:
        det = build_deterministic_report(session)
        markdown = build_markdown_report(det)

        record = Analysis(
            type="manual",
            trigger="user_request",
            deterministic_json=json.dumps(det, ensure_ascii=False),
            markdown_report=markdown,
        )
        session.add(record)
        session.commit()
        session.refresh(record)

        return {
            "id": record.id,
            "created_at": record.created_at.isoformat(),
            "markdown_report": markdown,
            "deterministic": det,
        }


@router.get("/latest")
def latest_analysis():
    with Session(engine) as session:
        record = session.exec(select(Analysis).order_by(Analysis.created_at.desc()).limit(1)).first()
        if record is None:
            return {"exists": False}
        return {
            "exists": True,
            "id": record.id,
            "created_at": record.created_at.isoformat(),
            "type": record.type,
            "markdown_report": record.markdown_report,
            "deterministic": json.loads(record.deterministic_json) if record.deterministic_json else None,
        }


@router.get("/history")
def analysis_history(limit: int = 20):
    with Session(engine) as session:
        records = session.exec(
            select(Analysis).order_by(Analysis.created_at.desc()).limit(min(limit, 100))
        ).all()
        return {
            "items": [
                {"id": r.id, "created_at": r.created_at.isoformat(), "type": r.type}
                for r in records
            ]
        }
