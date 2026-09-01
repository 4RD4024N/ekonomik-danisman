"""Kural tabanlı uyarı motoru — PLAN.md § 5.3 "Kural tabanlı uyarılar".

Üç kategori, hepsi tamamen deterministik/LLM'siz:
  1. Fiyat hareketi: izlenen HERHANGİ bir enstrüman günlük %X'in üzerinde hareket
     ederse (mevcut correlations.py sabit bir sembol setine bakıyordu — bu motor
     tüm aktif enstrümanları, portföydekiler dahil, tarar).
  2. Makro eşik aşımı: VIX eşik üstü/altına geçti, TCMB/Fed'den yeni bir faiz
     gözlemi geldi (karar açıklandı), ABD getiri eğrisi ters dönme durumu değişti.
  3. Portföy özel haber: kullanıcının portföyündeki bir enstrümanla ilgili önemli
     (importance>=2) genel haber veya yeni bir KAP bildirimi.

Her uyarı `dedup_key` ile benzersizleştirilir — aynı olay (ör. aynı gün aynı
enstrümanın hareketi) tekrar tekrar uyarı üretmez. `Alert.dedup_key` unique
olduğu için ikinci ekleme denemesi IntegrityError yerine sessizce atlanır
(bkz. _try_add_alert).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import structlog
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.analysis.macro_regime import VIX_HIGH, VIX_LOW, compute_macro_regime
from app.analysis.price_series import load_daily_prices
from app.models import (
    Alert,
    AlertType,
    AssetClass,
    Instrument,
    MacroObservation,
    MacroSeries,
    NewsItem,
    PortfolioPosition,
)

log = structlog.get_logger()

# Fiyat hareketi eşiği — kripto daha volatil olduğu için ayrı, daha yüksek bir eşik kullanır
# (correlations.py'deki aynı 2x kural mantığıyla tutarlı).
PRICE_MOVE_THRESHOLD_PCT = 3.0
CRYPTO_MOVE_THRESHOLD_PCT = 6.0

# Portföy haber taraması için: son kaç saat içindeki haberler/bildirimler dikkate alınır.
NEWS_LOOKBACK_HOURS = 48
MIN_NEWS_IMPORTANCE = 2


def _try_add_alert(session: Session, alert: Alert) -> bool:
    """dedup_key zaten varsa sessizce atlar (True/False = eklendi mi)."""
    existing = session.exec(select(Alert).where(Alert.dedup_key == alert.dedup_key)).first()
    if existing is not None:
        return False
    session.add(alert)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        return False
    return True


def _check_price_moves(session: Session) -> int:
    """İzlenen tüm aktif enstrümanları tarar, günlük eşik üstü hareketleri uyarıya çevirir."""
    created = 0
    instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712

    for inst in instruments:
        df = load_daily_prices(session, inst.id, limit_days=2)
        if len(df) < 2 or not df["close"].iloc[-2]:
            continue

        latest_close = float(df["close"].iloc[-1])
        prev_close = float(df["close"].iloc[-2])
        latest_date = df["date"].iloc[-1]
        change_pct = (latest_close - prev_close) / prev_close * 100
        threshold = CRYPTO_MOVE_THRESHOLD_PCT if inst.asset_class == AssetClass.CRYPTO else PRICE_MOVE_THRESHOLD_PCT
        if abs(change_pct) < threshold:
            continue

        day_key = latest_date.strftime("%Y-%m-%d")
        direction = "yükseldi" if change_pct > 0 else "geriledi"
        alert = Alert(
            type=AlertType.PRICE_MOVE,
            title=f"{inst.name} %{change_pct:+.1f} {direction}",
            detail=f"{inst.symbol} son kapanışta bir önceki güne göre %{change_pct:+.2f} hareket etti (eşik: %{threshold:.0f}).",
            severity=2 if abs(change_pct) >= threshold * 1.5 else 1,
            instrument_id=inst.id,
            dedup_key=f"price_move:{inst.symbol}:{day_key}",
        )
        if _try_add_alert(session, alert):
            created += 1

    return created


def _check_macro_thresholds(session: Session) -> int:
    """VIX eşik geçişi, yeni TCMB/Fed faiz gözlemi, getiri eğrisi ters dönme durumu."""
    created = 0
    regime = compute_macro_regime(session)

    # VIX eşik geçişi (yüksek/düşük bölgeye giriş)
    if regime.vix and regime.vix.last_value is not None:
        v = regime.vix.last_value
        vix_series = session.exec(select(MacroSeries).where(MacroSeries.code == "VIX")).first()
        if vix_series is not None:
            latest_obs = session.exec(
                select(MacroObservation)
                .where(MacroObservation.series_id == vix_series.id)
                .order_by(MacroObservation.date.desc())
                .limit(1)
            ).first()
            if latest_obs is not None:
                day_key = latest_obs.date.strftime("%Y-%m-%d")
                if v > VIX_HIGH:
                    alert = Alert(
                        type=AlertType.MACRO_THRESHOLD,
                        title=f"VIX yüksek seviyede: {v:.1f}",
                        detail=f"VIX {VIX_HIGH} eşiğinin üzerine çıktı ({v:.1f}) — piyasada risk iştahı zayıflamış olabilir.",
                        severity=2,
                        dedup_key=f"macro_threshold:VIX_HIGH:{day_key}",
                    )
                    if _try_add_alert(session, alert):
                        created += 1
                elif v < VIX_LOW:
                    alert = Alert(
                        type=AlertType.MACRO_THRESHOLD,
                        title=f"VIX düşük seviyede: {v:.1f}",
                        detail=f"VIX {VIX_LOW} eşiğinin altına indi ({v:.1f}) — piyasada risk iştahı güçlenmiş olabilir.",
                        severity=1,
                        dedup_key=f"macro_threshold:VIX_LOW:{day_key}",
                    )
                    if _try_add_alert(session, alert):
                        created += 1

    # Yeni TCMB/Fed faiz gözlemi geldi mi (faiz kararı açıklandı)
    for code, label in (("TCMB_POLICY_RATE", "TCMB Politika Faizi"), ("FED_FUNDS_RATE", "Fed Funds Rate")):
        series = session.exec(select(MacroSeries).where(MacroSeries.code == code)).first()
        if series is None:
            continue
        last_two_obs = session.exec(
            select(MacroObservation)
            .where(MacroObservation.series_id == series.id)
            .order_by(MacroObservation.date.desc())
            .limit(2)
        ).all()
        if len(last_two_obs) < 2:
            continue
        new_val, prev_val = last_two_obs[0].value, last_two_obs[1].value
        if new_val == prev_val:
            continue  # değişiklik yok, karar yeni değil (ör. sabit tutuldu ama zaten aynı sayı)
        day_key = last_two_obs[0].date.strftime("%Y-%m-%d")
        direction = "yükseltildi" if new_val > prev_val else "indirildi"
        alert = Alert(
            type=AlertType.MACRO_THRESHOLD,
            title=f"{label} değişti: %{prev_val:.2f} → %{new_val:.2f}",
            detail=f"{label} {direction} — %{prev_val:.2f}'den %{new_val:.2f}'e.",
            severity=2,
            dedup_key=f"macro_threshold:{code}_CHANGE:{day_key}",
        )
        if _try_add_alert(session, alert):
            created += 1

    # Getiri eğrisi ters dönme durumu (normal <-> ters geçiş)
    if regime.yield_curve_inverted is not None:
        state = "inverted" if regime.yield_curve_inverted else "normal"
        day_key = datetime.utcnow().strftime("%Y-%m-%d")
        # Son 7 günde aynı durumla ilgili uyarı zaten varsa tekrar üretme (günlük dedup
        # yerine "durum değişimi" mantığı: state değiştiğinde bir kez uyar).
        recent = session.exec(
            select(Alert)
            .where(Alert.dedup_key.like(f"macro_threshold:YIELD_CURVE_{state.upper()}:%"))
            .order_by(Alert.created_at.desc())
            .limit(1)
        ).first()
        already_alerted_recently = recent is not None and (datetime.utcnow() - recent.created_at) < timedelta(days=7)
        if regime.yield_curve_inverted and not already_alerted_recently:
            alert = Alert(
                type=AlertType.MACRO_THRESHOLD,
                title="ABD getiri eğrisi tersine döndü",
                detail=f"10Y-2Y spread {regime.yield_curve_spread:+.2f} ile negatif. Tarihsel olarak resesyon öncüsü sayılır.",
                severity=2,
                dedup_key=f"macro_threshold:YIELD_CURVE_INVERTED:{day_key}",
            )
            if _try_add_alert(session, alert):
                created += 1

    return created


def _check_portfolio_news(session: Session) -> int:
    """Portföydeki her pozisyon için: ilişkili enstrümanın son 48 saatteki önemli
    (importance>=2) genel haberlerini kural tabanlı (basit substring) tarar."""
    created = 0
    cutoff = datetime.utcnow() - timedelta(hours=NEWS_LOOKBACK_HOURS)

    positions = session.exec(select(PortfolioPosition).where(PortfolioPosition.quantity > 0)).all()
    instrument_ids = {p.instrument_id for p in positions if p.instrument_id is not None}
    if not instrument_ids:
        return 0

    instruments = session.exec(select(Instrument).where(Instrument.id.in_(instrument_ids))).all()

    for inst in instruments:
        terms = {inst.symbol.upper()}
        first_word = inst.name.split()[0] if inst.name.split() else ""
        if len(first_word) >= 4:
            terms.add(first_word.upper())

        candidates = session.exec(
            select(NewsItem)
            .where(NewsItem.importance >= MIN_NEWS_IMPORTANCE)
            .where(NewsItem.fetched_at >= cutoff)
            .order_by(NewsItem.fetched_at.desc())
            .limit(100)
        ).all()

        for item in candidates:
            haystack = f"{item.title} {item.summary}".upper()
            if not any(term in haystack for term in terms):
                continue
            alert = Alert(
                type=AlertType.PORTFOLIO_NEWS,
                title=f"{inst.name}: {item.title[:80]}",
                detail=item.summary[:280] or item.title,
                severity=3 if item.importance >= 3 else 2,
                instrument_id=inst.id,
                related_url=item.url,
                dedup_key=f"portfolio_news:{inst.symbol}:{item.raw_hash}",
            )
            if _try_add_alert(session, alert):
                created += 1

    return created


def run_alert_checks(session: Session) -> dict[str, int]:
    """Tüm kural kategorilerini çalıştırır. Bir kategori başarısız olsa bile
    diğerleri etkilenmez (PLAN.md § 5.4 Dayanıklılık)."""
    results = {"price_move": 0, "macro_threshold": 0, "portfolio_news": 0}

    try:
        results["price_move"] = _check_price_moves(session)
    except Exception as exc:  # noqa: BLE001
        log.warning("alerts.price_move_failed", error=str(exc))

    try:
        results["macro_threshold"] = _check_macro_thresholds(session)
    except Exception as exc:  # noqa: BLE001
        log.warning("alerts.macro_threshold_failed", error=str(exc))

    try:
        results["portfolio_news"] = _check_portfolio_news(session)
    except Exception as exc:  # noqa: BLE001
        log.warning("alerts.portfolio_news_failed", error=str(exc))

    total = sum(results.values())
    if total:
        log.info("alerts.run_complete", **results, total=total)
    return results
