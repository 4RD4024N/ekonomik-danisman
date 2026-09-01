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

from app.analysis.alert_rules import run_alert_checks
from app.analysis.event_extraction import run_event_extraction
from app.analysis.ingest_log import last_ingest, record_ingest
from app.analysis.llm_client import monthly_usage_summary
from app.analysis.llm_synthesis import run_synthesis
from app.analysis.news_clustering import cluster_recent_news
from app.analysis.report import build_deterministic_report, build_markdown_report
from app.db import engine
from app.ingestion.news_registry import ingest_all_news
from app.ingestion.registry import ingest_all_macro, ingest_all_prices
from app.models import Analysis

log = structlog.get_logger()
router = APIRouter(prefix="/api/analysis")


@router.post("/run")
def run_analysis(use_llm: bool = True, type: str = "manual", ingest_first: bool = True):
    """Bir rapor üretir ve kaydeder.

    ingest_first=True (varsayılan): önce tüm aktif enstrümanların fiyatlarını, çekirdek
    makro serileri ve haberleri günceller — "Veri Çek" butonuna basmayı unutup eski
    veriyle analiz üretme sorununu ortadan kaldırır. Bir kaynak başarısız olsa bile
    analiz mevcut veriyle devam eder (dayanıklılık). ingest_first=False ise yalnızca
    zaten çekilmiş veriyi analiz eder (hızlı).

    use_llm=True (varsayılan): yeni haberleri sınıflandırır (Haiku), kümeler, sonra
    deterministik rapor + LLM sentezi (Sonnet). use_llm=False: yalnızca deterministik."""
    with Session(engine) as session:
        llm_meta = {"used": False, "reason": ""}
        ingest_meta: dict | None = None

        if ingest_first:
            price_results = ingest_all_prices(session)
            macro_results = ingest_all_macro(session)
            news_results = ingest_all_news(session)
            run_alert_checks(session)
            ingest_meta = {
                "prices_ok": sum(1 for r in price_results.values() if r.ok),
                "prices_total": len(price_results),
                "price_rows_written": sum(r.rows_written for r in price_results.values()),
                "macro_ok": sum(1 for r in macro_results.values() if r.ok),
                "macro_rows_written": sum(r.rows_written for r in macro_results.values()),
                "news_ok": sum(1 for r in news_results.values() if r.ok),
            }
            log.info("analysis.ingest_before_run", **ingest_meta)
            record_ingest(
                session,
                "prices",
                rows_written=ingest_meta["price_rows_written"],
                sources_ok=ingest_meta["prices_ok"],
                sources_total=ingest_meta["prices_total"],
            )
            record_ingest(session, "macro", rows_written=ingest_meta["macro_rows_written"])
            record_ingest(session, "news", sources_ok=ingest_meta["news_ok"])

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
        record_ingest(
            session, "analysis", rows_written=1, detail=("AI" if llm_report else "deterministik")
        )

        return {
            "id": record.id,
            "created_at": record.created_at.isoformat(),
            "markdown_report": markdown,
            "deterministic": det,
            "llm": llm_report.model_dump() if llm_report else None,
            "llm_meta": llm_meta,
            "ingest_meta": ingest_meta,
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
            "meta": last_ingest(session, "analysis"),
        }


@router.get("/history")
def analysis_history(limit: int = 50):
    """Üretilmiş tüm analizler, tarihe göre yeniden eskiye. Her kayıt için kısa bir
    önizleme (markdown'daki ilk başlık/paragraf) döner."""
    with Session(engine) as session:
        records = session.exec(
            select(Analysis).order_by(Analysis.created_at.desc()).limit(min(limit, 200))
        ).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "created_at": r.created_at.isoformat(),
                    "type": r.type,
                    "has_llm": bool(r.llm_json),
                    "model_used": r.model_used,
                    "preview": _preview(r.markdown_report),
                }
                for r in records
            ],
            "meta": last_ingest(session, "analysis"),
        }


def _preview(markdown: str, max_len: int = 160) -> str:
    """Markdown raporundan kısa bir önizleme — başlık, tablo, disclaimer ve madde
    işaretlerini atlayıp ilk düz metin paragrafını alır. Yoksa ilk madde metnine düşer."""
    fallback = ""
    for line in markdown.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "|", "---", "⚠️")):
            continue
        # Tamamen italik/vurgu içindeki satırlar (ör. "_not_") atlanır ama
        # "_Vurgu._ ardından düz metin" gibi satırlarda vurgu temizlenip devam edilir.
        if s.startswith("_") and s.endswith("_") and s.count("_") == 2:
            continue
        s = s.replace("**", "").replace("_", "")
        if s.startswith(("- ", "* ", "✅", "⚠", "•")):
            if not fallback:
                fallback = s.lstrip("-*•✅⚠️ ").strip()
            continue
        return s[:max_len] + ("…" if len(s) > max_len else "")
    return fallback[:max_len] + ("…" if len(fallback) > max_len else "")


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
