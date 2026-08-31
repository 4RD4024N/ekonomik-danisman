"""Kural tabanlı uyarı motoru testleri — sentetik veriyle.

Kullanıcı talebi: "USD/TRY %2 hareket etti, VIX 30'u geçti, portföydeki bir hissede
önemli haber var" gibi uyarılar. Bu testler her kategoriyi (fiyat hareketi, makro
eşik, portföy haberi) ve dedup (aynı olayın tekrar uyarı üretmemesi) davranışını
doğrular."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine, select

from app.analysis.alert_rules import (
    CRYPTO_MOVE_THRESHOLD_PCT,
    PRICE_MOVE_THRESHOLD_PCT,
    run_alert_checks,
)
from app.models import (
    Alert,
    AlertType,
    AssetClass,
    Instrument,
    MacroObservation,
    MacroSeries,
    NewsItem,
    PortfolioPosition,
    Price,
    Transaction,
    TransactionType,
)


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_instrument(session: Session, symbol: str, name: str, asset_class=AssetClass.BIST) -> Instrument:
    inst = Instrument(symbol=symbol, name=name, asset_class=asset_class, currency="TRY")
    session.add(inst)
    session.commit()
    session.refresh(inst)
    return inst


def _add_price(session: Session, instrument_id: int, day_offset: int, close: float) -> None:
    session.add(Price(instrument_id=instrument_id, date=datetime(2026, 1, 1) + timedelta(days=day_offset), close=close))
    session.commit()


def test_price_move_above_threshold_creates_alert():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "USDTRY=X", "USD/TRY", AssetClass.FX)
        _add_price(session, inst.id, 0, 40.0)
        _add_price(session, inst.id, 1, 40.0 * (1 + PRICE_MOVE_THRESHOLD_PCT / 100 + 0.01))

        results = run_alert_checks(session)
        assert results["price_move"] == 1

        alerts = session.exec(select(Alert).where(Alert.type == AlertType.PRICE_MOVE)).all()
        assert len(alerts) == 1
        assert "USD/TRY" in alerts[0].title


def test_price_move_below_threshold_no_alert():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "EURTRY=X", "EUR/TRY", AssetClass.FX)
        _add_price(session, inst.id, 0, 40.0)
        _add_price(session, inst.id, 1, 40.4)  # %1 hareket, eşik altı

        results = run_alert_checks(session)
        assert results["price_move"] == 0


def test_crypto_uses_higher_threshold():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "BTC-USD", "Bitcoin", AssetClass.CRYPTO)
        _add_price(session, inst.id, 0, 100000.0)
        # %4 hareket -> normal eşik (3.0) aşar ama kripto eşiğini (6.0) aşmaz
        _add_price(session, inst.id, 1, 104000.0)

        results = run_alert_checks(session)
        assert results["price_move"] == 0

        # %7 hareket -> kripto eşiğini de aşar
        _add_price(session, inst.id, 2, 111500.0)
        results2 = run_alert_checks(session)
        assert results2["price_move"] == 1
        assert CRYPTO_MOVE_THRESHOLD_PCT == 6.0


def test_price_move_alert_deduplicated_on_rerun():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "GC=F", "Altın", AssetClass.COMMODITY)
        _add_price(session, inst.id, 0, 2000.0)
        _add_price(session, inst.id, 1, 2100.0)  # %5 hareket

        results1 = run_alert_checks(session)
        assert results1["price_move"] == 1

        # Aynı veriyle tekrar çalıştır — dedup_key aynı gün+sembol olduğu için yeni uyarı ÜRETİLMEMELİ
        results2 = run_alert_checks(session)
        assert results2["price_move"] == 0

        alerts = session.exec(select(Alert).where(Alert.type == AlertType.PRICE_MOVE)).all()
        assert len(alerts) == 1


def _seed_macro_series(session: Session, code: str, name: str, values: list[float]) -> MacroSeries:
    series = MacroSeries(code=code, name=name, source="test")
    session.add(series)
    session.commit()
    session.refresh(series)
    base_date = datetime(2026, 1, 1)
    for i, val in enumerate(values):
        session.add(MacroObservation(series_id=series.id, date=base_date + timedelta(days=i), value=val))
    session.commit()
    return series


def test_vix_high_threshold_creates_alert():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_macro_series(session, "VIX", "VIX", [15.0, 16.0, 30.0])  # 30 -> VIX_HIGH=25 üstü

        results = run_alert_checks(session)
        assert results["macro_threshold"] >= 1

        alerts = session.exec(select(Alert).where(Alert.type == AlertType.MACRO_THRESHOLD)).all()
        assert any("VIX" in a.title for a in alerts)


def test_vix_normal_range_no_alert():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_macro_series(session, "VIX", "VIX", [18.0, 19.0, 20.0])  # normal aralık

        results = run_alert_checks(session)
        vix_alerts = session.exec(
            select(Alert).where(Alert.type == AlertType.MACRO_THRESHOLD, Alert.title.like("VIX%"))
        ).all()
        assert vix_alerts == []


def test_new_tcmb_rate_observation_creates_alert():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_macro_series(session, "TCMB_POLICY_RATE", "TCMB Politika Faizi", [40.0, 40.0, 42.5])

        results = run_alert_checks(session)
        assert results["macro_threshold"] >= 1

        alerts = session.exec(select(Alert).where(Alert.type == AlertType.MACRO_THRESHOLD)).all()
        assert any("TCMB" in a.title for a in alerts)


def test_unchanged_rate_no_alert():
    engine = _make_engine()
    with Session(engine) as session:
        _seed_macro_series(session, "FED_FUNDS_RATE", "Fed Funds Rate", [5.25, 5.25, 5.25])

        run_alert_checks(session)
        rate_alerts = session.exec(
            select(Alert).where(Alert.type == AlertType.MACRO_THRESHOLD, Alert.title.like("Fed%"))
        ).all()
        assert rate_alerts == []


def test_portfolio_news_alert_created_for_owned_instrument():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "ASELS", "Aselsan")
        # quantity doğrudan 10 ile açılıyor — gerçek API'de (routes_portfolio.py)
        # recompute_position_from_transactions bunu Transaction kayıtlarından
        # otomatik hesaplar; burada alert_rules.py'yi izole test etmek için
        # doğrudan set ediliyor (Transaction kaydı da, tutarlılık için, ekleniyor).
        pos = PortfolioPosition(instrument_id=inst.id, asset_class=AssetClass.BIST, quantity=10, avg_cost=380.0)
        session.add(pos)
        session.commit()
        session.refresh(pos)
        session.add(Transaction(position_id=pos.id, type=TransactionType.BUY, quantity=10, price=380.0))
        session.commit()

        session.add(
            NewsItem(
                source="Test",
                title="ASELS yeni ihracat anlaşması imzaladı",
                url="http://x.invalid/n1",
                raw_hash="h1",
                importance=3,
                fetched_at=datetime.utcnow(),
            )
        )
        session.commit()

        results = run_alert_checks(session)
        assert results["portfolio_news"] == 1

        alerts = session.exec(select(Alert).where(Alert.type == AlertType.PORTFOLIO_NEWS)).all()
        assert len(alerts) == 1
        assert alerts[0].severity == 3


def test_portfolio_news_ignores_low_importance():
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "THYAO", "Türk Hava Yolları")
        pos = PortfolioPosition(instrument_id=inst.id, asset_class=AssetClass.BIST, quantity=5, avg_cost=300.0)
        session.add(pos)
        session.commit()
        session.refresh(pos)
        session.add(Transaction(position_id=pos.id, type=TransactionType.BUY, quantity=5, price=300.0))
        session.commit()

        session.add(
            NewsItem(
                source="Test",
                title="THYAO rutin bir açıklama yaptı",
                url="http://x.invalid/n2",
                raw_hash="h2",
                importance=0,  # eşik altı (MIN_NEWS_IMPORTANCE=2)
                fetched_at=datetime.utcnow(),
            )
        )
        session.commit()

        results = run_alert_checks(session)
        assert results["portfolio_news"] == 0


def test_portfolio_news_only_for_owned_instruments():
    """Portföyde olmayan bir enstrümanla ilgili haber, önemli olsa bile uyarı üretmemeli."""
    engine = _make_engine()
    with Session(engine) as session:
        _seed_instrument(session, "GARAN", "Garanti BBVA")  # portföyde değil

        session.add(
            NewsItem(
                source="Test",
                title="GARAN büyük bir anlaşma açıkladı",
                url="http://x.invalid/n3",
                raw_hash="h3",
                importance=3,
                fetched_at=datetime.utcnow(),
            )
        )
        session.commit()

        results = run_alert_checks(session)
        assert results["portfolio_news"] == 0


def test_alert_check_one_category_failure_does_not_block_others(monkeypatch):
    """Bir kategori exception fırlatsa bile diğerleri çalışmaya devam etmeli
    (PLAN.md § 5.4 Dayanıklılık)."""
    engine = _make_engine()
    with Session(engine) as session:
        inst = _seed_instrument(session, "USDTRY=X", "USD/TRY", AssetClass.FX)
        _add_price(session, inst.id, 0, 40.0)
        _add_price(session, inst.id, 1, 43.0)

        import app.analysis.alert_rules as alert_rules

        monkeypatch.setattr(alert_rules, "_check_macro_thresholds", lambda s: (_ for _ in ()).throw(RuntimeError("boom")))

        results = run_alert_checks(session)
        assert results["price_move"] == 1  # diğer kategori hâlâ çalıştı
        assert results["macro_threshold"] == 0  # başarısız kategori 0 döndü, sistem çökmedi
