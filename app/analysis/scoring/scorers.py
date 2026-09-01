"""Somut scorer'lar — hepsi Scorer protokolünü uygular.

  baseline      : mevcut stock_stance mantığının özellik-vektörü karşılığı (referans)
  weighted      : sürekli, ağırlıklı skor (eşik yerine sinyal büyüklüğü)
  expanded      : weighted + ADX, Bollinger %B, ROC, 52-hafta konumu, OBV
  regime_aware  : expanded + makro rejime göre ağırlık/eşik kaydırma
  ensemble      : yukarıdaki dördünün ortalama oyu

Yeni bir yöntem eklemek: buraya bir sınıf yaz, ALL_SCORERS'a ekle.
"""

from __future__ import annotations

import statistics

from app.analysis.macro_regime import MacroRegime
from app.analysis.scoring.base import ScoreResult, ScoreThresholds, result_from_score
from app.analysis.scoring.features import Features

_STANCE_CLASSES = {"bist", "global_equity"}


def _clip(v: float, lo: float = -1.5, hi: float = 1.5) -> float:
    return max(lo, min(hi, v))


# --------------------------------------------------------------------------- #
class BaselineScorer:
    """Mevcut motorun birebir karşılığı: trend +1, golden_cross +1, RSI aşırılık ±1,
    MACD kesişimi ±1 — tam sayı toplamı, sonra ~[-1,1]'e ölçekle."""

    name = "baseline"
    thresholds = ScoreThresholds(weak=0.15, strong=0.45)

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        if f.rsi14 is None and f.price_vs_ma50_pct is None:
            return result_from_score(0, self.thresholds, [], [], insufficient=True)

        pts = 0
        reasons: list[str] = []
        counters: list[str] = []
        comp: dict[str, float] = {}

        if f.price_vs_ma50_pct is not None:
            if f.price_vs_ma50_pct > 0:
                pts += 1
                comp["trend"] = 1
                reasons.append("Fiyat orta vadeli hareketli ortalamanın üzerinde (yukarı trend).")
            else:
                pts -= 1
                comp["trend"] = -1
                reasons.append("Fiyat orta vadeli hareketli ortalamanın altında (aşağı trend).")

        if f.ma50_vs_ma200_pct is not None and f.ma50_slope_pct is not None:
            if f.ma50_vs_ma200_pct > 0 and f.ma50_slope_pct > 0:
                pts += 1
                comp["cross"] = 1
                reasons.append("MA50, MA200'ün üzerinde ve yükseliyor (golden cross bölgesi).")

        if f.rsi14 is not None:
            if f.rsi14 < 30:
                pts += 1
                comp["rsi"] = 1
                reasons.append(f"RSI {f.rsi14:.0f} ile aşırı satım bölgesinde — teknik tepki ihtimali.")
            elif f.rsi14 > 70:
                pts -= 1
                comp["rsi"] = -1
                counters.append(f"RSI {f.rsi14:.0f} ile aşırı alım bölgesinde — geri çekilme riski artmış olabilir.")

        if f.macd_hist is not None and f.macd_hist_prev is not None:
            if f.macd_hist_prev < 0 <= f.macd_hist:
                pts += 1
                comp["macd"] = 1
                reasons.append("MACD histogramı pozitife döndü — kısa vadeli momentum toparlanıyor olabilir.")
            elif f.macd_hist_prev > 0 >= f.macd_hist:
                pts -= 1
                comp["macd"] = -1
                counters.append("MACD histogramı negatife döndü — kısa vadeli momentum zayıflıyor olabilir.")

        if f.atr_pct is not None and f.atr_pct > 4:
            counters.append(f"Günlük volatilite (ATR) %{f.atr_pct:.1f} ile yüksek — hareketler sert olabilir.")

        score = _clip(pts / 3.0)
        if not reasons:
            reasons.append("Belirgin bir yönlü sinyal tespit edilmedi.")
        return result_from_score(score, self.thresholds, reasons, counters, comp)


