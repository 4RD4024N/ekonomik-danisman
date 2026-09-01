"""Fiyat serisinden zengin bir özellik vektörü — tüm scorer'ların ortak girdisi.

Bir *tarih kesitinde* (as-of) hesaplanır: yalnızca o güne kadarki veri kullanılır,
böylece walk-forward değerlendirmede geleceğe bakış (look-ahead) olmaz.

Her özellik None olabilir (yetersiz veri). Scorer'lar None'ları görmezden gelir.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from ta.momentum import ROCIndicator, RSIIndicator, StochasticOscillator
from ta.trend import MACD, ADXIndicator, SMAIndicator
from ta.volatility import AverageTrueRange, BollingerBands
from ta.volume import OnBalanceVolumeIndicator


@dataclass(slots=True)
class Features:
    as_of_close: float | None = None

    # Trend
    ma20: float | None = None
    ma50: float | None = None
    ma200: float | None = None
    price_vs_ma50_pct: float | None = None       # (close/ma50 - 1) * 100
    price_vs_ma200_pct: float | None = None
    ma50_vs_ma200_pct: float | None = None        # golden/death yönü ve büyüklüğü
    ma50_slope_pct: float | None = None           # MA50'nin son 10 gündeki eğimi (%)
    adx: float | None = None                      # trend gücü (0-100, >25 güçlü)
    adx_pos_di: float | None = None
    adx_neg_di: float | None = None

    # Momentum
    rsi14: float | None = None
    rsi_slope: float | None = None                # RSI'nin son 5 günlük değişimi
    macd_hist: float | None = None                # MACD - signal (histogram)
    macd_hist_prev: float | None = None
    roc10: float | None = None                    # 10 günlük % değişim
    roc20: float | None = None
    stoch_k: float | None = None

    # Volatilite / bant
    atr_pct: float | None = None
    bb_pctb: float | None = None                  # %B: fiyatın Bollinger bandındaki konumu (0-1)
    bb_width_pct: float | None = None             # bant genişliği / orta bant (%)

    # Konum
    pct_from_52w_high: float | None = None        # negatif: zirvenin altında
    pct_from_52w_low: float | None = None         # pozitif: dipten yukarıda

    # Hacim
    obv_slope: float | None = None                # OBV'nin son 10 günlük normalize eğimi

    # Ham getiri geçmişi (volatilite/Sharpe hesapları için)
    recent_daily_returns: list[float] = field(default_factory=list)

    # Haber yönü (opsiyonel — yalnızca news_sentiment beslendiğinde dolu). -1..+1
    news_sentiment: float | None = None
    news_label: str | None = None            # olumlu | olumsuz | notr | veri_yok


def _slope_pct(series: pd.Series, window: int) -> float | None:
    """Son `window` noktanın lineer eğimi, başlangıç değerine göre yüzde olarak."""
    s = series.dropna()
    if len(s) < window:
        return None
    y = s.iloc[-window:].to_numpy()
    x = range(window)
    n = window
    sx = sum(x)
    sy = float(y.sum())
    sxx = sum(i * i for i in x)
    sxy = sum(i * v for i, v in zip(x, y, strict=False))
    denom = n * sxx - sx * sx
    if denom == 0:
        return None
    slope = (n * sxy - sx * sy) / denom
    base = abs(y[0]) or 1.0
    return round(slope / base * 100, 4)


def compute_features(daily: pd.DataFrame, as_of_idx: int | None = None) -> Features:
    """`daily`: load_daily_prices çıktısı (date, open, high, low, close, volume).
    `as_of_idx`: verilirse yalnızca [0:as_of_idx+1] dilimi kullanılır (walk-forward)."""
    if daily.empty:
        return Features()
    df = daily if as_of_idx is None else daily.iloc[: as_of_idx + 1]
    n = len(df)
    if n == 0:
        return Features()

    close = df["close"].reset_index(drop=True)
    high = df["high"].fillna(df["close"]).reset_index(drop=True)
    low = df["low"].fillna(df["close"]).reset_index(drop=True)
    vol = df["volume"].fillna(0).reset_index(drop=True)

    f = Features(as_of_close=float(close.iloc[-1]))

    if n >= 20:
        f.ma20 = float(SMAIndicator(close, window=20).sma_indicator().iloc[-1])
    if n >= 50:
        ma50 = SMAIndicator(close, window=50).sma_indicator()
        f.ma50 = float(ma50.iloc[-1])
        f.ma50_slope_pct = _slope_pct(ma50, 10)
        if f.ma50:
            f.price_vs_ma50_pct = round((f.as_of_close / f.ma50 - 1) * 100, 3)
    if n >= 200:
        ma200 = SMAIndicator(close, window=200).sma_indicator()
        f.ma200 = float(ma200.iloc[-1])
        if f.ma200:
            f.price_vs_ma200_pct = round((f.as_of_close / f.ma200 - 1) * 100, 3)
        if f.ma50 and f.ma200:
            f.ma50_vs_ma200_pct = round((f.ma50 / f.ma200 - 1) * 100, 3)

    if n >= 20:
        rsi = RSIIndicator(close, window=14).rsi()
        if pd.notna(rsi.iloc[-1]):
            f.rsi14 = round(float(rsi.iloc[-1]), 2)
            if len(rsi.dropna()) >= 6:
                f.rsi_slope = round(float(rsi.iloc[-1] - rsi.iloc[-6]), 2)

    if n >= 40:
        macd = MACD(close, window_slow=26, window_fast=12, window_sign=9)
        hist = (macd.macd() - macd.macd_signal()).dropna()
        if len(hist) >= 2:
            f.macd_hist = round(float(hist.iloc[-1]), 4)
            f.macd_hist_prev = round(float(hist.iloc[-2]), 4)

    if n >= 15:
        f.roc10 = round(float(ROCIndicator(close, window=10).roc().iloc[-1]), 3)
    if n >= 25:
        f.roc20 = round(float(ROCIndicator(close, window=20).roc().iloc[-1]), 3)

    if n >= 20:
        stoch = StochasticOscillator(high, low, close, window=14, smooth_window=3)
        if pd.notna(stoch.stoch().iloc[-1]):
            f.stoch_k = round(float(stoch.stoch().iloc[-1]), 2)

    if n >= 20:
        atr = AverageTrueRange(high, low, close, window=14).average_true_range()
        if pd.notna(atr.iloc[-1]) and f.as_of_close:
            f.atr_pct = round(float(atr.iloc[-1]) / f.as_of_close * 100, 3)

    if n >= 25:
        bb = BollingerBands(close, window=20, window_dev=2)
        hband, lband, mband = bb.bollinger_hband(), bb.bollinger_lband(), bb.bollinger_mavg()
        if pd.notna(hband.iloc[-1]) and hband.iloc[-1] != lband.iloc[-1]:
            f.bb_pctb = round(
                float((f.as_of_close - lband.iloc[-1]) / (hband.iloc[-1] - lband.iloc[-1])), 3
            )
            if mband.iloc[-1]:
                f.bb_width_pct = round(
                    float((hband.iloc[-1] - lband.iloc[-1]) / mband.iloc[-1] * 100), 3
                )

    if n >= 20:
        adx_ind = ADXIndicator(high, low, close, window=14)
        if pd.notna(adx_ind.adx().iloc[-1]):
            f.adx = round(float(adx_ind.adx().iloc[-1]), 2)
            f.adx_pos_di = round(float(adx_ind.adx_pos().iloc[-1]), 2)
            f.adx_neg_di = round(float(adx_ind.adx_neg().iloc[-1]), 2)

    # 52 haftalık (yaklaşık 252 işlem günü, elde yoksa mevcut pencere)
    window_52w = min(n, 252)
    if window_52w >= 20:
        seg = close.iloc[-window_52w:]
        hi, lo = float(seg.max()), float(seg.min())
        if hi:
            f.pct_from_52w_high = round((f.as_of_close / hi - 1) * 100, 2)
        if lo:
            f.pct_from_52w_low = round((f.as_of_close / lo - 1) * 100, 2)

    if n >= 15 and vol.sum() > 0:
        obv = OnBalanceVolumeIndicator(close, vol).on_balance_volume()
        f.obv_slope = _slope_pct(obv, 10)

    if n >= 6:
        rets = close.pct_change().dropna() * 100
        f.recent_daily_returns = [round(float(r), 4) for r in rets.iloc[-min(len(rets), 60):]]

    return f
