"""Fiyat serisi yükleme — TEK kanonik yol.

Price tablosu tarihsel olarak aynı (instrument_id, gün) için birden çok satır
biriktirmiş olabilir (ör. dedup mantığı eklenmeden önceki çekimler, ya da
gün-içi zaman damgalı kayıtlar). Bu, MA/RSI/MACD pencerelerini gerçek takvim
gününe göre kısaltıp tüm göstergeleri ve backtest'i bozuyordu.

Bu modül fiyatları **güne göre daraltarak** (aynı gün için en son yazılan satır
kazanır — `Price.id` en büyük olan) yükler. indicators.py, backtest.py,
stock_stance.py, evaluation.py ve routes_* buradan geçmeli; doğrudan
`select(Price)` ile ham yükleme yapılmamalı.

Ayrıca hafif bir sağlamlık katmanı uygular:
  - close <= 0 veya NaN satırları atılır
  - bir günden ötekine |%değişim| > SANITY_MAX_JUMP_PCT olan noktalar "şüpheli"
    işaretlenir (split/veri hatası olasılığı) — istatistik hesaplarında
    winsorize edilebilir; ham seri yine döner, karar çağırana bırakılır.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlmodel import Session, select

from app.models import Price

# Bir işlem gününden diğerine bundan büyük mutlak % değişim, tekil hisse için
# olağandışıdır (kripto hariç). Split/temettü/veri hatası işareti olabilir.
SANITY_MAX_JUMP_PCT = 35.0
SANITY_MAX_JUMP_PCT_CRYPTO = 60.0


@dataclass(slots=True)
class SeriesQuality:
    rows_raw: int
    rows_collapsed: int
    duplicate_days_removed: int
    suspect_jumps: int
    first_day: str | None
    last_day: str | None


def load_daily_prices(
    session: Session,
    instrument_id: int,
    *,
    limit_days: int | None = None,
    with_quality: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, SeriesQuality]:
    """Bir enstrümanın günlük fiyat serisini döner (bir satır / takvim günü).

    Sütunlar: date (datetime, gün başı), open, high, low, close, volume.
    Sırlama: eskiden yeniye. `limit_days` verilirse SON N gün döner.
    """
    rows = session.exec(
        select(Price).where(Price.instrument_id == instrument_id).order_by(Price.date.asc(), Price.id.asc())
    ).all()
    if not rows:
        empty = pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
        return (empty, SeriesQuality(0, 0, 0, 0, None, None)) if with_quality else empty

    raw = pd.DataFrame(
        {
            "day": [r.date.replace(hour=0, minute=0, second=0, microsecond=0) for r in rows],
            "open": [r.open for r in rows],
            "high": [r.high for r in rows],
            "low": [r.low for r in rows],
            "close": [r.close for r in rows],
            "volume": [r.volume for r in rows],
            "_id": [r.id for r in rows],
        }
    )
    rows_raw = len(raw)

    # close geçersiz olan satırları at
    raw = raw[raw["close"].notna() & (raw["close"] > 0)]

    # Gün başına en yüksek _id (en son yazılan) kazanır
    raw = raw.sort_values(["day", "_id"])
    collapsed = raw.groupby("day", as_index=False).last()
    collapsed = collapsed.drop(columns=["_id"]).rename(columns={"day": "date"})
    collapsed = collapsed.sort_values("date").reset_index(drop=True)

    dup_removed = rows_raw - len(collapsed)

    # Şüpheli sıçrama tespiti (bilgi amaçlı; seriyi değiştirmez)
    suspect = 0
    if len(collapsed) >= 2:
        pct = collapsed["close"].pct_change().abs() * 100
        suspect = int((pct > SANITY_MAX_JUMP_PCT).sum())

    if limit_days is not None and len(collapsed) > limit_days:
        collapsed = collapsed.iloc[-limit_days:].reset_index(drop=True)

    if not with_quality:
        return collapsed

    q = SeriesQuality(
        rows_raw=rows_raw,
        rows_collapsed=len(collapsed),
        duplicate_days_removed=dup_removed,
        suspect_jumps=suspect,
        first_day=collapsed["date"].iloc[0].date().isoformat() if len(collapsed) else None,
        last_day=collapsed["date"].iloc[-1].date().isoformat() if len(collapsed) else None,
    )
    return collapsed, q


def winsorize_returns(returns: pd.Series, lower_q: float = 0.02, upper_q: float = 0.98) -> pd.Series:
    """Uç getiri değerlerini çeyrekliklere sıkıştırır — ortalama/Sharpe'ı tek bir
    veri hatasının ya da split'in domine etmesini engeller."""
    if returns.empty:
        return returns
    lo, hi = returns.quantile(lower_q), returns.quantile(upper_q)
    return returns.clip(lower=lo, upper=hi)
