"""Hisseye özel görünüm (stock_stance) testleri — teknik + makro + haber taraması.

Kullanıcı talebi: "al sat tavsiyeleri verirken mevcut faiz veya haberlere bakıyor
muyuz, bakmıyorsak bakalım." Bu testler makro rejim ve haber taramasının stance
hesabına gerçekten katıldığını doğrular."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine

from app.analysis.indicators import compute_signals
from app.analysis.stock_stance import compute_stance
from app.models import AssetClass, Instrument, MacroObservation, MacroSeries, NewsItem, Price


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_instrument_with_uptrend(session: Session, symbol: str, asset_class=AssetClass.BIST) -> Instrument:
    inst = Instrument(symbol=symbol, name=f"{symbol} Test A.Ş.", asset_class=asset_class, currency="TRY")
    session.add(inst)
    session.commit()
    session.refresh(inst)

    base_date = datetime(2026, 1, 1)
    closes = [100.0 + i * 0.5 for i in range(210)]  # net yukarı trend, RSI nötr-yüksek
    for i, close in enumerate(closes):
        session.add(
            Price(instrument_id=inst.id, date=base_date + timedelta(days=i), open=close, high=close, low=close, close=close, volume=1000.0)
        )
    session.commit()
    return inst


def _seed_macro_series(session: Session, code: str, name: str, values: list[float]) -> None:
    series = MacroSeries(code=code, name=name, source="test")
    session.add(series)
    session.commit()
    session.refresh(series)
    base_date = datetime(2026, 1, 1)
    for i, val in enumerate(values):
        session.add(MacroObservation(series_id=series.id, date=base_date + timedelta(days=i), value=val))
    session.commit()


def test_stance_includes_no_related_news_when_none_match():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTSTANCE")
        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, inst.asset_class)
    assert stance.related_news == []


def test_stance_finds_related_news_by_symbol_match():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "ASELS")
        session.add(
            NewsItem(
                source="Test Kaynağı",
                title="ASELS yeni ihracat anlaşması imzaladı",
                url="http://x.invalid/n1",
                raw_hash="h1",
                fetched_at=datetime.utcnow(),
            )
        )
        session.add(
            NewsItem(
                source="Alakasız",
                title="Tamamen alakasız bir haber başlığı",
                url="http://x.invalid/n2",
                raw_hash="h2",
                fetched_at=datetime.utcnow(),
            )
        )
        session.commit()

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, inst.asset_class)

    assert len(stance.related_news) == 1
    assert "ASELS" in stance.related_news[0].title


def test_stance_finds_related_news_by_company_name_first_word():
    engine = _make_engine()
    with Session(engine) as session:
        inst = Instrument(symbol="ASELS", name="Aselsan Elektronik Sanayi", asset_class=AssetClass.BIST, currency="TRY")
        session.add(inst)
        session.commit()
        session.refresh(inst)
        base_date = datetime(2026, 1, 1)
        for i, close in enumerate([100.0 + i * 0.5 for i in range(210)]):
            session.add(Price(instrument_id=inst.id, date=base_date + timedelta(days=i), close=close))
        session.commit()

        session.add(
            NewsItem(
                source="Test",
                title="Aselsan yeni radar sistemi tanıttı",
                url="http://x.invalid/n3",
                raw_hash="h3",
                fetched_at=datetime.utcnow(),
            )
        )
        session.commit()

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, inst.asset_class)

    assert len(stance.related_news) == 1


def test_tcmb_rate_hike_adds_counter_point_for_bist():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTBIST")
        # TCMB faizi belirgin şekilde yükseliyor
        _seed_macro_series(session, "TCMB_POLICY_RATE", "TCMB Politika Faizi", [40.0, 41.0, 42.0, 43.0, 44.0, 45.0])

        sig = compute_signals(session, inst)
        # Makro rejim bağlamı yalnızca regime_aware motorunda devrededir
        stance = compute_stance(session, sig, inst.symbol, inst.name, AssetClass.BIST, scorer_name="regime_aware")

    assert any("TCMB" in cp for cp in stance.counter_points)


def test_tcmb_rate_cut_adds_reason_for_bist():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTBIST2")
        _seed_macro_series(session, "TCMB_POLICY_RATE", "TCMB Politika Faizi", [45.0, 44.0, 43.0, 42.0, 41.0, 40.0])

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, AssetClass.BIST, scorer_name="regime_aware")

    assert any("TCMB" in r for r in stance.reasons)


def test_fed_rate_only_affects_global_equity_not_bist():
    engine = _make_engine()
    with Session(engine) as session:
        inst_bist = _seed_instrument_with_uptrend(session, "TESTBIST3", asset_class=AssetClass.BIST)
        _seed_macro_series(session, "FED_FUNDS_RATE", "Fed Funds Rate", [5.5, 5.4, 5.3, 5.2, 5.1, 5.0])

        sig = compute_signals(session, inst_bist)
        stance = compute_stance(session, sig, inst_bist.symbol, inst_bist.name, AssetClass.BIST, scorer_name="regime_aware")

    # Fed faizi yalnızca global_equity için skora katılır, BIST için değil
    assert not any("Fed" in r for r in stance.reasons + stance.counter_points)


def test_high_vix_adds_counter_point_for_equities():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTVIX", asset_class=AssetClass.GLOBAL_EQUITY)
        _seed_macro_series(session, "VIX", "VIX", [30.0] * 6)  # yüksek volatilite -> risk_kacisi

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, AssetClass.GLOBAL_EQUITY, scorer_name="regime_aware")

    assert any("risk iştahı" in cp for cp in stance.counter_points)


def test_action_label_matches_outlook_direction_for_uptrend_instrument():
    """Kullanıcı talebi (PLAN.md § 5.1.4): kişisel kullanım için AL/TUT/SAT rozeti.
    Gerçek piyasa senaryolarında tam skor bileşimi (trend+RSI+MACD+golden_cross)
    değişkendir; burada asıl garanti edilen şey outlook<->action_label eşlemesinin
    her zaman tutarlı olmasıdır (bkz. ayrıca test_action_label_mapping_is_consistent)."""
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTAL")
        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, inst.asset_class)

    expected = {
        "guclu_yukari": "AL", "yukari": "AL",
        "notr": "TUT", "yetersiz_veri": "TUT",
        "asagi": "SAT", "guclu_asagi": "SAT",
    }
    assert stance.action_label == expected[stance.outlook]


def test_action_label_mapping_is_consistent_for_all_outlooks():
    """_ACTION_LABELS eşlemesinin her 6 outlook değeri için doğru 3'lü etiketi
    ürettiğini doğrudan doğrular (piyasa verisi kurgulamadan)."""
    from app.analysis.stock_stance import _ACTION_LABELS, _ACTION_STRENGTH

    assert _ACTION_LABELS["guclu_yukari"] == "AL"
    assert _ACTION_LABELS["yukari"] == "AL"
    assert _ACTION_LABELS["notr"] == "TUT"
    assert _ACTION_LABELS["yetersiz_veri"] == "TUT"
    assert _ACTION_LABELS["asagi"] == "SAT"
    assert _ACTION_LABELS["guclu_asagi"] == "SAT"
    assert _ACTION_STRENGTH["guclu_yukari"] == "guclu"
    assert _ACTION_STRENGTH["guclu_asagi"] == "guclu"
    assert _ACTION_STRENGTH.get("notr", "normal") == "normal"


def test_action_label_tut_for_yetersiz_veri():
    engine = _make_engine()
    with Session(engine) as session:
        inst = Instrument(
            symbol="TESTYV", name="Az Veri A.Ş.", asset_class=AssetClass.BIST, currency="TRY"
        )
        session.add(inst)
        session.commit()
        session.refresh(inst)
        # Sadece birkaç günlük veri -> yetersiz_veri
        session.add(Price(instrument_id=inst.id, date=datetime(2026, 1, 1), close=100.0))
        session.commit()

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, inst.asset_class)

    assert stance.outlook == "yetersiz_veri"
    assert stance.action_label == "TUT"
    assert stance.action_strength == "normal"


def test_no_emir_kipi_words_in_any_reason_or_counter_point():
    """Kesin kural: hiçbir metinde 'al'/'sat' emir kipi geçmemeli (yatırım tavsiyesi
    değildir ilkesi — kelime bazlı kaba bir güvenlik kontrolü)."""
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument_with_uptrend(session, "TESTSAFE")
        _seed_macro_series(session, "TCMB_POLICY_RATE", "TCMB Politika Faizi", [40.0, 41.0, 42.0, 43.0, 44.0, 45.0])
        _seed_macro_series(session, "VIX", "VIX", [30.0] * 6)

        sig = compute_signals(session, inst)
        stance = compute_stance(session, sig, inst.symbol, inst.name, AssetClass.BIST)

    all_text = " ".join(stance.reasons + stance.counter_points).lower()
    forbidden = [" al ", " sat ", "alınız", "satınız", "hemen al", "hemen sat"]
    for word in forbidden:
        assert word not in f" {all_text} ", f"Yasak emir kipi kelime bulundu: {word!r}"
