"""Tek bir hisse için deterministik "teknik görünüm" — PLAN.md ilkesine bağlı kalarak:
kesin al/sat komutu YOK, yalnızca gözlem + gerekçe + karşı senaryo (§ 4.3 Katman 3
prompt kurallarıyla aynı ilke, burada kural tabanlı/LLM'siz uygulanıyor).

Bu, /stocks/{symbol} detay sayfasında "Teknik Görünüm" kartını besler. Kullanıcı
LLM sentezini de (Faz 2 pipeline'ı) aynı hisse için isteyebilir — ikisi birbirini
tamamlar, biri deterministik/anında, diğeri niteliksel/haber bağlamlı.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.analysis.indicators import TechnicalSignals


@dataclass(slots=True)
class StockStance:
    symbol: str
    outlook: str  # "guclu_yukari" | "yukari" | "notr" | "asagi" | "guclu_asagi" | "yetersiz_veri"
    outlook_label: str
    reasons: list[str] = field(default_factory=list)
    counter_points: list[str] = field(default_factory=list)


_OUTLOOK_LABELS = {
    "guclu_yukari": "Güçlü yukarı eğilim",
    "yukari": "Yukarı eğilimli",
    "notr": "Nötr / karışık sinyaller",
    "asagi": "Aşağı eğilimli",
    "guclu_asagi": "Güçlü aşağı eğilim",
    "yetersiz_veri": "Yetersiz veri",
}


def compute_stance(sig: TechnicalSignals) -> StockStance:
    """RSI + trend + MACD kombinasyonundan kural tabanlı bir görünüm skoru üretir.
    Skor yalnızca YÖN VE GÜÇ göstergesidir, bir emir değildir — metinde de emir
    kipi ("al", "sat") hiçbir zaman kullanılmaz, yalnızca "eğilim/risk/gözlem" dili."""
    if sig.trend == "yetersiz_veri" or sig.last_close is None:
        return StockStance(
            symbol=sig.symbol,
            outlook="yetersiz_veri",
            outlook_label=_OUTLOOK_LABELS["yetersiz_veri"],
            reasons=["Yeterli fiyat geçmişi yok — en az birkaç haftalık veri gerekir."],
        )

    score = 0
    reasons: list[str] = []
    counter_points: list[str] = []

    # Trend bileşeni
    if sig.trend == "yukari":
        score += 1
        reasons.append("Fiyat, orta vadeli hareketli ortalamanın üzerinde (yukarı trend).")
    elif sig.trend == "asagi":
        score -= 1
        reasons.append("Fiyat, orta vadeli hareketli ortalamanın altında (aşağı trend).")

    if sig.golden_cross:
        score += 1
        reasons.append("Son günlerde MA50, MA200'ü yukarı kesti (golden cross) — momentum artışı sinyali.")

    # RSI bileşeni
    if sig.rsi_signal == "asiri_alim":
        score -= 1
        counter_points.append(f"RSI {sig.rsi14:.0f} ile aşırı alım bölgesinde — kısa vadeli geri çekilme/konsolidasyon riski artmış olabilir.")
    elif sig.rsi_signal == "asiri_satim":
        score += 1
        reasons.append(f"RSI {sig.rsi14:.0f} ile aşırı satım bölgesinde — teknik olarak tepki alımı ihtimali artmış olabilir.")
    elif sig.rsi14 is not None:
        reasons.append(f"RSI {sig.rsi14:.0f} ile nötr bölgede, belirgin bir aşırılık sinyali yok.")

    # MACD bileşeni
    if sig.macd_cross == "yukari_kesim":
        score += 1
        reasons.append("MACD çizgisi sinyal çizgisini yukarı kesti — kısa vadeli momentum pozitife dönmüş olabilir.")
    elif sig.macd_cross == "asagi_kesim":
        score -= 1
        counter_points.append("MACD çizgisi sinyal çizgisini aşağı kesti — kısa vadeli momentum negatife dönmüş olabilir.")

    # Volatilite notu (skor etkilemez, sadece risk bağlamı)
    if sig.atr_pct is not None and sig.atr_pct > 4:
        counter_points.append(f"Günlük volatilite (ATR) %{sig.atr_pct:.1f} ile yüksek — fiyat hareketleri sert olabilir.")

    if score >= 2:
        outlook = "guclu_yukari"
    elif score == 1:
        outlook = "yukari"
    elif score == 0:
        outlook = "notr"
    elif score == -1:
        outlook = "asagi"
    else:
        outlook = "guclu_asagi"

    if not reasons:
        reasons.append("Belirgin bir yönlü sinyal tespit edilmedi.")

    return StockStance(
        symbol=sig.symbol,
        outlook=outlook,
        outlook_label=_OUTLOOK_LABELS[outlook],
        reasons=reasons,
        counter_points=counter_points,
    )
