"""Rapor üretimi — PLAN.md § 4.3 Katman 1 + 3 + 4 (Deterministik + LLM Sentez + Sunum).

indicators.py + macro_regime.py + correlations.py çıktılarını birleştirip:
  - yapılandırılmış bir JSON ("piyasa durumu" tablosu, Analysis.deterministic_json)
  - okunabilir bir Markdown rapor (disclaimer başta/sonda, PLAN.md § 5.1)
üretir. build_markdown_report'a opsiyonel bir SynthesisReport (Faz 2 LLM sentezi)
verilirse, deterministik tablonun ardından LLM'in niteliksel yorumu da eklenir
(PLAN.md § 4.3 Katman 4: "deterministik tablo + LLM sentezi yan yana"). LLM
sentezi yoksa (API anahtarı eksik, bütçe aşıldı, hata) rapor tamamen deterministik
kalır — sistem hiçbir zaman LLM'e bağımlı olmaz.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from sqlmodel import Session

from app.analysis.correlations import compute_correlation_alerts
from app.analysis.indicators import TechnicalSignals, compute_all_signals
from app.analysis.macro_regime import compute_macro_regime
from app.analysis.prompts import SynthesisReport

DISCLAIMER_SHORT = (
    "⚠️ Bu rapor yatırım tavsiyesi değildir; yalnızca bilgilendirme amaçlıdır. "
    "SPK mevzuatı anlamında yatırım danışmanlığı faaliyeti teşkil etmez. Tüm "
    "yatırım kararlarının sorumluluğu kullanıcıya aittir. Ayrıntılar için "
    "DISCLAIMER.md dosyasına bakınız."
)


def build_deterministic_report(session: Session) -> dict:
    """Tüm deterministik analiz çıktısını tek bir JSON-uyumlu dict olarak döner."""
    signals = compute_all_signals(session)
    regime = compute_macro_regime(session)
    alerts = compute_correlation_alerts(session)

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "disclaimer": DISCLAIMER_SHORT,
        "technical_signals": [asdict(s) for s in signals],
        "macro_regime": _regime_to_dict(regime),
        "correlation_alerts": [asdict(a) for a in alerts],
    }


def _regime_to_dict(regime) -> dict:
    def series_to_dict(s):
        return asdict(s) if s is not None else None

    return {
        "fed_funds": series_to_dict(regime.fed_funds),
        "tcmb_policy": series_to_dict(regime.tcmb_policy),
        "us_10y": series_to_dict(regime.us_10y),
        "us_2y": series_to_dict(regime.us_2y),
        "vix": series_to_dict(regime.vix),
        "yield_curve_spread": regime.yield_curve_spread,
        "yield_curve_inverted": regime.yield_curve_inverted,
        "volatility_regime": regime.volatility_regime,
        "risk_sentiment": regime.risk_sentiment,
        "notes": regime.notes,
    }


_TREND_LABELS = {
    "yukari": "Yukarı trend",
    "asagi": "Aşağı trend",
    "notr": "Nötr",
    "yetersiz_veri": "Yetersiz veri",
}
_RSI_LABELS = {
    "asiri_satim": "Aşırı satım (RSI<30)",
    "asiri_alim": "Aşırı alım (RSI>70)",
    "notr": "Nötr",
    "yetersiz_veri": "Yetersiz veri",
}
_DIRECTION_LABELS = {
    "yukselis": "Yükseliş eğiliminde",
    "dusus": "Düşüş eğiliminde",
    "yatay": "Yatay",
    "yetersiz_veri": "Yetersiz veri",
}


def _fmt_macd(s: TechnicalSignals) -> str:
    if s.macd_cross == "yetersiz_veri" or s.macd_line is None or s.macd_signal_line is None:
        return "—"
    if s.macd_cross == "yukari_kesim":
        return "yukarı kesim ↑"
    if s.macd_cross == "asagi_kesim":
        return "aşağı kesim ↓"
    # Kesişim yok — mevcut konumu (çizgi sinyalin üstünde mi altında mı) belirt.
    return "üstünde" if s.macd_line > s.macd_signal_line else "altında"


def _fmt_signal_row(s: TechnicalSignals) -> str:
    close = f"{s.last_close:,.4f}" if s.last_close is not None else "—"
    chg = f"{s.change_pct_1d:+.2f}%" if s.change_pct_1d is not None else "—"
    trend = _TREND_LABELS.get(s.trend, s.trend)
    rsi = f"{s.rsi14:.1f} ({_RSI_LABELS.get(s.rsi_signal, s.rsi_signal)})" if s.rsi14 is not None else "—"
    macd = _fmt_macd(s)
    atr = f"%{s.atr_pct:.2f}" if s.atr_pct is not None else "—"
    return f"| {s.name} | {close} | {chg} | {trend} | {rsi} | {macd} | {atr} |"


def build_markdown_report(det: dict, llm: SynthesisReport | None = None) -> str:
    """Deterministik JSON'dan (ve varsa LLM sentezinden) okunabilir bir Markdown rapor üretir."""
    lines: list[str] = []
    lines.append(DISCLAIMER_SHORT)
    lines.append("")
    lines.append(f"# Piyasa Durumu — {det['generated_at'][:16].replace('T', ' ')} (UTC)")
    lines.append("")

    lines.append("## Teknik Sinyaller")
    lines.append("")
    lines.append("| Enstrüman | Son Kapanış | 1G Değişim | Trend | RSI(14) | MACD | ATR% |")
    lines.append("|---|---|---|---|---|---|---|")
    for s in det["technical_signals"]:
        sig = TechnicalSignals(**s)
        lines.append(_fmt_signal_row(sig))
    lines.append("")

    regime = det["macro_regime"]
    lines.append("## Makro Rejim")
    lines.append("")
    if regime.get("fed_funds"):
        fed = regime["fed_funds"]
        lines.append(f"- **Fed Funds Rate:** {fed['last_value']:.2f}% — {_DIRECTION_LABELS.get(fed['direction'], fed['direction'])}")
    if regime.get("tcmb_policy"):
        tcmb = regime["tcmb_policy"]
        lines.append(f"- **TCMB Politika Faizi:** {tcmb['last_value']:.2f}% — {_DIRECTION_LABELS.get(tcmb['direction'], tcmb['direction'])}")
    if regime.get("yield_curve_spread") is not None:
        inv = " ⚠️ (tersine dönmüş)" if regime.get("yield_curve_inverted") else ""
        lines.append(f"- **ABD Getiri Eğrisi (10Y-2Y):** {regime['yield_curve_spread']:+.2f}{inv}")
    if regime.get("vix"):
        vix = regime["vix"]
        vol_regime = (regime.get("volatility_regime") or "—").replace("_", " ")
        lines.append(f"- **VIX:** {vix['last_value']:.1f} — volatilite rejimi: {vol_regime}")
    if regime.get("risk_sentiment") and regime["risk_sentiment"] != "yetersiz_veri":
        lines.append(f"- **Genel risk iştahı:** {regime['risk_sentiment'].replace('_', ' ')}")
    for note in regime.get("notes", []):
        lines.append(f"  - 📌 {note}")
    lines.append("")

    alerts = det.get("correlation_alerts", [])
    lines.append("## Korelasyon Uyarıları")
    lines.append("")
    if not alerts:
        lines.append("Bu çalıştırmada eşik üstü (±%3, kripto için ±%6) belirgin hareket tespit edilmedi.")
    else:
        for a in alerts:
            lines.append(f"- **{a['trigger_name']}** (%{a['move_pct']:+.1f}): {a['message']}")
    lines.append("")

    if llm is not None:
        lines.append("## 🤖 Yapay Zeka Sentezi")
        lines.append("")
        lines.append(
            "_Aşağıdaki bölüm Claude tarafından, yukarıdaki sayısal veriler ve güncel haberler "
            "temel alınarak üretilmiştir. Kesin bir öngörü değil, olasılıklı bir senaryo "
            "değerlendirmesidir — bkz. belirsizlik notu._"
        )
        lines.append("")
        lines.append(llm.market_regime_summary)
        lines.append("")

        if llm.asset_class_views:
            lines.append("### Varlık Sınıfı Görünümleri")
            lines.append("")
            for v in llm.asset_class_views:
                lines.append(f"**{v.asset_class}** — {v.outlook} _(güven: {v.confidence})_")
                for d in v.drivers:
                    lines.append(f"  - ✅ {d}")
                for r in v.risks:
                    lines.append(f"  - ⚠️ {r}")
                if v.sources:
                    lines.append(f"  - 🔗 Kaynaklar: {', '.join(v.sources)}")
                lines.append("")

        if llm.portfolio_observations:
            lines.append("### Portföy Gözlemleri")
            lines.append("")
            for o in llm.portfolio_observations:
                lines.append(f"- **{o.position_label}:** {o.observation}")
            lines.append("")

        if llm.watch_calendar:
            lines.append("### İzlenecek Olaylar")
            lines.append("")
            for w in llm.watch_calendar:
                lines.append(f"- [{w.relevance}] {w.description}")
            lines.append("")

        lines.append(f"_Belirsizlik notu: {llm.uncertainty_note}_")
        lines.append("")

    lines.append("---")
    lines.append(DISCLAIMER_SHORT)

    return "\n".join(lines)