# --------------------------------------------------------------------------- #
class WeightedScorer:
    """Sürekli skor: her sinyal, büyüklüğüyle orantılı bir katkı verir. Ağırlıklar
    backtest gözlemlerinden kabaca kalibre edildi (trend + momentum baskın)."""

    name = "weighted"
    thresholds = ScoreThresholds(weak=0.12, strong=0.4)

    W = {
        "trend50": 0.28,
        "trend200": 0.18,
        "cross": 0.16,
        "rsi_mean_revert": 0.14,
        "rsi_slope": 0.08,
        "macd": 0.18,
        "roc": 0.12,
        "bb": 0.08,
    }

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        if f.price_vs_ma50_pct is None and f.rsi14 is None:
            return result_from_score(0, self.thresholds, [], [], insufficient=True)

        s = 0.0
        comp: dict[str, float] = {}
        reasons: list[str] = []
        counters: list[str] = []

        if f.price_vs_ma50_pct is not None:
            c = self.W["trend50"] * _tanh_scale(f.price_vs_ma50_pct, 8)
            s += c
            comp["trend50"] = round(c, 3)
            (reasons if c > 0 else reasons).append(
                f"Fiyat, 50 günlük ortalamadan %{f.price_vs_ma50_pct:+.1f} uzakta."
            )
        if f.price_vs_ma200_pct is not None:
            c = self.W["trend200"] * _tanh_scale(f.price_vs_ma200_pct, 15)
            s += c
            comp["trend200"] = round(c, 3)
        if f.ma50_vs_ma200_pct is not None:
            c = self.W["cross"] * _tanh_scale(f.ma50_vs_ma200_pct, 6)
            s += c
            comp["cross"] = round(c, 3)
            if abs(f.ma50_vs_ma200_pct) > 1:
                (reasons if c > 0 else counters).append(
                    f"MA50, MA200'ün %{f.ma50_vs_ma200_pct:+.1f} {'üzerinde' if c > 0 else 'altında'}."
                )

        if f.rsi14 is not None:
            # Ortalamaya dönüş: aşırı satım pozitif, aşırı alım negatif katkı
            mr = (50 - f.rsi14) / 50
            c = self.W["rsi_mean_revert"] * mr
            s += c
            comp["rsi_mr"] = round(c, 3)
            if f.rsi14 < 32:
                reasons.append(f"RSI {f.rsi14:.0f} — aşırı satım, tepki alımı olasılığı artmış olabilir.")
            elif f.rsi14 > 68:
                counters.append(f"RSI {f.rsi14:.0f} — aşırı alım, kısa vadeli geri çekilme riski.")
        if f.rsi_slope is not None:
            c = self.W["rsi_slope"] * _tanh_scale(f.rsi_slope, 12)
            s += c
            comp["rsi_slope"] = round(c, 3)

        if f.macd_hist is not None:
            c = self.W["macd"] * _tanh_scale(f.macd_hist * 20, 1)
            if f.macd_hist_prev is not None and f.macd_hist_prev < 0 <= f.macd_hist:
                c += self.W["macd"] * 0.5
                reasons.append("MACD histogramı pozitife döndü.")
            elif f.macd_hist_prev is not None and f.macd_hist_prev > 0 >= f.macd_hist:
                c -= self.W["macd"] * 0.5
                counters.append("MACD histogramı negatife döndü.")
            s += c
            comp["macd"] = round(c, 3)

        if f.roc20 is not None:
            c = self.W["roc"] * _tanh_scale(f.roc20, 12)
            s += c
            comp["roc20"] = round(c, 3)

        if f.bb_pctb is not None:
            # %B > 1: bandın üstünde (aşırı), < 0: altında
            c = self.W["bb"] * _tanh_scale((0.5 - f.bb_pctb) * 2, 1)
            s += c
            comp["bb"] = round(c, 3)

        if f.atr_pct is not None and f.atr_pct > 4:
            counters.append(f"Günlük volatilite (ATR) %{f.atr_pct:.1f} — hareketler sert olabilir.")

        if not reasons:
            reasons.append("Sinyaller karışık — belirgin bir yön yok.")
        return result_from_score(_clip(s), self.thresholds, reasons[:5], counters[:4], comp)


