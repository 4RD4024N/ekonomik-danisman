"""Korelasyon uyarıları — PLAN.md § 4.1 Yaklaşım A.

Bilinen makro-piyasa ilişkilerinden (DXY↑ → altın/EM baskısı, petrol↑ → TR cari
açık baskısı, USD/TRY momentumu) kural tabanlı, açıklamalı uyarılar üretir. Gerçek
istatistiksel korelasyon hesaplamaz — bunlar literatürde bilinen yönlü ilişkilerin
güncel fiyat hareketine uygulanmış halidir (şeffaf, denetlenebilir kurallar).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session, select

from app.models import Instrument, Price

# "Belirgin hareket" eşiği: son N günde bu yüzdenin üzerinde değişim, uyarı tetikler.
MOVE_THRESHOLD_PCT = 3.0
LOOKBACK_DAYS = 5


@dataclass(slots=True)
class CorrelationAlert:
    trigger_symbol: str
    trigger_name: str
    move_pct: float
    message: str
    affected_asset_classes: list[str]


def _recent_move_pct(session: Session, symbol: str, lookback: int = LOOKBACK_DAYS) -> tuple[float | None, Instrument | None]:
    instrument = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
    if instrument is None:
        return None, None
    prices = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument.id)
        .order_by(Price.date.desc())
        .limit(lookback + 1)
    ).all()
    if len(prices) < 2:
        return None, instrument
    latest = prices[0].close
    oldest = prices[-1].close
    if not oldest:
        return None, instrument
    return round((latest - oldest) / oldest * 100, 2), instrument


def compute_correlation_alerts(session: Session) -> list[CorrelationAlert]:
    """Bilinen ilişkilerden, güncel fiyat hareketlerine göre uyarı listesi üretir."""
    alerts: list[CorrelationAlert] = []

    # 1) DXY (dolar endeksi) belirgin hareket etti mi -> altın/EM baskısı
    dxy_move, dxy_inst = _recent_move_pct(session, "DX-Y.NYB")
    if dxy_move is not None and abs(dxy_move) >= MOVE_THRESHOLD_PCT:
        if dxy_move > 0:
            msg = (
                f"Dolar endeksi (DXY) son {LOOKBACK_DAYS} günde %{dxy_move:+.1f} güçlendi. "
                "Tarihsel olarak güçlü dolar; altın ve gelişen piyasa (EM) varlıkları "
                "(BIST dahil) üzerinde baskı yaratma eğilimindedir."
            )
        else:
            msg = (
                f"Dolar endeksi (DXY) son {LOOKBACK_DAYS} günde %{dxy_move:+.1f} zayıfladı. "
                "Tarihsel olarak zayıf dolar; altın ve gelişen piyasa (EM) varlıkları için "
                "destekleyici olma eğilimindedir."
            )
        alerts.append(
            CorrelationAlert(
                trigger_symbol="DX-Y.NYB",
                trigger_name="Dolar Endeksi (DXY)",
                move_pct=dxy_move,
                message=msg,
                affected_asset_classes=["commodity", "global_equity", "bist"],
            )
        )

    # 2) Brent petrol belirgin hareket etti mi -> TR cari açık / enflasyon baskısı
    brent_move, brent_inst = _recent_move_pct(session, "BZ=F")
    if brent_move is not None and abs(brent_move) >= MOVE_THRESHOLD_PCT:
        if brent_move > 0:
            msg = (
                f"Brent petrol son {LOOKBACK_DAYS} günde %{brent_move:+.1f} yükseldi. "
                "Türkiye net enerji ithalatçısı olduğu için bu, cari açık ve enflasyon "
                "üzerinde baskı unsuru olabilir; TL varlıklar bu açıdan izlenmeli."
            )
        else:
            msg = (
                f"Brent petrol son {LOOKBACK_DAYS} günde %{brent_move:+.1f} geriledi. "
                "Türkiye'nin enerji ithalat maliyeti ve cari açık baskısı bu ölçüde "
                "hafifleyebilir."
            )
        alerts.append(
            CorrelationAlert(
                trigger_symbol="BZ=F",
                trigger_name="Brent Petrol",
                move_pct=brent_move,
                message=msg,
                affected_asset_classes=["fx", "bist"],
            )
        )

    # 3) USD/TRY momentumu
    usdtry_move, usdtry_inst = _recent_move_pct(session, "USDTRY=X")
    if usdtry_move is not None and abs(usdtry_move) >= MOVE_THRESHOLD_PCT:
        direction = "değer kaybetti" if usdtry_move > 0 else "değer kazandı"
        msg = (
            f"USD/TRY son {LOOKBACK_DAYS} günde %{usdtry_move:+.1f} hareket etti — TL {direction}. "
            "Belirgin kur hareketleri TCMB politika tepkisi ve ithalat/ihracat maliyetleri "
            "açısından izlenmeli."
        )
        alerts.append(
            CorrelationAlert(
                trigger_symbol="USDTRY=X",
                trigger_name="USD/TRY",
                move_pct=usdtry_move,
                message=msg,
                affected_asset_classes=["fx", "bist"],
            )
        )

    # 4) Bitcoin belirgin hareket etti mi -> kripto risk iştahı genel göstergesi
    btc_move, btc_inst = _recent_move_pct(session, "BTC-USD")
    if btc_move is not None and abs(btc_move) >= MOVE_THRESHOLD_PCT * 2:  # kripto daha volatil, eşik 2x
        direction = "yükseldi" if btc_move > 0 else "geriledi"
        msg = (
            f"Bitcoin son {LOOKBACK_DAYS} günde %{btc_move:+.1f} {direction}. "
            "Kripto genelinde risk iştahının göstergesi olarak izlenebilir."
        )
        alerts.append(
            CorrelationAlert(
                trigger_symbol="BTC-USD",
                trigger_name="Bitcoin",
                move_pct=btc_move,
                message=msg,
                affected_asset_classes=["crypto"],
            )
        )

    return alerts
