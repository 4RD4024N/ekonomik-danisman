"""Analiz raporu üretimi ve geçmişi — Faz 1c (deterministik) + Faz 2 (LLM sentezi).

/run: event_extraction (haber sınıflama) + news_clustering + deterministik rapor +
(varsa) LLM sentezi hepsini bir arada çalıştırıp Analysis tablosuna kaydeder.
LLM adımı API anahtarı yoksa/bütçe aşıldıysa/hata verirse sessizce atlanır — rapor
her durumda deterministik kısmıyla üretilir (PLAN.md § 10 Riskler).
"""

from __future__ import annotations

import json

import structlog
from fastapi import APIRouter
from sqlmodel import Session, select

from app.analysis.event_extraction import run_event_extraction
from app.analysis.llm_client import monthly_usage_summary
from app.analysis.llm_synthesis import run_synthesis
from app.analysis.news_clustering import cluster_recent_news
from app.analysis.report import build_deterministic_report, build_markdown_report
from app.db import engine
from app.models import Analysis

log = structlog.get_logger()
router = APIRouter(prefix="/api/analysis")


@router.post("/run")
def run_analysis(use_llm: bool = True, type: str = "manual"):
    """Mevcut veritabanı durumundan bir rapor üretir ve kaydeder.
    Not: piyasa/makro/haber verisi güncel değilse önce /api/ingest/run çağrılmalı —
    bu endpoint yeni veri çekmez, yalnızca zaten çekilmiş veriyi analiz eder.

    use_llm=True (varsayılan) ise: önce yeni haberleri sınıflandırır (Haiku),
    kümeler, sonra deterministik rapor + LLM sentezi (Sonnet) üretir.
    use_llm=False ise: yalnızca deterministik rapor üretir (hızlı, ücretsiz)."""
    with Session(engine) as session:
        llm_meta = {"used": False, "reason": ""}

        if use_llm:
            extraction_result = run_event_extraction(session)
            cluster_recent_news(session)
            if extraction_result["skipped_reason"]:
                llm_meta["reason"] = extraction_result["skipped_reason"]

        det = build_deterministic_report(session)

        llm_report = None
        if use_llm and not llm_meta["reason"]:
            llm_report, reason = run_synthesis(session, det)
            llm_meta["used"] = llm_report is not None
            llm_meta["reason"] = reason

        markdown = build_markdown_report(det, llm=llm_report)

        record = Analysis(
            type=type,
            trigger="user_request",
            deterministic_json=json.dumps(det, ensure_ascii=False),
            llm_json=llm_report.model_dump_json() if llm_report else "",
            markdown_report=markdown,
            model_used="claude-sonnet-5" if llm_report else "",
        )
        session.add(record)
        session.commit()
        session.refresh(record)

        return {
            "id": record.id,
            "created_at": record.created_at.isoformat(),
            "markdown_report": markdown,
            "deterministic": det,
            "llm": llm_report.model_dump() if llm_report else None,
            "llm_meta": llm_meta,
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
            "llm": json.loads(record.llm_json) if record.llm_json else None,
        }


@router.get("/history")
def analysis_history(limit: int = 20):
    with Session(engine) as session:
        records = session.exec(
            select(Analysis).order_by(Analysis.created_at.desc()).limit(min(limit, 100))
        ).all()
        return {
            "items": [
                {"id": r.id, "created_at": r.created_at.isoformat(), "type": r.type, "has_llm": bool(r.llm_json)}
                for r in records
            ]
        }


@router.get("/usage/summary")
def usage_summary():
    """Faz 2 § 5.2: API kullanım/maliyet takibi (token sayacı, aylık tahmini maliyet)."""
    with Session(engine) as session:
        return monthly_usage_summary(session)


@router.get("/{analysis_id}")
def get_analysis(analysis_id: int):
    with Session(engine) as session:
        record = session.get(Analysis, analysis_id)
        if record is None:
            return {"exists": False}
        return {
            "exists": True,
            "id": record.id,
            "created_at": record.created_at.isoformat(),
            "type": record.type,
            "markdown_report": record.markdown_report,
            "deterministic": json.loads(record.deterministic_json) if record.deterministic_json else None,
            "llm": json.loads(record.llm_json) if record.llm_json else None,
        }
