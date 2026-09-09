"""APScheduler işleri — günlük otomatik veri çekimi + ayarlanabilir sıklık (Faz 1a/1f).

PLAN.md § 5.1: "Scheduler: günde 1 otomatik veri çekme ... + istenilen sıklıkta güncelleme".
Zamanlama ayarları Setting tablosundan okunur (Ayarlar sayfası bunları değiştirebilir);
uygulama başlarken varsayılan değerler settings.daily_briefing_time'dan seed edilir.
"""

from __future__ import annotations

import json

import structlog
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlmodel import Session, select

from app.analysis.alert_rules import run_alert_checks
from app.analysis.event_extraction import run_event_extraction
from app.analysis.ingest_log import record_ingest
from app.analysis.llm_synthesis import run_synthesis
from app.analysis.news_clustering import cluster_recent_news
from app.analysis.report import build_deterministic_report, build_markdown_report
from app.config import get_settings
from app.db import engine
from app.ingestion.news_registry import ingest_all_news
from app.ingestion.registry import ingest_all_macro, ingest_all_prices
from app.models import Analysis, Setting

log = structlog.get_logger()

DAILY_JOB_ID = "daily_ingest"
INTERVAL_JOB_ID = "interval_ingest"

SETTING_DAILY_TIME = "schedule.daily_time"          # HH:MM
SETTING_INTERVAL_MINUTES = "schedule.interval_minutes"  # "" veya sayı (0/boş = kapalı)

_scheduler: BackgroundScheduler | None = None


def _log_category(session: Session, category: str, results) -> None:
    """Bir ingest sonucu sözlüğünden IngestLog satırı yazar — panelin 'veri durumu'
    çubuğu ve /api/data-status bunu okur. Manuel 'Şimdi Veri Çek' zaten yazıyordu;
    zamanlanmış işler yazmıyordu, bu yüzden scheduler çalışsa bile UI 'veri eski'
    gösteriyordu."""
    vals = list(results.values())
    record_ingest(
        session,
        category,
        rows_written=sum(getattr(v, "rows_written", 0) for v in vals),
        sources_ok=sum(1 for v in vals if v.ok),
        sources_total=len(vals),
    )


def _run_ingest(session: Session) -> tuple[int, int, int, int, int, int]:
    """Fiyat, makro ve haber verisini çeker + her kategori için IngestLog satırı yazar.
    Hatalar (kaynak bazlı) zaten registry içinde yutulup loglanıyor. (ok, toplam)
    çiftlerini üç kaynak için döner."""
    price_results = ingest_all_prices(session)
    _log_category(session, "prices", price_results)
    macro_results = ingest_all_macro(session)
    _log_category(session, "macro", macro_results)
    news_results = ingest_all_news(session)
    _log_category(session, "news", news_results)
    price_ok = sum(1 for r in price_results.values() if r.ok)
    macro_ok = sum(1 for r in macro_results.values() if r.ok)
    news_ok = sum(1 for r in news_results.values() if r.ok)
    return price_ok, len(price_results), macro_ok, len(macro_results), news_ok, len(news_results)


def run_ingest_job() -> None:
    """Aralıklı (interval) iş: veri çeker + uyarı kurallarını çalıştırır. Analysis
    kaydı üretmez — sık çalıştırılabildiği için Analysis tablosunu şişirmemek
    amacıyla (uyarılar dedup_key ile zaten tekrar üretilmiyor, sık çalıştırma sorun
    değil)."""
    log.info("scheduler.ingest_start")
    with Session(engine) as session:
        price_ok, price_total, macro_ok, macro_total, news_ok, news_total = _run_ingest(session)
        alert_results = run_alert_checks(session)
        record_ingest(session, "alerts", rows_written=sum(alert_results.values()))
    log.info(
        "scheduler.ingest_done",
        prices_ok=f"{price_ok}/{price_total}",
        macro_ok=f"{macro_ok}/{macro_total}",
        news_ok=f"{news_ok}/{news_total}",
        alerts_created=sum(alert_results.values()),
    )


