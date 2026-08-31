"""Makro rejim sınıflaması — PLAN.md § 4.1 Yaklaşım A.

MacroObservation tablosundaki serilerden (Fed faizi, TCMB faizi, VIX, getiri eğrisi)
deterministik bir "piyasa rejimi" özeti çıkarır: faiz yönü (son N gözlemin trendi),
getiri eğrisi tersine dönmüş mü (10Y-2Y), volatilite rejimi (VIX seviyesine göre).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlmodel import Session, select

from app.models import MacroObservation, MacroSeries

# Fed faizi/TCMB faizi gibi seriler için "son N gözlem" penceresi — kısa vadeli
# gürültüyü değil, gerçek bir yön değişimini yakalamak için.
RATE_TREND_WINDOW = 6

VIX_LOW = 15
VIX_HIGH = 25


@dataclass(slots=True)
class SeriesTrend:
    code: str
    name: str
    last_value: float | None = None
    direction: str = "yetersiz_veri"  # "yukselis" | "dusus" | "yatay" | "yetersiz_veri"
    change_from_window_start: float | None = None


@dataclass(slots=True)
class MacroRegime:
    fed_funds: SeriesTrend | None = None
    tcmb_policy: SeriesTrend | None = None
    us_10y: SeriesTrend | None = None
    us_2y: SeriesTrend | None = None
    vix: SeriesTrend | None = None

    yield_curve_spread: float | None = None  # US_10Y - US_2Y
    yield_curve_inverted: bool | None = None

    volatility_regime: str = "yetersiz_veri"  # "dusuk" | "normal" | "yuksek" | "yetersiz_veri"
    risk_sentiment: str = "yetersiz_veri"  # "risk_istahi" | "notr" | "risk_kacisi" | "yetersiz_veri"

    notes: list[str] = field(default_factory=list)


def _get_series_trend(session: Session, code: str, window: int = RATE_TREND_WINDOW) -> SeriesTrend | None:
    series = session.exec(select(MacroSeries).where(MacroSeries.code == code)).first()
    if series is None:
        return None

    obs = session.exec(
        select(MacroObservation)
        .where(MacroObservation.series_id == series.id)
        .order_by(MacroObservation.date.desc())
        .limit(window)
    ).all()
    if not obs:
        return SeriesTrend(code=code, name=series.name)

    obs = list(reversed(obs))  # eskiden yeniye
    trend = SeriesTrend(code=code, name=series.name, last_value=obs[-1].value)

    if len(obs) >= 2:
        start_val = obs[0].value
        end_val = obs[-1].value
        trend.change_from_window_start = round(end_val - start_val, 4)
        # Faiz serileri için küçük gürültüyü "yatay" saymak amacıyla eşik kullanılır.
        threshold = max(abs(start_val) * 0.005, 0.01)
        if trend.change_from_window_start > threshold:
            trend.direction = "yukselis"
        elif trend.change_from_window_start < -threshold:
            trend.direction = "dusus"
        else:
            trend.direction = "yatay"

    return trend


def compute_macro_regime(session: Session) -> MacroRegime:
    regime = MacroRegime()

    regime.fed_funds = _get_series_trend(session, "FED_FUNDS_RATE")
    regime.tcmb_policy = _get_series_trend(session, "TCMB_POLICY_RATE")
    regime.us_10y = _get_series_trend(session, "US_10Y_YIELD")
    regime.us_2y = _get_series_trend(session, "US_2Y_YIELD")
    regime.vix = _get_series_trend(session, "VIX")

    # Getiri eğrisi: 10Y - 2Y. Negatifse tersine dönmüş (resesyon sinyali olarak izlenir).
    if regime.us_10y and regime.us_2y and regime.us_10y.last_value is not None and regime.us_2y.last_value is not None:
        regime.yield_curve_spread = round(regime.us_10y.last_value - regime.us_2y.last_value, 4)
        regime.yield_curve_inverted = regime.yield_curve_spread < 0
        if regime.yield_curve_inverted:
            regime.notes.append(
                f"ABD getiri eğrisi tersine dönmüş (10Y-2Y = {regime.yield_curve_spread:+.2f}). "
                "Tarihsel olarak resesyon öncüsü sayılır; tek başına zamanlama sinyali değildir."
            )

    # Volatilite rejimi: VIX seviyesine göre kaba sınıflama.
    if regime.vix and regime.vix.last_value is not None:
        v = regime.vix.last_value
        if v < VIX_LOW:
            regime.volatility_regime = "dusuk"
        elif v > VIX_HIGH:
            regime.volatility_regime = "yuksek"
        else:
            regime.volatility_regime = "normal"

    # Risk iştahı: VIX rejimi + faiz yönü birlikte kaba bir "risk_istahi/risk_kacisi" özeti üretir.
    if regime.volatility_regime != "yetersiz_veri":
        if regime.volatility_regime == "yuksek":
            regime.risk_sentiment = "risk_kacisi"
            regime.notes.append(f"VIX yüksek seviyede ({regime.vix.last_value:.1f}) — piyasada risk iştahı zayıf olabilir.")
        elif regime.volatility_regime == "dusuk":
            regime.risk_sentiment = "risk_istahi"
        else:
            regime.risk_sentiment = "notr"

    if regime.fed_funds and regime.fed_funds.direction == "dusus":
        regime.notes.append("Fed faiz indirim eğiliminde — genelde risk varlıkları için destekleyici.")
    elif regime.fed_funds and regime.fed_funds.direction == "yukselis":
        regime.notes.append("Fed faiz artırım eğiliminde — genelde risk varlıkları için baskı unsuru.")

    if regime.tcmb_policy and regime.tcmb_policy.direction == "dusus":
        regime.notes.append("TCMB faiz indirim eğiliminde — TL varlıklar üzerinde kur baskısı izlenmeli.")

    return regime
