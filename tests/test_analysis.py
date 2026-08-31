"""Faz 1c: deterministik analiz motoru testleri — sentetik veriyle, ağ çağrısı yok."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine

from app.analysis.correlations import compute_correlation_alerts
from app.analysis.indicators import compute_all_signals, compute_signals
from app.analysis.macro_regime import compute_macro_regime
from app.analysis.report import build_deterministic_report, build_markdown_report
from app.models import (
    AssetClass,
    Instrument,
    MacroObservation,
    MacroSeries,
    Price,
)


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_instrument_with_prices(session: Session, symbol: str, closes: list[float], asset_class=AssetClass.BIST) -> Instrument:
    inst = Instrument(symbol=symbol, name=symbol, asset_class=asset_class, currency="USD")
    session.add(inst)
    session.commit()
    session.refresh(inst)

    base_date = datetime(2026, 1, 1)
    for i, close in enumerate(closes):
        session.add(
            Price(
                instrument_id=inst.id,
                date=base_date + timedelta(days=i),
                open=close,
                high=close * 1.01,
                low=close * 0.99,
                close=close,
                volume=1000.0,
            )
        )
    session.commit()
    return inst


def test_indicators_insufficient_data_returns_yetersiz_veri():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_prices(session, "TEST1", [100.0, 101.0, 99.0])
        sig = compute_signals(session, inst)
    assert sig.last_close == 99.0
    assert sig.trend == "yetersiz_veri"
    assert sig.rsi_signal == "yetersiz_veri"


def test_indicators_uptrend_detected_with_enough_data():
    engine = _make_engine()
    # 210 günlük monoton artan seri -> MA50 > MA200 olmalı (yukarı trend)
    closes = [100.0 + i * 0.5 for i in range(210)]
    with Session(engine) as session:
        inst = _seed_instrument_with_prices(session, "TEST2", closes)
        sig = compute_signals(session, inst)
    assert sig.ma50 is not None
    assert sig.ma200 is not None
    assert sig.trend == "yukari"
    assert sig.rsi14 is not None
    # Monoton artan seride RSI yüksek olmalı (aşırı alıma yakın ya da üstünde)
    assert sig.rsi14 > 50


def test_indicators_downtrend_rsi_oversold():
    engine = _make_engine()
    closes = [200.0 - i * 0.5 for i in range(210)]
    with Session(engine) as session:
        inst = _seed_instrument_with_prices(session, "TEST3", closes)
        sig = compute_signals(session, inst)
    assert sig.trend == "asagi"
    assert sig.rsi14 is not None
    assert sig.rsi14 < 50


def test_compute_all_signals_only_active_instruments():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_instrument_with_prices(session, "ACTIVE1", [100.0, 101.0])
        inactive = _seed_instrument_with_prices(session, "INACTIVE1", [50.0, 51.0])
        inactive.active = False
        session.add(inactive)
        session.commit()

        signals = compute_all_signals(session)
    symbols = {s.symbol for s in signals}
    assert "ACTIVE1" in symbols
    assert "INACTIVE1" not in symbols


def _seed_macro_series(session: Session, code: str, name: str, source: str, values: list[float]) -> MacroSeries:
    series = MacroSeries(code=code, name=name, source=source)
    session.add(series)
    session.commit()
    session.refresh(series)
    base_date = datetime(2026, 1, 1)
    for i, val in enumerate(values):
        session.add(MacroObservation(series_id=series.id, date=base_date + timedelta(days=i), value=val))
    session.commit()
    return series


def test_macro_regime_detects_rate_direction_and_yield_curve_inversion():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_macro_series(session, "FED_FUNDS_RATE", "Fed Funds Rate", "fred", [5.5, 5.4, 5.3, 5.2, 5.1, 5.0])
        _seed_macro_series(session, "US_10Y_YIELD", "US 10Y", "fred", [4.0] * 6)
        _seed_macro_series(session, "US_2Y_YIELD", "US 2Y", "fred", [4.5] * 6)  # 2Y > 10Y -> ters eğri
        _seed_macro_series(session, "VIX", "VIX", "fred", [30.0] * 6)  # yüksek volatilite

        regime = compute_macro_regime(session)

    assert regime.fed_funds is not None
    assert regime.fed_funds.direction == "dusus"
    assert regime.yield_curve_spread == -0.5
    assert regime.yield_curve_inverted is True
    assert regime.volatility_regime == "yuksek"
    assert regime.risk_sentiment == "risk_kacisi"
    assert any("tersine dönmüş" in n for n in regime.notes)


def test_correlation_alert_triggers_on_large_dxy_move():
    engine = _make_engine()
    with Session(engine) as session:
        # DXY %5 yükseliyor (eşik %3'ün üstünde)
        _seed_instrument_with_prices(session, "DX-Y.NYB", [100.0, 101.0, 102.0, 103.0, 104.0, 105.0], asset_class=AssetClass.FX)
        alerts = compute_correlation_alerts(session)

    dxy_alerts = [a for a in alerts if a.trigger_symbol == "DX-Y.NYB"]
    assert len(dxy_alerts) == 1
    assert dxy_alerts[0].move_pct > 3.0
    assert "altın" in dxy_alerts[0].message


def test_correlation_alert_silent_below_threshold():
    engine = _make_engine()
    with Session(engine) as session:
        # %1 hareket -> eşik altı, uyarı üretilmemeli
        _seed_instrument_with_prices(session, "BZ=F", [80.0, 80.2, 80.4, 80.5, 80.6, 80.8], asset_class=AssetClass.COMMODITY)
        alerts = compute_correlation_alerts(session)

    assert not any(a.trigger_symbol == "BZ=F" for a in alerts)


def test_build_report_includes_disclaimer_and_is_valid_structure():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_instrument_with_prices(session, "XU100.IS", [100.0 + i * 0.3 for i in range(60)], asset_class=AssetClass.BIST)
        det = build_deterministic_report(session)
        markdown = build_markdown_report(det)

    assert "disclaimer" in det
    assert "yatırım tavsiyesi değildir" in det["disclaimer"].lower()
    assert "technical_signals" in det
    assert "macro_regime" in det
    assert "correlation_alerts" in det

    # Markdown raporun başında VE sonunda disclaimer olmalı (PLAN.md § 5.1)
    assert markdown.strip().startswith("⚠️")
    assert markdown.strip().endswith("DISCLAIMER.md dosyasına bakınız.")