def run_daily_briefing_job() -> None:
    """Günlük iş: veri çeker, haberleri sınıflandırıp kümeler (Faz 2a — LLM anahtarı
    yoksa/bütçe aşıldıysa sessizce atlanır), deterministik rapor + (varsa) LLM sentezi
    üretip Analysis tablosuna kaydeder (type="daily") — PLAN.md § 5.1."""
    log.info("scheduler.daily_briefing_start")
    with Session(engine) as session:
        price_ok, price_total, macro_ok, macro_total, news_ok, news_total = _run_ingest(session)

        run_event_extraction(session)
        cluster_recent_news(session)
        alert_results = run_alert_checks(session)
        record_ingest(session, "alerts", rows_written=sum(alert_results.values()))

        det = build_deterministic_report(session)
        llm_report, llm_reason = run_synthesis(session, det)
        markdown = build_markdown_report(det, llm=llm_report)

        record = Analysis(
            type="daily",
            trigger="scheduler",
            deterministic_json=json.dumps(det, ensure_ascii=False),
            llm_json=llm_report.model_dump_json() if llm_report else "",
            markdown_report=markdown,
            model_used="claude-sonnet-5" if llm_report else "",
        )
        session.add(record)
        session.commit()

    log.info(
        "scheduler.daily_briefing_done",
        prices_ok=f"{price_ok}/{price_total}",
        macro_ok=f"{macro_ok}/{macro_total}",
        news_ok=f"{news_ok}/{news_total}",
        llm_used=llm_report is not None,
        llm_reason=llm_reason,
        alerts_created=sum(alert_results.values()),
    )


def _get_setting(session: Session, key: str, default: str) -> str:
    row = session.exec(select(Setting).where(Setting.key == key)).first()
    return row.value if row and row.value else default


def _parse_hhmm(value: str) -> tuple[int, int]:
    try:
        hh, mm = value.split(":")
        return int(hh), int(mm)
    except (ValueError, AttributeError):
        return 8, 30


def start_scheduler() -> BackgroundScheduler:
    """Scheduler'ı kurar ve başlatır. app.main lifespan'inden çağrılır."""
    global _scheduler
    settings = get_settings()

    with Session(engine) as session:
        daily_time = _get_setting(session, SETTING_DAILY_TIME, settings.daily_briefing_time)
        interval_minutes_raw = _get_setting(session, SETTING_INTERVAL_MINUTES, "")

    scheduler = BackgroundScheduler(timezone="Europe/Istanbul")

    hh, mm = _parse_hhmm(daily_time)
    scheduler.add_job(
        run_daily_briefing_job,
        trigger=CronTrigger(hour=hh, minute=mm),
        id=DAILY_JOB_ID,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    log.info("scheduler.daily_job_registered", time=f"{hh:02d}:{mm:02d}")

    if interval_minutes_raw.strip().isdigit() and int(interval_minutes_raw) > 0:
        minutes = int(interval_minutes_raw)
        scheduler.add_job(
            run_ingest_job,
            trigger=IntervalTrigger(minutes=minutes),
            id=INTERVAL_JOB_ID,
            replace_existing=True,
        )
        log.info("scheduler.interval_job_registered", minutes=minutes)

    scheduler.start()
    _scheduler = scheduler
    return scheduler


def reconfigure_interval(minutes: int | None) -> None:
    """Ayarlar sayfasından sıklık değiştirildiğinde çağrılır. None/0 -> aralıklı iş kapatılır."""
    if _scheduler is None:
        return
    if _scheduler.get_job(INTERVAL_JOB_ID):
        _scheduler.remove_job(INTERVAL_JOB_ID)
    if minutes and minutes > 0:
        _scheduler.add_job(
            run_ingest_job,
            trigger=IntervalTrigger(minutes=minutes),
            id=INTERVAL_JOB_ID,
            replace_existing=True,
        )
        log.info("scheduler.interval_reconfigured", minutes=minutes)
    else:
        log.info("scheduler.interval_disabled")


def reconfigure_daily_time(hhmm: str) -> None:
    if _scheduler is None:
        return
    hh, mm = _parse_hhmm(hhmm)
    _scheduler.add_job(
        run_daily_briefing_job,
        trigger=CronTrigger(hour=hh, minute=mm),
        id=DAILY_JOB_ID,
        replace_existing=True,
        misfire_grace_time=3600,
    )
    log.info("scheduler.daily_reconfigured", time=f"{hh:02d}:{mm:02d}")


def shutdown_scheduler() -> None:
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        log.info("scheduler.stopped")
