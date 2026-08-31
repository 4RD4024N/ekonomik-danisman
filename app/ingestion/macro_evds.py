"""TCMB EVDS API — Türkiye makro/kur verisi (PLAN.md § 3.1 / § 3.1.1).

Kapsam: USD/TRY-EUR/TRY resmi kurları, TCMB politika faizi, TÜFE, rezerv vb.
API anahtarı .env -> EVDS_API_KEY (https://evds2.tcmb.gov.tr -> Kayıt Ol -> Profil ->
API Anahtarı — kopyalama sırasında bir kerelik CAPTCHA gerekir, sonrasında anahtar kalıcıdır).

Not (2026 EVDS yenilemesi): TCMB, EVDS'i evds3.tcmb.gov.tr altında bir React SPA'ya
taşıdı. Kalıcı API-anahtarı sistemi hâlâ çalışıyor ama:
  - Base path değişti: `/service/evds` yerine `/igmevdsms-dis`.
  - URL path-style: parametreler `?a=b&c=d` değil, doğrudan path'e `a=b&c=d` olarak
    eklenir (`?` yok) — httpx.get(params=...) kullanılırsa gateway 404 döner, bu yüzden
    query string elle inşa edilir.
  - `key` header'ı hâlâ geçerli kimlik doğrulama yöntemi.
Bu format, TCMB Web Service kılavuzu ve topluluk kütüphanesi borsapy'nin kaynak
kodu incelenerek doğrulandı (bkz. PLAN.md § 3.1.1).
"""

from __future__ import annotations

from datetime import datetime

import httpx
import structlog

from app.config import get_settings
from app.ingestion.base import MacroPoint

log = structlog.get_logger()

NAME = "evds"
BASE_URL = "https://evds3.tcmb.gov.tr"
API_PREFIX = "/igmevdsms-dis"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/tumSeriler",
}

# Sık kullanılacak seri kodları — EVDS "seri kodu" formatında
SERIES = {
    "USDTRY_OFFICIAL": "TP.DK.USD.A",       # USD alış (TCMB efektif/döviz alış) — günlük
    "EURTRY_OFFICIAL": "TP.DK.EUR.A",       # günlük
    "TCMB_POLICY_RATE": "TP.APIFON4",       # 1 hafta repo (politika faizi) — günlük
    "TR_CPI": "TP.FE.OKTG01",               # TÜFE endeksi (2003=100) — aylık
}

# EVDS frequency kodları: 1=günlük, 2=haftalık, 3=aylık, ... Seri, doğal periyoduyla
# uyumsuz frequency ile istenirse "no data" ya da farklı tarih formatı (aylık seriler
# "YYYY-M") dönebiliyor — bu yüzden seri bazında doğru frequency gönderilir.
DAILY_FREQUENCY = 1
MONTHLY_FREQUENCY = 3
MONTHLY_SERIES = {SERIES["TR_CPI"]}


def fetch_series(series_code: str, start: datetime | None = None) -> list[MacroPoint]:
    settings = get_settings()
    if not settings.evds_api_key:
        log.info("evds.skipped_no_key", series=series_code)
        return []

    start_date = (start or datetime(2020, 1, 1)).strftime("%d-%m-%Y")
    end_date = datetime.now().strftime("%d-%m-%Y")
    frequency = MONTHLY_FREQUENCY if series_code in MONTHLY_SERIES else DAILY_FREQUENCY

    # Path-style query — TCMB gateway `?` ile başlayan standart query string'i
    # 404 ile reddediyor; parametreler doğrudan path'e eklenmeli.
    query = (
        f"series={series_code}&startDate={start_date}&endDate={end_date}"
        f"&type=json&frequency={frequency}"
    )
    url = f"{BASE_URL}{API_PREFIX}/{query}"
    headers = {**BROWSER_HEADERS, "key": settings.evds_api_key}

    try:
        resp = httpx.get(url, headers=headers, timeout=20.0)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("evds.fetch_failed", series=series_code, error=str(exc))
        return []

    items = data.get("items", [])
    # EVDS sütun adı seri kodundaki noktaları alt tire ile değiştirir: TP.DK.USD.A -> TP_DK_USD_A
    value_key = series_code.replace(".", "_")

    points: list[MacroPoint] = []
    for row in items:
        raw_value = row.get(value_key)
        raw_date = row.get("Tarih")
        if raw_value in (None, "") or not raw_date:
            continue
        parsed_date = _parse_evds_date(raw_date)
        if parsed_date is None:
            continue
        try:
            points.append(MacroPoint(date=parsed_date, value=float(str(raw_value).replace(",", "."))))
        except ValueError:
            continue
    return points


def _parse_evds_date(raw_date: str) -> datetime | None:
    """EVDS, seri periyoduna göre farklı tarih formatları döner:
    günlük 'DD-MM-YYYY', aylık 'YYYY-M' (ay adı 1-12, sıfır dolgusuz)."""
    for fmt in ("%d-%m-%Y", "%Y-%m"):
        try:
            return datetime.strptime(raw_date, fmt)
        except ValueError:
            continue
    return None
