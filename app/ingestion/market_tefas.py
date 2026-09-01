"""TEFAS (Türkiye Elektronik Fon Alım Satım Platformu) — fon fiyat verisi.

Para piyasası fonları (ör. kullanıcının GYP-1 gibi bahsettiği ürünler), borçlanma
araçları fonları ve döviz/Eurobond fonları TEFAS'ta işlem görür — mevcut BIST/
global hisse/kripto/döviz/emtia kaynaklarında karşılığı yok (PLAN.md § 5.2.1).

`pytefas` (pip) kullanılıyor — TEFAS'ın 2026'da yenilenen resmi
`tefas.gov.tr/api/funds/...` uç noktalarını sarmalıyor, kimlik doğrulama
gerektirmiyor, rate-limit'i (6 istek/dk) ve uzun tarih aralıklarını 28 günlük
parçalara bölmeyi kendisi yönetiyor. Eski `BindHistoryInfo` (form-POST) uç noktası
2026'da kaldırıldığı için kendi HTTP istemcimizi yazmak yerine bu paket tercih
edildi — format değişikliği riski paketin bakımcısına devrediliyor (tıpkı borsapy
gibi, bu proje zaten yarı-resmi/resmi olmayan kaynaklarla bu şekilde çalışıyor).

Ayrı bir "fon arama" API'si yok; `Crawler().fetch(gün, fund_code=None)` o güne ait
TÜM fonları (~2000 satır) döndürüyor — arama bu snapshot üzerinde fund_code/fund_name
substring eşleşmesiyle yapılıyor (registry.py'deki borsapy.search_stocks desenine
benzer, ama TEFAS'ın kendi arama uç noktası olmadığı için client-side filtreleme).

Eurobond/döviz fonları da bu genel arama akışına dahildir — TEFAS'ta "(DÖVİZ)" ibareli
serbest fonlar mevcut, ayrı bir özel akış gerekmiyor (canlı doğrulandı, 2026-08-28
snapshot'ında 527 eşleşme). Kullanıcı TEFAS dışı gerçek bir Eurobond/tahvil tutuyorsa
mevcut PortfolioPosition manuel giriş akışı (rate_bond asset class) zaten yeterli.

fetch_history hata durumunda (TefasAPIError/TefasRateLimitError/
TefasInvalidParameterError, veya geçersiz fon kodu için boş DataFrame) [] döner —
registry.py'nin diğer kaynaklarla aynı dayanıklılık ilkesi.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import structlog

from app.ingestion.base import PricePoint

log = structlog.get_logger()

NAME = "tefas"

# pytefas.Crawler().fetch() tek istekte en fazla ~1 ay veri döndürür, daha uzun
# aralıkları kendisi otomatik parçalara böler (bkz. modül docstring'i) — burada
# yalnızca `period` -> gün sayısı çevrimi için kullanılıyor.
_PERIOD_DAYS = {"1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730}

# Fon arama snapshot'ı için hangi günün verisi kullanılacak — bugünden geriye doğru
# birkaç gün denenir (hafta sonu/tatil günü boş DataFrame dönebilir).
_SEARCH_LOOKBACK_DAYS = 5


def _get_crawler():
    from pytefas import Crawler

    return Crawler()


def search_funds(query: str, limit: int = 15) -> list[dict]:
    """Fon kodu veya isimle TEFAS fonu arar (YAT tipi — yatırım fonları, para
    piyasası/borçlanma/döviz dahil çoğu perakende fon bu kategoride). Hata
    durumunda veya sonuç yoksa [] döner."""
    if not query or not query.strip():
        return []
    q = query.strip().upper()

    try:
        crawler = _get_crawler()
    except Exception as exc:  # noqa: BLE001 — pytefas kurulu değilse/importta hata
        log.warning("tefas.search_import_failed", error=str(exc))
        return []

    df = None
    today = datetime.now()
    for offset in range(_SEARCH_LOOKBACK_DAYS):
        day = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
        try:
            candidate = crawler.fetch(day, columns="info", kind="YAT")
        except Exception as exc:  # noqa: BLE001 — TefasAPIError/RateLimit/InvalidParameter
            log.warning("tefas.search_fetch_failed", day=day, error=str(exc))
            continue
        if candidate is not None and not candidate.empty:
            df = candidate
            break

    if df is None or df.empty:
        return []

    mask = df["fund_code"].astype(str).str.contains(q, case=False, na=False) | df[
        "fund_name"
    ].astype(str).str.contains(q, case=False, na=False)
    matches = df[mask].head(limit)

    return [
        {"symbol": str(row["fund_code"]), "name": str(row["fund_name"]).strip()}
        for _, row in matches.iterrows()
    ]


def fetch_history(symbol: str, period: str = "6mo") -> list[PricePoint]:
    """TEFAS fon kodu (ör. 'AAL') için günlük birim pay değeri geçmişi.
    OHLC/hacim yok — yalnızca close doldurulur (Price modeliyle uyumlu, close
    zorunlu diğer alanlar nullable)."""
    if not symbol:
        return []

    try:
        crawler = _get_crawler()
    except Exception as exc:  # noqa: BLE001
        log.warning("tefas.fetch_import_failed", symbol=symbol, error=str(exc))
        return []

    days = _PERIOD_DAYS.get(period, 180)
    end = datetime.now()
    start = end - timedelta(days=days)

    try:
        df = crawler.fetch(
            start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"), fund_code=symbol
        )
    except Exception as exc:  # noqa: BLE001 — TefasAPIError/TefasRateLimitError/TefasInvalidParameterError
        log.warning("tefas.fetch_history_failed", symbol=symbol, error=str(exc))
        return []

    if df is None or df.empty:
        return []

    points: list[PricePoint] = []
    for _, row in df.iterrows():
        try:
            date = row["date"]
            if not hasattr(date, "to_pydatetime"):
                date = datetime.fromisoformat(str(date))
            else:
                date = date.to_pydatetime()
            price = float(row["price"])
        except (KeyError, TypeError, ValueError):
            continue
        if price != price:  # NaN kontrolü
            continue
        points.append(PricePoint(date=date, close=price))
    return points
