"""Tek bir hisse için deterministik "teknik + makro + haber görünümü" — PLAN.md
ilkesine bağlı kalarak: serbest metin (reasons/counter_points) içinde kesin al/sat
komutu YOK, yalnızca gözlem + gerekçe + karşı senaryo (§ 4.3 Katman 3 prompt
kurallarıyla aynı ilke, burada kural tabanlı/LLM'siz uygulanıyor).

PLAN.md § 5.1.4: Kullanıcının kendi tek-kullanıcı/local kullanım kararıyla, ayrı bir
YAPILANDIRILMIŞ alan olarak (`action_label`) büyük bir AL/TUT/SAT özet rozeti de
üretiliyor — 6 değerli `outlook` skalasının 3 değerli bir eşlemesi, DISCLAIMER.md'de
belirtilen "yalnızca tek kullanıcı, localde, üçüncü kişiye sunulmaksızın" istisnası
kapsamında. Bu rozet serbest metinden bağımsız ve deterministik; `reasons`/
`counter_points` metinleri hâlâ emir kipi kullanmaz.

Üç bileşen birleştirilir:
  1. Teknik sinyaller (RSI, MACD, trend, golden cross) — indicators.py
  2. Makro rejim (Fed/TCMB faiz yönü, VIX/risk iştahı, getiri eğrisi) — macro_regime.py
  3. İlgili haberler: genel RSS akışında şirket ismi/sembolü geçen haberler +
     (BIST hisseleri için) KAP bildirimleri — kural tabanlı metin araması, LLM yok

Bu, /stocks/{symbol} detay sayfasında "Teknik Görünüm" kartını besler. Kullanıcı
isterse ayrıca LLM sentezini de (llm_stock_synthesis.py) aynı hisse için isteyebilir
— o, niteliksel/derinlemesine yorum katar; bu modül anlık ve ücretsizdir.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlmodel import Session, select

from app.analysis.indicators import TechnicalSignals
from app.analysis.macro_regime import MacroRegime, compute_macro_regime
from app.models import AssetClass, NewsItem

# Bir hisseyle ilgili haber taraması için: şirket isminin/sembolün ilk kelimesi
# başlık ya da özette geçiyorsa eşleşme sayılır (basit ama düşük yanlış-pozitifli
# bir yaklaşım — "ASELS" ya da "Aselsan" gibi belirgin isimler için iyi çalışır).
NEWS_SCAN_LIMIT = 200
RELATED_NEWS_LIMIT = 5


@dataclass(slots=True)
class RelatedNewsItem:
    title: str
    source: str
    url: str
    published_at: str | None = None


@dataclass(slots=True)
class StockStance:
    symbol: str
    outlook: str  # "guclu_yukari" | "yukari" | "notr" | "asagi" | "guclu_asagi" | "yetersiz_veri"
    outlook_label: str
    action_label: str = "TUT"  # "AL" | "TUT" | "SAT" — outlook'un 3 değerli özet rozeti
    action_strength: str = "normal"  # "guclu" | "normal"
    reasons: list[str] = field(default_factory=list)
    counter_points: list[str] = field(default_factory=list)
    related_news: list[RelatedNewsItem] = field(default_factory=list)


_OUTLOOK_LABELS = {
    "guclu_yukari": "Güçlü yukarı eğilim",
    "yukari": "Yukarı eğilimli",
    "notr": "Nötr / karışık sinyaller",
    "asagi": "Aşağı eğilimli",
    "guclu_asagi": "Güçlü aşağı eğilim",
    "yetersiz_veri": "Yetersiz veri",
}

# outlook -> AL/TUT/SAT özet rozeti (PLAN.md § 5.1.4). "guclu_*" varyantları için
# action_strength="guclu" — UI'da daha belirgin bir görsel vurgu için kullanılır.
_ACTION_LABELS = {
    "guclu_yukari": "AL",
    "yukari": "AL",
    "notr": "TUT",
    "yetersiz_veri": "TUT",
    "asagi": "SAT",
    "guclu_asagi": "SAT",
}
_ACTION_STRENGTH = {"guclu_yukari": "guclu", "guclu_asagi": "guclu"}


def _find_related_news(session: Session, symbol: str, company_name: str, limit: int = RELATED_NEWS_LIMIT) -> list[RelatedNewsItem]:
    """Genel RSS akışında (dashboard/analiz için zaten çekilmiş NewsItem tablosu)
    şirket ismi veya sembolü geçen son haberleri kural tabanlı arar. LLM kullanmaz,
    basit case-insensitive substring eşleşmesi — yüksek doğrulukta değil ama
    ücretsiz/anlık ve belirgin isimler için pratikte iyi çalışır."""
    # Arama terimleri: sembol (ör. "ASELS") ve şirket isminin ilk anlamlı kelimesi
    # (ör. "Aselsan Elektronik..." -> "Aselsan") — tam şirket adıyla arama çok dar kalır.
    terms = {symbol.upper()}
    first_word = company_name.split()[0] if company_name.split() else ""
    if len(first_word) >= 4:
        terms.add(first_word.upper())

    candidates = session.exec(
        select(NewsItem).order_by(NewsItem.fetched_at.desc()).limit(NEWS_SCAN_LIMIT)
    ).all()

    matched: list[RelatedNewsItem] = []
    for item in candidates:
        haystack = f"{item.title} {item.summary}".upper()
        if any(term in haystack for term in terms):
            matched.append(
                RelatedNewsItem(
                    title=item.title,
                    source=item.source,
                    url=item.url,
                    published_at=item.published_at.isoformat() if item.published_at else None,
                )
            )
            if len(matched) >= limit:
                break
    return matched


def _apply_macro_context(regime: MacroRegime, asset_class: str, reasons: list[str], counter_points: list[str]) -> int:
    """Makro rejimden, varlık sınıfına göre skor katkısı + gerekçe/karşı senaryo üretir.
    Yalnızca BIST/global_equity için anlamlı sinyaller ekler; skor -1..+1 aralığında
    küçük bir düzeltme olarak eklenir (teknik sinyaller ana belirleyici kalır)."""
    delta = 0

    if asset_class == AssetClass.BIST:
        if regime.tcmb_policy and regime.tcmb_policy.direction == "yukselis":
            delta -= 1
            counter_points.append(
                f"TCMB politika faizi yükseliş eğiliminde ({regime.tcmb_policy.last_value:.1f}%) — "
                "TL varlıklar üzerinde değerleme baskısı oluşturabilir."
            )
        elif regime.tcmb_policy and regime.tcmb_policy.direction == "dusus":
            delta += 1
            reasons.append(
                f"TCMB politika faizi indirim eğiliminde ({regime.tcmb_policy.last_value:.1f}%) — "
                "risk varlıkları (BIST dahil) için genelde destekleyici bir ortam."
            )

    if asset_class in (AssetClass.BIST, AssetClass.GLOBAL_EQUITY):
        if regime.risk_sentiment == "risk_kacisi":
            delta -= 1
            counter_points.append(
                f"Genel piyasa risk iştahı zayıf (VIX {regime.vix.last_value:.1f} ile yüksek seviyede) — "
                "hisse senedi varlıkları genelde bu ortamda baskı altında kalır."
            )
        elif regime.risk_sentiment == "risk_istahi":
            reasons.append("Genel piyasa risk iştahı güçlü (VIX düşük seviyede) — hisse senedi varlıkları için destekleyici arka plan.")

        if asset_class == AssetClass.GLOBAL_EQUITY and regime.fed_funds:
            if regime.fed_funds.direction == "yukselis":
                delta -= 1
                counter_points.append(f"Fed faiz artırım eğiliminde ({regime.fed_funds.last_value:.2f}%) — global hisse değerlemeleri üzerinde baskı unsuru olabilir.")
            elif regime.fed_funds.direction == "dusus":
                delta += 1
                reasons.append(f"Fed faiz indirim eğiliminde ({regime.fed_funds.last_value:.2f}%) — global risk varlıkları için genelde destekleyici.")

    return delta


def compute_stance(session: Session, sig: TechnicalSignals, symbol: str, company_name: str, asset_class: str = AssetClass.BIST) -> StockStance:
    """RSI + trend + MACD + makro rejim kombinasyonundan kural tabanlı bir görünüm
    skoru üretir; ilgili haberleri de ekler. `reasons`/`counter_points` serbest
    metninde emir kipi ("al", "sat") hiçbir zaman kullanılmaz, yalnızca "eğilim/
    risk/gözlem" dili — ayrı ve yapılandırılmış `action_label` alanı ise (PLAN.md
    § 5.1.4) kullanıcının kendi tek-kullanıcı/local kararıyla üretilen AL/TUT/SAT
    özet rozetidir, bu metinlerden bağımsızdır."""
    related_news = _find_related_news(session, symbol, company_name)

    if sig.trend == "yetersiz_veri" or sig.last_close is None:
        return StockStance(
            symbol=sig.symbol,
            outlook="yetersiz_veri",
            outlook_label=_OUTLOOK_LABELS["yetersiz_veri"],
            action_label=_ACTION_LABELS["yetersiz_veri"],
            action_strength=_ACTION_STRENGTH.get("yetersiz_veri", "normal"),
            reasons=["Yeterli fiyat geçmişi yok — en az birkaç haftalık veri gerekir."],
            related_news=related_news,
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

    # Makro rejim bileşeni
    regime = compute_macro_regime(session)
    score += _apply_macro_context(regime, asset_class, reasons, counter_points)

    # Not: ilgili haberlerin varlığı skora katılmıyor — bir haberin yönü (olumlu/olumsuz)
    # LLM olmadan güvenilir çıkarılamaz. Haberler yalnızca related_news alanında,
    # "izlenmesi gereken güncel gelişme" olarak ayrıca sunulur (bkz. dönüş değeri).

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
        action_label=_ACTION_LABELS[outlook],
        action_strength=_ACTION_STRENGTH.get(outlook, "normal"),
        reasons=reasons,
        counter_points=counter_points,
        related_news=related_news,
    )
