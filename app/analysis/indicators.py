"""Teknik göstergeler — PLAN.md § 4.1 Yaklaşım A.

Bir enstrümanın fiyat geçmişinden (Price tablosu) deterministik, sayısal sinyaller
üretir: trend (MA50/MA200), momentum (RSI, MACD), volatilite (ATR). Tamamen kural
tabanlı — LLM yok, tekrarlanabilir, backtest edilebilir (PLAN.md § 4.1 artıları).

Bir enstrüman için yetersiz veri (ör. yeni eklenmiş, henüz az gün çekilmiş) varsa
ilgili gösterge sessizce None döner — çağıran taraf bunu "yetersiz veri" olarak
gösterir, hata fırlatılmaz (PLAN.md § 5.4 Dayanıklılık).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sqlmodel import Session, select
from ta.momentum import RSIIndicator
from ta.trend import MACD, SMAIndicator
from ta.volatility import AverageTrueRange

from app.models import Instrument, Price

MIN_POINTS_RSI = 15       # RSI(14) için en az 15 kapanış gerekir
MIN_POINTS_MACD = 35      # MACD(12,26,9) için pratik minimum
MIN_POINTS_MA200 = 200
MIN_POINTS_MA50 = 50
MIN_POINTS_ATR = 15


@dataclass(slots=True)
class TechnicalSignals:
    symbol: str
    name: str
    last_close: float | None = None
    change_pct_1d: float | None = None

    ma50: float | None = None
    ma200: float | None = None
    trend: str = "yetersiz_veri"  # "yukari" | "asagi" | "notr" | "yetersiz_veri"
    golden_cross: bool | None = None  # MA50 son 5 günde MA200'ü yukarı kesti mi

    rsi14: float | None = None
    rsi_signal: str = "yetersiz_veri"  # "asiri_satim" | "asiri_alim" | "notr"

    macd_line: float | None = None
    macd_signal_line: float | None = None
    macd_cross: str = "yetersiz_veri"  # "yukari_kesim" | "asagi_kesim" | "yok"

    atr14: float | None = None
    atr_pct: float | None = None  # ATR / son kapanış — normalize edilmiş volatilite


def _load_price_series(session: Session, instrument_id: int, limit: int = 300) -> pd.DataFrame:
    prices = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument_id)
        .order_by(Price.date.asc())
        .limit(limit)
    ).all()
    if not prices:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "date": [p.date for p in prices],
            "close": [p.close for p in prices],
            "high": [p.high if p.high is not None else p.close for p in prices],
            "low": [p.low if p.low is not None else p.close for p in prices],
        }
    )


def compute_signals(session: Session, instrument: Instrument) -> TechnicalSignals:
    """Bir enstrüman için tüm teknik göstergeleri hesaplar."""
    sig = TechnicalSignals(symbol=instrument.symbol, name=instrument.name)
    df = _load_price_series(session, instrument.id)
    n = len(df)
    if n == 0:
        return sig

    sig.last_close = float(df["close"].iloc[-1])
    if n >= 2 and df["close"].iloc[-2]:
        sig.change_pct_1d = round((sig.last_close - df["close"].iloc[-2]) / df["close"].iloc[-2] * 100, 2)

    # --- Trend: MA50 / MA200 ---
    if n >= MIN_POINTS_MA50:
        ma50_series = SMAIndicator(df["close"], window=50).sma_indicator()
        sig.ma50 = round(float(ma50_series.iloc[-1]), 4)
    if n >= MIN_POINTS_MA200:
        ma200_series = SMAIndicator(df["close"], window=200).sma_indicator()
        sig.ma200 = round(float(ma200_series.iloc[-1]), 4)

    if sig.ma50 is not None and sig.ma200 is not None:
        sig.trend = "yukari" if sig.ma50 > sig.ma200 else "asagi"
        # Golden/death cross: son 5 günde MA50-MA200 farkının işareti değişti mi
        if n >= MIN_POINTS_MA200 + 5:
            diff = (ma50_series - ma200_series).dropna()
            if len(diff) >= 6:
                recent = diff.iloc[-6:]
                sig.golden_cross = bool((recent.iloc[0] < 0) and (recent.iloc[-1] > 0))
    elif sig.last_close is not None and sig.ma50 is not None:
        # MA200 için yeterli veri yoksa MA50'ye göre kaba bir trend fikri ver
        sig.trend = "yukari" if sig.last_close > sig.ma50 else "asagi"

    # --- Momentum: RSI ---
    if n >= MIN_POINTS_RSI:
        rsi_series = RSIIndicator(df["close"], window=14).rsi()
        rsi_val = rsi_series.iloc[-1]
        if pd.notna(rsi_val):
            sig.rsi14 = round(float(rsi_val), 2)
            if sig.rsi14 < 30:
                sig.rsi_signal = "asiri_satim"
            elif sig.rsi14 > 70:
                sig.rsi_signal = "asiri_alim"
            else:
                sig.rsi_signal = "notr"

    # --- Momentum: MACD ---
    if n >= MIN_POINTS_MACD:
        macd_ind = MACD(df["close"], window_slow=26, window_fast=12, window_sign=9)
        macd_line = macd_ind.macd()
        signal_line = macd_ind.macd_signal()
        if pd.notna(macd_line.iloc[-1]) and pd.notna(signal_line.iloc[-1]):
            sig.macd_line = round(float(macd_line.iloc[-1]), 4)
            sig.macd_signal_line = round(float(signal_line.iloc[-1]), 4)
            diff = (macd_line - signal_line).dropna()
            if len(diff) >= 2:
                prev_sign = diff.iloc[-2] < 0
                curr_sign = diff.iloc[-1] < 0
                if prev_sign and not curr_sign:
                    sig.macd_cross = "yukari_kesim"
                elif not prev_sign and curr_sign:
                    sig.macd_cross = "asagi_kesim"
                else:
                    sig.macd_cross = "yok"

    # --- Volatilite: ATR ---
    if n >= MIN_POINTS_ATR:
        atr_series = AverageTrueRange(df["high"], df["low"], df["close"], window=14).average_true_range()
        atr_val = atr_series.iloc[-1]
        if pd.notna(atr_val):
            sig.atr14 = round(float(atr_val), 4)
            if sig.last_close:
                sig.atr_pct = round(sig.atr14 / sig.last_close * 100, 2)

    return sig


def compute_all_signals(session: Session) -> list[TechnicalSignals]:
    """Aktif tüm enstrümanlar için teknik sinyalleri hesaplar."""
    instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712
    return [compute_signals(session, inst) for inst in instruments]
