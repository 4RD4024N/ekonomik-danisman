"""Zamanlama ayarları (Faz 1a/1f): günlük brifing saati + opsiyonel aralıklı güncelleme."""

from __future__ import annotations

import structlog
from fastapi import APIRouter
from pydantic import BaseModel
from sqlmodel import Session, select

from app.db import engine
from app.models import Setting
from app.scheduler import (
    SETTING_DAILY_TIME,
    SETTING_INTERVAL_MINUTES,
    reconfigure_daily_time,
    reconfigure_interval,
)

log = structlog.get_logger()
router = APIRouter(prefix="/api/settings")


class ScheduleUpdate(BaseModel):
    daily_time: str | None = None  # "HH:MM"
    interval_minutes: int | None = None  # None/0 = kapalı


def _upsert(session: Session, key: str, value: str) -> None:
    row = session.exec(select(Setting).where(Setting.key == key)).first()
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value
        session.add(row)
    session.commit()


@router.get("/schedule")
def get_schedule():
    with Session(engine) as session:
        daily = session.exec(select(Setting).where(Setting.key == SETTING_DAILY_TIME)).first()
        interval = session.exec(select(Setting).where(Setting.key == SETTING_INTERVAL_MINUTES)).first()
    return {
        "daily_time": daily.value if daily else "08:30",
        "interval_minutes": int(interval.value) if interval and interval.value.isdigit() else 0,
    }


@router.post("/schedule")
def update_schedule(payload: ScheduleUpdate):
    with Session(engine) as session:
        if payload.daily_time:
            _upsert(session, SETTING_DAILY_TIME, payload.daily_time)
            reconfigure_daily_time(payload.daily_time)
        if payload.interval_minutes is not None:
            _upsert(session, SETTING_INTERVAL_MINUTES, str(payload.interval_minutes))
            reconfigure_interval(payload.interval_minutes)
    log.info("settings.schedule_updated", daily_time=payload.daily_time, interval_minutes=payload.interval_minutes)
    return get_schedule()