# --------------------------------------------------------------------------- #
class ExpandedScorer(WeightedScorer):
    """WeightedScorer + trend gücü (ADX), 52-hafta konumu, hacim onayı."""

    name = "expanded"
    thresholds = ScoreThresholds(weak=0.12, strong=0.42)

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        base = super().score(f, regime, asset_class)
        if base.outlook == "yetersiz_veri":
            return base

        s = base.score
        comp = dict(base.components)
        reasons = list(base.reasons)
        counters = list(base.counter_points)

        # ADX: güçlü trend, mevcut yönü büyütür
        if f.adx is not None and f.adx_pos_di is not None and f.adx_neg_di is not None and f.adx > 20:
            trend_dir = 1 if f.adx_pos_di > f.adx_neg_di else -1
            strength = min((f.adx - 20) / 30, 1.0)
            c = 0.14 * trend_dir * strength
            s += c
            comp["adx"] = round(c, 3)
            if f.adx > 28:
                (reasons if trend_dir > 0 else counters).append(
                    f"ADX {f.adx:.0f} — {'yukarı' if trend_dir > 0 else 'aşağı'} yönlü trend güçlü."
                )

        # 52 haftalık konum: zirveye yakınlık momentum lehine ama aşırı uzaklık riskli
        if f.pct_from_52w_high is not None:
            if -3 < f.pct_from_52w_high <= 0:
                s += 0.06
                comp["52w_high"] = 0.06
                reasons.append("Fiyat 52 haftalık zirvenin hemen altında — güçlü göreli momentum.")
            elif f.pct_from_52w_high < -35:
                s -= 0.05
                comp["52w_high"] = -0.05
        if f.pct_from_52w_low is not None and f.pct_from_52w_low < 4:
            s -= 0.06
            comp["52w_low"] = -0.06
            counters.append("Fiyat 52 haftalık dibe çok yakın — zayıf göreli performans.")

        # Hacim onayı: OBV eğimi fiyat yönüyle aynıysa güçlendir
        if f.obv_slope is not None and f.price_vs_ma50_pct is not None:
            if (f.obv_slope > 0) == (f.price_vs_ma50_pct > 0) and abs(f.obv_slope) > 0.5:
                c = 0.06 * (1 if f.price_vs_ma50_pct > 0 else -1)
                s += c
                comp["obv"] = round(c, 3)
            elif (f.obv_slope > 0) != (f.price_vs_ma50_pct > 0):
                counters.append("Hacim (OBV) fiyat yönünü teyit etmiyor — ıraksama riski.")

        return result_from_score(_clip(s), self.thresholds, reasons[:5], counters[:4], comp)


