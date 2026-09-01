"""Aktif veri kaynaklarını birbirine bağlayan orkestrasyon katmanı.

- Piyasa verisi (Instrument tablosundaki her enstrüman): yfinance birincil,
  başarısız olursa Stooq'a düşer (varsa eşleme), sonra kripto için CoinGecko.
- Makro veri: kaynak alanına göre (evds | fred) ilgili modüle yönlendirilir.

Bir kaynak tamamen çökse bile diğer enstrümanların çekilmesi engellenmez —
her enstrüman kendi try/except kapsamında işlenir (PLAN.md § 5.4 Dayanıklılık).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import structlog
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.ingestion import (
    crypto_coingecko,
    macro_evds,
    macro_fred,
    market_borsapy,
    market_stooq,
    market_tefas,
    market_yfinance,
)
from app.ingestion.base import FetchResult
from app.models import AssetClass, Instrument, MacroObservation, MacroSeries, Price

log = structlog.get_logger()

# yfinance sembolünden Stooq sembolüne eşleme — yalnızca yedek olarak devreye girer.
# Kapsam: seed.py'deki varsayılan liste. Yeni enstrüman eklendiğinde burada da eşleme
# tanımlanmazsa Stooq fallback'i o sembol için sessizce atlanır (hata değil).
YFINANCE_TO_STOOQ = {
    "XU100.IS": "xu100",
    "USDTRY=X": "usdtry",
    "EURTRY=X": "eurtry",
    "GC=F": "xauusd",
    "BZ=F": "cb.f",
    "^GSPC": "^spx",
    "^NDX": "^ndx",
    "^TNX": "10usy.b",
    "DX-Y.NYB": "dxy.f",
}

CRYPTO_SYMBOLS = set(crypto_coingecko.COIN_ID_MAP.keys())

# Son bu kadar günün fiyatı, her çekimde kaynaktaki güncel değerle üzerine yazılır
# (gün-içi güncelleme / geç gelen düzeltmeler için). Daha eski günler dokunulmaz.
RECENT_UPSERT_DAYS = 4


def fetch_prices_for_instrument(instrument: Instrument) -> tuple[list, FetchResult]:
    """Bir enstrüman için fallback zinciriyle fiyat noktalarını döner."""
    symbol = instrument.symbol

    if symbol in CRYPTO_SYMBOLS or instrument.asset_class == AssetClass.CRYPTO:
        points = crypto_coingecko.fetch_history(symbol)
        if points:
            return points, FetchResult(source=crypto_coingecko.NAME, ok=True, points_fetched=len(points))
        return [], FetchResult(source=crypto_coingecko.NAME, ok=False, error="no_data")

    # Kullanıcının aratıp eklediği bireysel BIST hisseleri (data_source="borsapy",
    # sembol .IS suffix'siz — ör. "ASELS") için borsapy birincil kaynak: KAP/TradingView
    # tabanlı olduğu için Türk hisselerinde yfinance'ten daha güvenilir (bkz.
    # market_borsapy.py docstring'i).
    if instrument.data_source == market_borsapy.NAME:
        points = market_borsapy.fetch_history(symbol)
        if points:
            return points, FetchResult(source=market_borsapy.NAME, ok=True, points_fetched=len(points))
        # yfinance'e .IS ekleyerek yedek dene
        points = market_yfinance.fetch_history(f"{symbol}.IS")
        if points:
            return points, FetchResult(source=market_yfinance.NAME, ok=True, points_fetched=len(points))
        return [], FetchResult(source=market_borsapy.NAME, ok=False, error="all_sources_failed")

    # TEFAS fonları (data_source="tefas", ör. para piyasası fonları) — başka hiçbir
    # kaynakta yok, fallback zinciri yok (PLAN.md § 5.2.1).
    if instrument.data_source == market_tefas.NAME:
        points = market_tefas.fetch_history(symbol)
        if points:
            return points, FetchResult(source=market_tefas.NAME, ok=True, points_fetched=len(points))
        return [], FetchResult(source=market_tefas.NAME, ok=False, error="all_sources_failed")

    points = market_yfinance.fetch_history(symbol)
    if points:
        return points, FetchResult(source=market_yfinance.NAME, ok=True, points_fetched=len(points))

    stooq_symbol = YFINANCE_TO_STOOQ.get(symbol)
    if stooq_symbol:
        points = market_stooq.fetch_history(stooq_symbol)
        if points:
            return points, FetchResult(source=market_stooq.NAME, ok=True, points_fetched=len(points))

    return [], FetchResult(source=market_yfinance.NAME, ok=False, error="all_sources_failed")


def ingest_all_prices(session: Session) -> dict[str, FetchResult]:
    """Aktif tüm enstrümanlar için fiyat çeker ve SQLite'a yazar.

    Upsert davranışı:
      - Geçmiş günler: yalnızca eksik olan gün eklenir (mevcut kapanış değişmez).
      - SON birkaç gün (RECENT_UPSERT_DAYS): kaynaktan gelen kapanış farklıysa
        mevcut satır GÜNCELLENİR. Böylece gün içinde "Veri Çek"e basınca
        bugünün fiyatı en güncel değere çekilir (kullanıcı talebi: "veri çek'e
        bassam bile aynı verileri görüyorum").
    """
    results: dict[str, FetchResult] = {}
    instruments = session.exec(select(Instrument).where(Instrument.active == True)).all()  # noqa: E712

    upsert_cutoff = (datetime.utcnow() - timedelta(days=RECENT_UPSERT_DAYS)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    for instrument in instruments:
        points, result = fetch_prices_for_instrument(instrument)
        results[instrument.symbol] = result
        result.points_fetched = len(points)

        if not points:
            log.warning("ingest.price_failed", symbol=instrument.symbol, source=result.source)
            continue

        existing: dict[datetime, Price] = {
            r.date.replace(tzinfo=None): r
            for r in session.exec(select(Price).where(Price.instrument_id == instrument.id)).all()
        }
        # Aynı çekimde bir gün birden çok noktayla dönebilir (ör. intraday) —
        # gün başına yalnızca sonuncusunu al ki UNIQUE(instrument_id, date) ihlal olmasın.
        # tzinfo ATILIR: bazı kaynaklar (borsapy) tz-aware datetime döner, DB'deki
        # kayıtlar naive — aksi halde dict/DB anahtarı eşleşmez ve upsert çalışmaz.
        by_day: dict = {}
        for p in points:
            if p.close is None or p.close != p.close:  # NaN/None güvenlik ağı — close NOT NULL
                continue
            day = p.date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
            by_day[day] = p

        added = 0
        updated = 0
        for day, p in sorted(by_day.items()):
            row = existing.get(day)
            if row is None:
                new_row = Price(
                    instrument_id=instrument.id,
                    date=day,
                    open=p.open,
                    high=p.high,
                    low=p.low,
                    close=p.close,
                    volume=p.volume,
                    source=result.source,
                )
                session.add(new_row)
                existing[day] = new_row
                added += 1
            elif day >= upsert_cutoff and abs(row.close - p.close) > 1e-9:
                row.close = p.close
                row.open = p.open if p.open is not None else row.open
                row.high = p.high if p.high is not None else row.high
                row.low = p.low if p.low is not None else row.low
                row.volume = p.volume if p.volume is not None else row.volume
                row.source = result.source
                session.add(row)
                updated += 1

        if added or updated:
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                log.warning("ingest.price_dup_skipped", symbol=instrument.symbol)
                added = updated = 0

        result.rows_written = added + updated
        log.info(
            "ingest.price_ok",
            symbol=instrument.symbol,
            source=result.source,
            added=added,
            updated=updated,
        )

    return results


MACRO_SOURCES = {
    "evds": macro_evds,
    "fred": macro_fred,
}


def ingest_macro_series(session: Session, code: str, source: str, name: str, series_code: str) -> FetchResult:
    """Tek bir makro seriyi çeker ve SQLite'a yazar. Seri kaydı yoksa oluşturur."""
    module = MACRO_SOURCES.get(source)
    if module is None:
        return FetchResult(source=source, ok=False, error="unknown_source")

    series = session.exec(select(MacroSeries).where(MacroSeries.code == code)).first()
    if series is None:
        series = MacroSeries(code=code, name=name, source=source)
        session.add(series)
        session.commit()
        session.refresh(series)

    points = module.fetch_series(series_code)
    if not points:
        return FetchResult(source=source, ok=False, error="no_data_or_no_key")

    existing: dict[datetime, MacroObservation] = {
        o.date.replace(tzinfo=None): o
        for o in session.exec(
            select(MacroObservation).where(MacroObservation.series_id == series.id)
        ).all()
    }
    upsert_cutoff = (datetime.utcnow() - timedelta(days=RECENT_UPSERT_DAYS * 2)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    added = updated = 0
    for p in points:
        day = p.date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        row = existing.get(day)
        if row is None:
            new_obs = MacroObservation(series_id=series.id, date=day, value=p.value)
            session.add(new_obs)
            existing[day] = new_obs
            added += 1
        elif day >= upsert_cutoff and abs(row.value - p.value) > 1e-9:
            row.value = p.value
            session.add(row)
            updated += 1
    if added or updated:
        session.commit()

    log.info("ingest.macro_ok", code=code, source=source, added=added, updated=updated)
    return FetchResult(
        source=source, ok=True, points_fetched=len(points), rows_written=added + updated
    )


def ingest_all_macro(session: Session) -> dict[str, FetchResult]:
    """PLAN.md'de öngörülen çekirdek makro serileri çeker (anahtar yoksa o seri atlanır)."""
    plan = [
        ("FED_FUNDS_RATE", "fred", "Fed Funds Rate", macro_fred.SERIES["FED_FUNDS_RATE"]),
        ("US_CPI", "fred", "US CPI (All Urban)", macro_fred.SERIES["US_CPI"]),
        ("US_10Y_YIELD", "fred", "US 10Y Treasury Yield", macro_fred.SERIES["US_10Y_YIELD"]),
        ("US_2Y_YIELD", "fred", "US 2Y Treasury Yield", macro_fred.SERIES["US_2Y_YIELD"]),
        ("VIX", "fred", "CBOE Volatility Index", macro_fred.SERIES["VIX"]),
        ("TCMB_POLICY_RATE", "evds", "TCMB Politika Faizi (1 Hafta Repo)", macro_evds.SERIES["TCMB_POLICY_RATE"]),
        ("TR_CPI", "evds", "Türkiye TÜFE Endeksi (2003=100)", macro_evds.SERIES["TR_CPI"]),
        ("USDTRY_OFFICIAL", "evds", "USD/TRY (TCMB Resmi)", macro_evds.SERIES["USDTRY_OFFICIAL"]),
    ]
    results: dict[str, FetchResult] = {}
    for code, source, name, series_code in plan:
        results[code] = ingest_macro_series(session, code, source, name, series_code)
    return results
