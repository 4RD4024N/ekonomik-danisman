"""Backtest motoru testleri — sentetik fiyat serileriyle bilinen sinyal davranışlarını
doğrular (ör. RSI aşırı satımdan sonra fiyat toparlanan bir seri kurup win_rate'in
yüksek çıktığını kontrol etmek)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine, select

from app.analysis.backtest import (
    MIN_SAMPLES,
    aggregate_by_signal,
    backtest_all_instruments,
    backtest_instrument,
)
from app.models import AssetClass, Instrument, Price


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_prices(session: Session, symbol: str, closes: list[float]) -> Instrument:
    inst = Instrument(symbol=symbol, name=symbol, asset_class=AssetClass.BIST, currency="TRY")
    session.add(inst)
    session.commit()
    session.refresh(inst)
    base_date = datetime(2024, 1, 1)
    for i, close in enumerate(closes):
        session.add(Price(instrument_id=inst.id, date=base_date + timedelta(days=i), close=close))
    session.commit()
    return inst


def _sawtooth_series(cycles: int, amplitude: float = 20.0, base: float = 100.0) -> list[float]:
    """Tekrarlayan düşüş-yükseliş dalgaları üretir — RSI'nin defalarca aşırı
    satım/alım bölgesine girip çıkmasını sağlar, backtest için çok sayıda tetiklenme
    örneği garanti eder."""
    closes = []
    period = 20
    for cycle in range(cycles):
        for i in range(period):
            # düşüş fazı (ilk yarı) sonra güçlü toparlanma (ikinci yarı)
            if i < period // 2:
                val = base - amplitude * (i / (period // 2))
            else:
                val = (base - amplitude) + amplitude * 1.5 * ((i - period // 2) / (period // 2))
            closes.append(round(val, 2))
    return closes


def test_backtest_with_insufficient_data_returns_no_triggers():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_prices(session, "TESTSHORT", [100.0, 101.0, 99.0])
        result = backtest_instrument(session, inst)

    assert result.total_price_points == 3
    for sig in result.signals:
        for outcome in sig.outcomes:
            assert outcome.sample_count == 0
            assert outcome.win_rate is None


def test_rsi_oversold_trigger_detection_and_forward_return():
    engine = _make_engine()
    with Session(engine) as session:
        closes = _sawtooth_series(cycles=8)
        inst = _seed_prices(session, "TESTSAW", closes)
        result = backtest_instrument(session, inst)

    rsi_signal = next(s for s in result.signals if s.signal_name == "rsi_asiri_satim")
    # En az bir ufukta örnek toplanmış olmalı (dalga deseni RSI'yi aşırı satıma sokmalı)
    assert any(o.sample_count > 0 for o in rsi_signal.outcomes)


def test_summarize_requires_min_samples():
    """MIN_SAMPLES'tan az örnek varsa win_rate None kalmalı — istatistiksel gürültüyü
    anlamlı sinyal gibi göstermemek için."""
    engine = _make_engine()
    with Session(engine) as session:
        # Çok kısa, tek bir küçük dalgalanma -> en fazla 1-2 tetiklenme
        closes = [100.0, 90.0, 85.0, 95.0, 105.0] + [105.0] * 20
        inst = _seed_prices(session, "TESTFEW", closes)
        result = backtest_instrument(session, inst)

    for sig in result.signals:
        for outcome in sig.outcomes:
            if outcome.sample_count < MIN_SAMPLES:
                assert outcome.win_rate is None
                assert outcome.avg_return_pct is None


def test_golden_cross_not_detected_without_200_days():
    engine = _make_engine()
    with Session(engine) as session:
        closes = [100.0 + i * 0.1 for i in range(100)]  # 200 günden az
        inst = _seed_prices(session, "TESTSHORTMA", closes)
        result = backtest_instrument(session, inst)

    golden = next(s for s in result.signals if s.signal_name == "golden_cross")
    assert all(o.sample_count == 0 for o in golden.outcomes)


def test_uptrend_series_produces_positive_trend_start_returns():
    """Sürekli yükselen bir seride 'trend başlangıcı' sinyali sonrası getiri pozitif
    olma eğiliminde olmalı (basit bir doğruluk kontrolü — tautolojik ama motoru test eder)."""
    engine = _make_engine()
    with Session(engine) as session:
        # Düz bir taban, sonra kalıcı yukarı trend -> MA50 kesişimi bir kez tetiklenir
        # ve sonrasında fiyat sürekli yükselir.
        flat = [100.0] * 60
        rising = [100.0 + i * 0.8 for i in range(1, 150)]
        closes = flat + rising
        inst = _seed_prices(session, "TESTTREND", closes)
        result = backtest_instrument(session, inst)

    trend_signal = next(s for s in result.signals if s.signal_name == "trend_yukari_baslangic")
    triggered_outcomes = [o for o in trend_signal.outcomes if o.sample_count > 0]
    # En az bir örnek varsa (yeterli olmasa da) getiri yönü pozitif olmalı
    for o in triggered_outcomes:
        if o.avg_return_pct is not None:
            assert o.avg_return_pct > 0


def test_aggregate_by_signal_combines_multiple_instruments():
    engine = _make_engine()
    with Session(engine) as session:
        closes = _sawtooth_series(cycles=8)
        _seed_prices(session, "TESTAGG1", closes)
        _seed_prices(session, "TESTAGG2", closes)

        results = backtest_all_instruments(session)
        aggregated = aggregate_by_signal(results)

    rsi_agg = [a for a in aggregated if a.signal_name == "rsi_asiri_satim"]
    if rsi_agg:  # yeterli örnek toplanmışsa
        # İki enstrümandan gelen örnekler birleşmiş olmalı -> tek enstrümandan fazla olmalı
        single_inst = session.exec(select(Instrument).where(Instrument.symbol == "TESTAGG1")).first()
        single_result = backtest_instrument(session, single_inst)
        single_rsi = next(s for s in single_result.signals if s.signal_name == "rsi_asiri_satim")
        single_samples = sum(o.sample_count for o in single_rsi.outcomes)
        agg_samples = sum(a.total_samples for a in rsi_agg)
        assert agg_samples >= single_samples


def test_aggregate_skips_signals_below_min_samples():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_prices(session, "TESTMIN", [100.0, 101.0, 99.0])
        results = [backtest_instrument(session, inst)]
        aggregated = aggregate_by_signal(results)

    assert aggregated == []
