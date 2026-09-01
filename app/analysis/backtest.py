"""Backtest motoru — deterministik teknik sinyallerin (indicators.py, stock_stance.py)
geçmişte ne kadar isabetli olduğunu ölçer. PLAN.md § 5.3 Faz 3.

Yöntem: "olay çalışması" (event study) — bir sinyal (ör. RSI aşırı satım) geçmişte
tetiklendiği her günü bulur, o günden N gün sonraki getiriyi hesaplar, tüm örneklerin
ortalamasını/başarı oranını (getiri > 0 olan örnek yüzdesi) raporlar. Bu, gerçek bir
alım-satım simülasyonu (portföy/komisyon/kaydırma) DEĞİLDİR — yalnızca "bu sinyal
geçmişte ortalama olarak hangi yöne işaret etmiş" sorusuna yanıt verir. PLAN.md ilkesi
gereği sonuç bir tavsiye değil, sinyalin tarihsel davranışının şeffaf bir özetidir.

Tüm hesaplama LLM'siz, tamamen tekrarlanabilir — PLAN.md § 4.1 "backtest edilebilir"
artısının uygulanmasıdır.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from sqlmodel import Session, select
from ta.momentum import RSIIndicator
from ta.trend import MACD, SMAIndicator

from app.analysis.price_series import load_daily_prices
from app.models import Instrument

# Backtest için minimum örnek sayısı — daha az örnekle sonuç istatistiksel olarak
# anlamsız olur, kullanıcıya "yetersiz veri" gösterilir.
MIN_SAMPLES = 5

HORIZONS = [5, 10, 20]  # sinyal sonrası kaç gün ileriye bakılacak

SIGNAL_LABELS = {
    "rsi_asiri_satim": "RSI Aşırı Satım (<30) sonrası",
    "rsi_asiri_alim": "RSI Aşırı Alım (>70) sonrası",
    "macd_yukari_kesim": "MACD Yukarı Kesim sonrası",
    "macd_asagi_kesim": "MACD Aşağı Kesim sonrası",
    "golden_cross": "Golden Cross (MA50↑MA200) sonrası",
    "death_cross": "Death Cross (MA50↓MA200) sonrası",
    "trend_yukari_baslangic": "Yukarı Trend Başlangıcı (fiyat MA50 üstüne çıktı) sonrası",
}


@dataclass(slots=True)
class SignalOutcome:
    horizon_days: int
    sample_count: int
    win_rate: float | None  # getiri > 0 olan örneklerin yüzdesi
    avg_return_pct: float | None
    median_return_pct: float | None
    _raw_returns: list[float] = field(default_factory=list, repr=False, compare=False)


@dataclass(slots=True)
class SignalBacktestResult:
    signal_name: str
    signal_label: str
    outcomes: list[SignalOutcome]


@dataclass(slots=True)
class InstrumentBacktest:
    symbol: str
    name: str
    total_price_points: int
    signals: list[SignalBacktestResult]


def _load_price_series(session: Session, instrument_id: int) -> pd.DataFrame:
    """Günlük fiyat serisi (bir satır / takvim günü) — bkz. price_series.load_daily_prices."""
    df = load_daily_prices(session, instrument_id)
    if df.empty:
        return pd.DataFrame()
    return df[["date", "close"]].reset_index(drop=True)


def _forward_returns(close: pd.Series, trigger_indices: list[int], horizon: int) -> list[float]:
    """Tetiklenme indekslerinden horizon gün sonraki % getiriyi hesaplar.
    Serinin sonuna yakın tetiklenmeler (horizon kadar gelecek verisi olmayan) atlanır."""
    n = len(close)
    returns = []
    for idx in trigger_indices:
        target = idx + horizon
        if target >= n:
            continue
        start_price = close.iloc[idx]
        end_price = close.iloc[target]
        if start_price and start_price == start_price:  # NaN/0 kontrolü
            returns.append((end_price - start_price) / start_price * 100)
    return returns


def _summarize(returns: list[float], horizon: int) -> SignalOutcome:
    if len(returns) < MIN_SAMPLES:
        return SignalOutcome(
            horizon_days=horizon, sample_count=len(returns), win_rate=None,
            avg_return_pct=None, median_return_pct=None, _raw_returns=returns,
        )
    series = pd.Series(returns)
    win_rate = float((series > 0).mean() * 100)
    return SignalOutcome(
        horizon_days=horizon,
        sample_count=len(returns),
        win_rate=round(win_rate, 1),
        avg_return_pct=round(float(series.mean()), 2),
        median_return_pct=round(float(series.median()), 2),
        _raw_returns=returns,
    )


def _find_rsi_triggers(close: pd.Series) -> tuple[list[int], list[int]]:
    """RSI'nin 30 altına ilk düştüğü / 70 üstüne ilk çıktığı günleri bulur (sürekli
    aşırı bölgede kalınan günlerin hepsini değil, yalnızca ilk giriş anını — aksi halde
    aynı olay defalarca sayılıp örnekler birbirine çok benzer/bağımlı olurdu)."""
    if len(close) < 20:
        return [], []
    rsi = RSIIndicator(close, window=14).rsi()
    oversold = rsi < 30
    overbought = rsi > 70
    oversold_entries = [i for i in range(1, len(rsi)) if oversold.iloc[i] and not oversold.iloc[i - 1]]
    overbought_entries = [i for i in range(1, len(rsi)) if overbought.iloc[i] and not overbought.iloc[i - 1]]
    return oversold_entries, overbought_entries


def _find_macd_triggers(close: pd.Series) -> tuple[list[int], list[int]]:
    if len(close) < 40:
        return [], []
    macd_ind = MACD(close, window_slow=26, window_fast=12, window_sign=9)
    diff = (macd_ind.macd() - macd_ind.macd_signal()).dropna()
    up_crosses = []
    down_crosses = []
    idx_list = diff.index.tolist()
    for pos in range(1, len(idx_list)):
        prev_val = diff.iloc[pos - 1]
        curr_val = diff.iloc[pos]
        if prev_val < 0 and curr_val > 0:
            up_crosses.append(idx_list[pos])
        elif prev_val > 0 and curr_val < 0:
            down_crosses.append(idx_list[pos])
    return up_crosses, down_crosses


def _find_ma_cross_triggers(close: pd.Series) -> tuple[list[int], list[int]]:
    if len(close) < 200:
        return [], []
    ma50 = SMAIndicator(close, window=50).sma_indicator()
    ma200 = SMAIndicator(close, window=200).sma_indicator()
    diff = (ma50 - ma200).dropna()
    golden = []
    death = []
    idx_list = diff.index.tolist()
    for pos in range(1, len(idx_list)):
        prev_val = diff.iloc[pos - 1]
        curr_val = diff.iloc[pos]
        if prev_val < 0 and curr_val > 0:
            golden.append(idx_list[pos])
        elif prev_val > 0 and curr_val < 0:
            death.append(idx_list[pos])
    return golden, death


def _find_trend_start_triggers(close: pd.Series) -> list[int]:
    """Fiyatın MA50'nin altından üstüne ilk geçtiği günler — 'yukarı trend başlangıcı'
    olarak basit bir proxy."""
    if len(close) < 50:
        return []
    ma50 = SMAIndicator(close, window=50).sma_indicator()
    above = (close > ma50).dropna()
    idx_list = above.index.tolist()
    entries = [idx_list[pos] for pos in range(1, len(idx_list)) if above.iloc[pos] and not above.iloc[pos - 1]]
    return entries


def backtest_instrument(session: Session, instrument: Instrument) -> InstrumentBacktest:
    """Bir enstrüman için tüm sinyal tiplerini geriye dönük test eder."""
    df = _load_price_series(session, instrument.id)
    close = df["close"] if not df.empty else pd.Series(dtype=float)
    n = len(close)

    triggers: dict[str, list[int]] = {}
    rsi_oversold, rsi_overbought = _find_rsi_triggers(close)
    triggers["rsi_asiri_satim"] = rsi_oversold
    triggers["rsi_asiri_alim"] = rsi_overbought

    macd_up, macd_down = _find_macd_triggers(close)
    triggers["macd_yukari_kesim"] = macd_up
    triggers["macd_asagi_kesim"] = macd_down

    golden, death = _find_ma_cross_triggers(close)
    triggers["golden_cross"] = golden
    triggers["death_cross"] = death

    triggers["trend_yukari_baslangic"] = _find_trend_start_triggers(close)

    results: list[SignalBacktestResult] = []
    for signal_name, trigger_indices in triggers.items():
        outcomes = [_summarize(_forward_returns(close, trigger_indices, h), h) for h in HORIZONS]
        results.append(
            SignalBacktestResult(
                signal_name=signal_name,
                signal_label=SIGNAL_LABELS[signal_name],
                outcomes=outcomes,
            )
        )

    return InstrumentBacktest(symbol=instrument.symbol, name=instrument.name, total_price_points=n, signals=results)


def backtest_all_instruments(session: Session) -> list[InstrumentBacktest]:
    """Aktif tüm enstrümanlar için backtest çalıştırır."""
    instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712
    return [backtest_instrument(session, inst) for inst in instruments]


@dataclass(slots=True)
class AggregateSignalOutcome:
    signal_name: str
    signal_label: str
    horizon_days: int
    total_samples: int
    win_rate: float | None
    avg_return_pct: float | None


def aggregate_by_signal(results: list[InstrumentBacktest]) -> list[AggregateSignalOutcome]:
    """Tüm enstrümanlardaki aynı sinyal tipini birleştirip genel bir başarı oranı üretir
    — 'RSI aşırı satım TÜM izlenen enstrümanlarda ortalama ne kadar isabetli' sorusuna
    yanıt verir. Her enstrümanın HAM getiri örnekleri birleştirilip tek bir dağılım
    üzerinden win_rate/ortalama hesaplanır (örnek sayısıyla doğal olarak ağırlıklanır —
    özet istatistikleri tekrarlamak yerine ham veriye geri dönülür)."""
    buckets: dict[tuple[str, int], list[float]] = {}
    labels: dict[str, str] = {}

    for inst_result in results:
        for sig_result in inst_result.signals:
            labels[sig_result.signal_name] = sig_result.signal_label
            for outcome in sig_result.outcomes:
                if not outcome._raw_returns:
                    continue
                key = (sig_result.signal_name, outcome.horizon_days)
                buckets.setdefault(key, []).extend(outcome._raw_returns)

    aggregated: list[AggregateSignalOutcome] = []
    for (signal_name, horizon), values in buckets.items():
        if len(values) < MIN_SAMPLES:
            continue
        series = pd.Series(values)
        win_rate = float((series > 0).mean() * 100)
        aggregated.append(
            AggregateSignalOutcome(
                signal_name=signal_name,
                signal_label=labels[signal_name],
                horizon_days=horizon,
                total_samples=len(values),
                win_rate=round(win_rate, 1),
                avg_return_pct=round(float(series.mean()), 2),
            )
        )

    aggregated.sort(key=lambda a: (a.signal_name, a.horizon_days))
    return aggregated