# --------------------------------------------------------------------------- #
class RegimeAwareScorer(ExpandedScorer):
    """ExpandedScorer + makro rejime göre uyarlama:
      - risk kaçışında (VIX yüksek): momentum/mean-revert sinyallerini kıs, trend'e daha çok güven,
        ve genel skoru hisse/endeks için hafif negatife çek.
      - risk iştahında: yukarı sinyalleri hafif büyüt.
      - faiz yükseliş eğiliminde (Fed/TCMB): hisse skorunu hafif kıs."""

    name = "regime_aware"
    thresholds = ScoreThresholds(weak=0.12, strong=0.42)

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        base = super().score(f, regime, asset_class)
        if base.outlook == "yetersiz_veri" or regime is None or asset_class not in _STANCE_CLASSES:
            return base

        s = base.score
        comp = dict(base.components)
        reasons = list(base.reasons)
        counters = list(base.counter_points)
        adj = 0.0

        if regime.risk_sentiment == "risk_kacisi":
            adj -= 0.12
            counters.append(
                f"Genel risk iştahı zayıf (VIX {regime.vix.last_value:.0f}) — hisse varlıkları baskı altında kalabilir."
            )
        elif regime.risk_sentiment == "risk_istahi" and s > 0:
            adj += 0.06
            reasons.append("Genel risk iştahı güçlü (VIX düşük) — hisseler için destekleyici arka plan.")

        if asset_class == "bist" and regime.tcmb_policy and regime.tcmb_policy.direction == "yukselis":
            adj -= 0.08
            counters.append(
                f"TCMB politika faizi yükseliş eğiliminde (%{regime.tcmb_policy.last_value:.0f}) — TL varlıklara değerleme baskısı."
            )
        elif asset_class == "bist" and regime.tcmb_policy and regime.tcmb_policy.direction == "dusus":
            adj += 0.06
            reasons.append(
                f"TCMB politika faizi indirim eğiliminde (%{regime.tcmb_policy.last_value:.0f}) — risk varlıkları için destekleyici."
            )

        if asset_class == "global_equity" and regime.fed_funds:
            if regime.fed_funds.direction == "yukselis":
                adj -= 0.07
            elif regime.fed_funds.direction == "dusus":
                adj += 0.05

        comp["regime_adj"] = round(adj, 3)
        return result_from_score(_clip(s + adj), self.thresholds, reasons[:6], counters[:5], comp)


# --------------------------------------------------------------------------- #
class MeanReversionScorer:
    """Kısa vadeli ortalamaya dönüş: aşırı satım + banttan sapma = AL, aşırı alım = SAT.
    Trend takibinin tersi mantık — choppy/yatay piyasada momentum'dan iyi olabilir.
    Yalnızca ADX düşükse (belirgin trend yokken) tam güçle çalışır; güçlü trendde kısılır."""

    name = "mean_reversion"
    thresholds = ScoreThresholds(weak=0.15, strong=0.5)

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        if f.rsi14 is None:
            return result_from_score(0, self.thresholds, [], [], insufficient=True)

        s = 0.0
        comp: dict[str, float] = {}
        reasons: list[str] = []
        counters: list[str] = []

        # RSI ortalamaya dönüş çekirdeği
        rsi_dev = (50 - f.rsi14) / 50            # +: aşırı satım, -: aşırı alım
        s += 0.5 * rsi_dev
        comp["rsi_dev"] = round(0.5 * rsi_dev, 3)
        if f.rsi14 < 35:
            reasons.append(f"RSI {f.rsi14:.0f} — aşırı satım; ortalamaya dönüş (tepki) olasılığı.")
        elif f.rsi14 > 65:
            counters.append(f"RSI {f.rsi14:.0f} — aşırı alım; geri çekilme olasılığı.")

        # Bollinger %B: banttan taşma
        if f.bb_pctb is not None:
            dev = (0.5 - f.bb_pctb) * 2         # +: alt banda yakın
            s += 0.35 * dev
            comp["bb_dev"] = round(0.35 * dev, 3)
            if f.bb_pctb < 0.05:
                reasons.append("Fiyat Bollinger alt bandının altında — istatistiksel olarak gergin.")
            elif f.bb_pctb > 0.95:
                counters.append("Fiyat Bollinger üst bandının üstünde — istatistiksel olarak gergin.")

        # Stochastic teyidi
        if f.stoch_k is not None:
            s += 0.15 * ((50 - f.stoch_k) / 50)
            comp["stoch"] = round(0.15 * ((50 - f.stoch_k) / 50), 3)

        # Güçlü trend varsa ortalamaya dönüş tehlikeli — sinyali kıs
        if f.adx is not None and f.adx > 30:
            s *= 0.4
            comp["adx_gate"] = round(s, 3)
            counters.append(f"ADX {f.adx:.0f} — güçlü trend var; ortalamaya dönüş sinyali zayıflatıldı.")

        if not reasons and not counters:
            reasons.append("Fiyat istatistiksel olarak orta bölgede — belirgin bir sapma yok.")
        return result_from_score(_clip(s), self.thresholds, reasons[:4], counters[:4], comp)


