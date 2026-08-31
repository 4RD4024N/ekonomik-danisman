"""TCMB EVDS API — Türkiye makro/kur verisi (PLAN.md § 3.1).

Kapsam: USD/TRY-EUR/TRY resmi kurları, TCMB politika faizi, TÜFE, rezerv vb.

⚠️ 2026 EVDS yenilemesi: TCMB, eski kalıcı API-anahtarı sistemini (evds2, GET +
"key" header) kapattı. Yeni sistem (evds3.tcmb.gov.tr) bir React SPA + JSON API'sine
dayanıyor ve kimlik doğrulama kullanıcı adı/şifre ile alınan, ~4 saatte bir süresi
dolan bir JWT ("accessToken") üzerinden yapılıyor. Bu modül:
  1) .env -> EVDS_USERNAME / EVDS_PASSWORD ile otomatik login olur,
  2) accessToken'ı süresi dolana kadar bellekte önbelleğe alır,
  3) POST /igmevdsms-dis/serieList/baslangicBitis ile seri verisi çeker.

Kullanıcı adı/şifre yalnızca localde .env içinde düz metin tutulur (bkz. .env.example
uyarısı) ve yalnızca evds3.tcmb.gov.tr'ye login isteği için kullanılır.
"""

from __future__ import annotations

import base64
import json
import threading
from datetime import datetime

import httpx
import structlog

from app.config import get_settings
from app.ingestion.base import MacroPoint

log = structlog.get_logger()

NAME = "evds"
BASE_URL = "https://evds3.tcmb.gov.tr"
DATA_ENDPOINT = f"{BASE_URL}/igmevdsms-dis/serieList/baslangicBitis"

# TODO(evds-login): Gerçek login endpoint'i ve istek gövdesi doğrulanınca güncellenecek.
# Adaylar (405 dönenler doğru path ama yanlış method/body olabilir): /igmevdsms-dis/login,
# /igmevdsms-dis/authenticate. Kesinleşince burada sabitlenecek.
LOGIN_ENDPOINT = f"{BASE_URL}/igmevdsms-dis/login"

# Sık kullanılacak seri kodları — EVDS "seri kodu" formatında
SERIES = {
    "USDTRY_OFFICIAL": "TP.DK.USD.A",       # USD alış (TCMB efektif/döviz alış)
    "EURTRY_OFFICIAL": "TP.DK.EUR.A",
    "TCMB_POLICY_RATE": "TP.APIFON4",       # 1 hafta repo (politika faizi)
    "TR_CPI": "TP.FE.OKTG01",               # TÜFE (yıllık % değişim)
}

_token_lock = threading.Lock()
_cached_token: str | None = None
_cached_token_exp: float = 0.0  # unix epoch saniye


def _decode_jwt_exp(token: str) -> float:
    """JWT'nin imzasını doğrulamadan sadece 'exp' alanını okur (süre takibi için)."""
    try:
        payload_b64 = token.split(".")[1]
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        return float(payload.get("exp", 0))
    except (IndexError, ValueError, TypeError):
        return 0.0


def _login() -> str | None:
    """EVDS_USERNAME/PASSWORD ile login olup yeni accessToken döner. Başarısızsa None."""
    settings = get_settings()
    if not settings.evds_username or not settings.evds_password:
        log.info("evds.skipped_no_credentials")
        return None

    try:
        resp = httpx.post(
            LOGIN_ENDPOINT,
            json={"username": settings.evds_username, "password": settings.evds_password},
            headers={"Content-Type": "application/json"},
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("evds.login_failed", error=str(exc))
        return None

    token = data.get("accessToken") or data.get("token")
    if not token:
        log.warning("evds.login_no_token_in_response")
        return None
    return token


def _get_token() -> str | None:
    """Geçerli (süresi dolmamış) bir token döner; gerekirse otomatik login olur."""
    global _cached_token, _cached_token_exp
    with _token_lock:
        now = datetime.now().timestamp()
        if _cached_token and now < _cached_token_exp - 60:  # 60s güvenlik payı
            return _cached_token

        token = _login()
        if not token:
            return None
        _cached_token = token
        _cached_token_exp = _decode_jwt_exp(token) or (now + 3600)
        log.info("evds.login_ok", expires_at=datetime.fromtimestamp(_cached_token_exp).isoformat())
        return token


def fetch_series(series_code: str, start: datetime | None = None) -> list[MacroPoint]:
    token = _get_token()
    if not token:
        return []

    try:
        resp = httpx.post(
            DATA_ENDPOINT,
            json={"frequency": 3, "series": [series_code], "datagroups": [None]},
            headers={"Content-Type": "application/json", "Cookie": f"accessToken={token}"},
            timeout=20.0,
        )
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("evds.fetch_failed", series=series_code, error=str(exc))
        return []

    items = data.get("items") if isinstance(data, dict) else data
    if not items:
        log.warning("evds.empty_result", series=series_code)
        return []

    value_key = series_code.replace(".", "_")
    points: list[MacroPoint] = []
    for row in items:
        raw_value = row.get(value_key)
        raw_date = row.get("Tarih")
        if raw_value in (None, "") or not raw_date:
            continue
        try:
            points.append(
                MacroPoint(
                    date=datetime.strptime(raw_date, "%d-%m-%Y"),
                    value=float(str(raw_value).replace(",", ".")),
                )
            )
        except ValueError:
            continue
    return points
