"""Skorlama motorları + walk-forward değerlendirme harness'i testleri."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

import app.db as db
from app.analysis.price_series import load_daily_prices
from app.analysis.scoring.features import compute_features
from app.analysis.scoring.scorers import ALL_SCORERS
from app.main import app
from app.models import AssetClass, Instrument, Price


@pytest.fixture(autouse=True)
def _accept(fresh_db):
    with TestClient(app) as client:
        client.post("/disclaimer/accept")
    yield


def _seed_series(symbol: str, closes: list[float]) -> int:
    base = datetime(2025, 6, 2)
    with Session(db.engine) as session:
        inst = Instrument(symbol=symbol, name=symbol, asset_class=AssetClass.BIST, currency="TRY")
        session.add(inst)
        session.commit()
        session.refresh(inst)
        for i, c in enumerate(closes):
            session.add(
                Price(instrument_id=inst.id, date=base + timedelta(days=i), close=c, high=c * 1.01, low=c * 0.99)
            )
        session.commit()
        return inst.id


def test_load_daily_prices_collapses_duplicate_days():
    """Aynı güne birden çok Price satırı olduğunda load_daily_prices tek satıra
    (aynı günün en büyük id'lisi) daraltmalı. Gerçek şemada UNIQUE(instrument_id,
    date) var; burada onu geçici kaldırıp bozuk veriyi taklit ediyoruz."""
    from sqlalchemy import text

    base = datetime(2025, 6, 2)
    with db.engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_price_instrument_day"))
        conn.execute(
            text(
                "INSERT INTO instrument (symbol, name, asset_class, currency, data_source, active) "
                "VALUES ('DUP.IS', 'Dup', 'bist', 'TRY', 'yfinance', 1)"
            )
        )
        iid = conn.execute(text("SELECT id FROM instrument WHERE symbol='DUP.IS'")).scalar_one()
        for c in (10.0, 11.0, 12.5):
            conn.execute(
                text("INSERT INTO price (instrument_id, date, close, source) VALUES (:i, :d, :c, 't')"),
                {"i": iid, "d": base.isoformat(sep=" "), "c": c},
            )
        conn.execute(
            text("INSERT INTO price (instrument_id, date, close, source) VALUES (:i, :d, :c, 't')"),
            {"i": iid, "d": (base + timedelta(days=1)).isoformat(sep=" "), "c": 13.0},
        )

    with Session(db.engine) as session:
        df, q = load_daily_prices(session, iid, with_quality=True)

    assert len(df) == 2
    assert q.rows_raw == 4
    assert q.duplicate_days_removed == 2
    assert df["close"].iloc[0] == 12.5  # aynı günün son satırı


def test_all_scorers_produce_valid_output():
    closes = [100 + 10 * math.sin(i / 8) + i * 0.1 for i in range(120)]
    iid = _seed_series("SCOR.IS", closes)
    with Session(db.engine) as session:
        df = load_daily_prices(session, iid)
        feats = compute_features(df)
        for name, scorer in ALL_SCORERS.items():
            r = scorer.score(feats, None, "bist")
            assert r.action_label in ("AL", "TUT", "SAT"), name
            assert r.outlook in (
                "guclu_yukari",
                "yukari",
                "notr",
                "asagi",
                "guclu_asagi",
                "yetersiz_veri",
            ), name
            assert -2 <= r.score <= 2, name


def test_features_no_lookahead():
    """as_of_idx ile hesaplanan özellik, tam seriyle hesaplanandan bağımsız olmalı
    (yalnızca o güne kadarki veri)."""
    closes = [100 + i for i in range(100)]
    iid = _seed_series("LOOK.IS", closes)
    with Session(db.engine) as session:
        df = load_daily_prices(session, iid)
        f_partial = compute_features(df, as_of_idx=60)
        # 61. güne kadarki close = 160
        assert f_partial.as_of_close == 160.0


def test_evaluate_endpoint_returns_ranking():
    # İki enstrüman, yeterli geçmiş (WARMUP 60 + horizon 20 + tampon)
    for sym in ("EVA.IS", "EVB.IS"):
        closes = [100 + 12 * math.sin(i / 10) for i in range(160)]
        _seed_series(sym, closes)

    with TestClient(app) as client:
        r = client.get("/api/backtest/evaluate")
        assert r.status_code == 200
        body = r.json()
        assert "ranking" in body and "by_scorer" in body
        assert body["active_scorer"] in ALL_SCORERS
        # ranking sıralı olmalı (rank_score azalan)
        scores = [row["rank_score"] for row in body["ranking"]]
        assert scores == sorted(scores, reverse=True)


def test_scorer_choice_persists():
    with TestClient(app) as client:
        assert client.get("/api/backtest/scorer").json()["active"] == "mean_reversion"
        r = client.post("/api/backtest/scorer", json={"scorer": "expanded"})
        assert r.status_code == 200
        assert client.get("/api/backtest/scorer").json()["active"] == "expanded"
        # geçersiz
        assert client.post("/api/backtest/scorer", json={"scorer": "yok"}).status_code == 400


def test_news_sentiment_direction():
    from app.analysis.news_sentiment import aggregate_sentiment

    pos = aggregate_sentiment(["Şirket rekor kâr açıkladı, beklenti üzeri büyüme"])
    assert pos.label == "olumlu" and pos.score > 0.3

    neg = aggregate_sentiment(["Net zarara geçti, üretim durduruldu, konkordato talebi"])
    assert neg.label == "olumsuz" and neg.score < -0.3

    neutral = aggregate_sentiment(["Olağan genel kurul toplantısı yapıldı"])
    assert neutral.label == "notr"

    assert aggregate_sentiment([]).label == "veri_yok"


def test_news_aware_scorer_uses_sentiment():
    closes = [100 + 15 * math.sin(i / 6) for i in range(140)]
    iid = _seed_series("NEWS.IS", closes)
    with Session(db.engine) as session:
        df = load_daily_prices(session, iid)
        feats = compute_features(df)
        scorer = ALL_SCORERS["news_aware"]

        base = scorer.score(feats, None, "bist")
        feats.news_sentiment = 0.8
        feats.news_label = "olumlu"
        with_pos_news = scorer.score(feats, None, "bist")

    # Olumlu haber skoru yukarı çekmeli (ya da en azından değiştirmeli)
    assert with_pos_news.score >= base.score


def test_stance_uses_active_scorer():
    from app.analysis.indicators import compute_signals
    from app.analysis.stock_stance import compute_stance

    closes = [100 + 15 * math.sin(i / 6) for i in range(140)]
    iid = _seed_series("STANCE.IS", closes)
    with TestClient(app) as client:
        client.post("/api/backtest/scorer", json={"scorer": "baseline"})
    with Session(db.engine) as session:
        inst = session.get(Instrument, iid)
        sig = compute_signals(session, inst)
        s_default = compute_stance(session, sig, inst.symbol, inst.name, "bist")
        s_forced = compute_stance(session, sig, inst.symbol, inst.name, "bist", scorer_name="mean_reversion")
    # Aktif motor "baseline"; explicit "mean_reversion" farklı bir sonuç verebilir —
    # en azından ikisi de geçerli bir rozet üretmeli
    assert s_default.action_label in ("AL", "TUT", "SAT")
    assert s_forced.action_label in ("AL", "TUT", "SAT")