class TrendGatedScorer(ExpandedScorer):
    """ExpandedScorer, ama YALNIZCA ADX belirgin bir trend teyit ederse yön sinyali verir.
    ADX < eşik ise her zaman TUT (yön iddia etmez) — 'sinyal kalitesi > sinyal sıklığı'
    hipotezini test eder. Whipsaw'ı azaltmayı hedefler."""

    name = "trend_gated"
    thresholds = ScoreThresholds(weak=0.12, strong=0.42)
    ADX_GATE = 22.0

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        base = super().score(f, regime, asset_class)
        if base.outlook == "yetersiz_veri":
            return base
        if f.adx is None or f.adx < self.ADX_GATE:
            note = (
                f"ADX {f.adx:.0f} < {self.ADX_GATE:.0f} — belirgin bir trend yok, yön sinyali üretilmiyor."
                if f.adx is not None
                else "Trend gücü (ADX) hesaplanamadı — yön sinyali üretilmiyor."
            )
            return result_from_score(
                0.0, self.thresholds, [note], base.counter_points, {**base.components, "adx_gated": 1.0}
            )
        return base


class AdaptiveScorer:
    """Piyasa rejimini tespit edip uygun mantığı seçer:

      - TRENDLİ rejim  (ADX yüksek + fiyat MA'lardan belirgin uzak):
        ExpandedScorer (trend takibi) kullan.
      - YATAY/CHOPPY rejim (ADX düşük, fiyat MA'lara yakın, bant dar):
        MeanReversionScorer kullan.
      - ARADA: ikisinin ağırlıklı ortalaması (ADX'e göre interpolasyon).

    Backtest bulgusu: trend takibi choppy piyasada para kaybettiriyor,
    ortalamaya dönüş ise trendli piyasada. Bu scorer ikisi arasında geçiş yapar."""

    name = "adaptive"
    thresholds = ScoreThresholds(weak=0.13, strong=0.45)
    ADX_TREND = 28.0
    ADX_RANGE = 18.0

    def __init__(self) -> None:
        self._trend = ExpandedScorer()
        self._mr = MeanReversionScorer()

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        t = self._trend.score(f, regime, asset_class)
        m = self._mr.score(f, regime, asset_class)
        if t.outlook == "yetersiz_veri" and m.outlook == "yetersiz_veri":
            return result_from_score(0, self.thresholds, [], [], insufficient=True)

        adx = f.adx if f.adx is not None else 20.0
        # w_trend: 0 (tam range) .. 1 (tam trend)
        if adx >= self.ADX_TREND:
            w_trend = 1.0
        elif adx <= self.ADX_RANGE:
            w_trend = 0.0
        else:
            w_trend = (adx - self.ADX_RANGE) / (self.ADX_TREND - self.ADX_RANGE)

        # Bant genişliği de bilgi verir: çok dar bant = sıkışma = range
        if f.bb_width_pct is not None and f.bb_width_pct < 6:
            w_trend *= 0.6

        ts = t.score if t.outlook != "yetersiz_veri" else 0.0
        ms = m.score if m.outlook != "yetersiz_veri" else 0.0
        blended = w_trend * ts + (1 - w_trend) * ms

        regime_word = "trendli" if w_trend > 0.6 else ("yatay" if w_trend < 0.4 else "geçiş")
        dominant = t if w_trend >= 0.5 else m
        reasons = list(dominant.reasons)
        reasons.insert(0, f"Piyasa rejimi: {regime_word} (ADX {adx:.0f}) — {'trend takibi' if w_trend >= 0.5 else 'ortalamaya dönüş'} mantığı ağırlıkta.")
        comp = {"w_trend": round(w_trend, 2), "trend_score": round(ts, 3), "mr_score": round(ms, 3)}
        return result_from_score(
            _clip(blended), self.thresholds, reasons[:5], dominant.counter_points[:4], comp
        )


class NewsAwareScorer(MeanReversionScorer):
    """MeanReversionScorer (backtest'in kazananı) + küçük bir haber yön bileşeni.

    features.news_sentiment (kural tabanlı, -1..+1) beslendiyse: skora
    NEWS_WEIGHT * sentiment eklenir. Haber verisi yoksa saf mean_reversion'a
    eşittir. Etkisi evaluation.py ile ölçülür (haber sinyali gürültü mü katkı mı?)."""

    name = "news_aware"
    thresholds = ScoreThresholds(weak=0.15, strong=0.5)
    NEWS_WEIGHT = 0.2

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        base = super().score(f, regime, asset_class)
        if base.outlook == "yetersiz_veri" or f.news_sentiment is None or f.news_label in (None, "veri_yok", "notr"):
            return base
        c = self.NEWS_WEIGHT * f.news_sentiment
        comp = {**base.components, "news": round(c, 3)}
        reasons = list(base.reasons)
        counters = list(base.counter_points)
        if f.news_sentiment > 0:
            reasons.append(f"Güncel haber akışı hafif olumlu (kural tabanlı yön: {f.news_sentiment:+.2f}).")
        else:
            counters.append(f"Güncel haber akışı hafif olumsuz (kural tabanlı yön: {f.news_sentiment:+.2f}).")
        return result_from_score(_clip(base.score + c), self.thresholds, reasons[:5], counters[:4], comp)


class EnsembleScorer:
    """baseline + weighted + expanded + regime_aware ortalaması. Yön tutarlıysa
    (hepsi aynı işaret) skoru bir miktar büyütür (konsensüs bonusu)."""

    name = "ensemble"
    thresholds = ScoreThresholds(weak=0.12, strong=0.4)

    def __init__(self) -> None:
        self._members = [
            WeightedScorer(),
            ExpandedScorer(),
            RegimeAwareScorer(),
            MeanReversionScorer(),
        ]

    def score(self, f: Features, regime: MacroRegime | None, asset_class: str) -> ScoreResult:
        results = [m.score(f, regime, asset_class) for m in self._members]
        valid = [r for r in results if r.outlook != "yetersiz_veri"]
        if not valid:
            return result_from_score(0, self.thresholds, [], [], insufficient=True)

        scores = [r.score for r in valid]
        mean = statistics.fmean(scores)
        if all(x > 0 for x in scores):
            mean *= 1.15
        elif all(x < 0 for x in scores):
            mean *= 1.15
        elif max(scores) - min(scores) > 0.5:
            mean *= 0.8  # üyeler çelişiyor — güveni azalt

        # En bilgilendirici üyenin (regime_aware) gerekçelerini kullan
        richest = max(valid, key=lambda r: len(r.reasons) + len(r.counter_points))
        comp = {f"m_{r.__class__.__name__[:-6].lower()}": r.score for r in valid}
        comp["consensus"] = round(mean, 3)
        return result_from_score(
            _clip(mean), self.thresholds, richest.reasons[:5], richest.counter_points[:4], comp
        )


def _tanh_scale(x: float, scale: float) -> float:
    """x/scale'i (-1,1)'e sıkıştırır — büyük sinyaller doygunlaşır, küçükler ~lineer."""
    import math

    return math.tanh(x / scale)


ALL_SCORERS: dict[str, object] = {}
for _cls in (
    BaselineScorer,
    WeightedScorer,
    ExpandedScorer,
    RegimeAwareScorer,
    MeanReversionScorer,
    TrendGatedScorer,
    AdaptiveScorer,
    NewsAwareScorer,
    EnsembleScorer,
):
    _inst = _cls()
    ALL_SCORERS[_inst.name] = _inst


def get_scorer(name: str):
    return ALL_SCORERS.get(name)
