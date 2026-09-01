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
from app.analysis.macro_regime import compute_macro_regime
from app.analysis.price_series import load_daily_prices
from app.analysis.scoring.features import compute_features
from app.analysis.scoring.scorers import ALL_SCORERS, get_scorer
from app.models import AssetClass, Instrument, NewsItem, Setting

# Görünüm motorunun hangi skorlama yöntemini kullanacağı — Ayarlar'dan seçilir
# (app/analysis/evaluation.py karşılaştırmasının kazananı). Kayıt yoksa varsayılan.
SETTING_STANCE_SCORER = "stance_scorer"
DEFAULT_STANCE_SCORER = "mean_reversion"


def get_active_scorer_name(session: Session) -> str:
    row = session.exec(select(Setting).where(Setting.key == SETTING_STANCE_SCORER)).first()
    if row and row.value in ALL_SCORERS:
        return row.value
    return DEFAULT_STANCE_SCORER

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


def compute_stance(
    session: Session,
    sig: TechnicalSignals,
    symbol: str,
    company_name: str,
    asset_class: str = AssetClass.BIST,
    scorer_name: str | None = None,
) -> StockStance:
    """Bir enstrüman için deterministik görünüm + AL/TUT/SAT rozeti.

    Skorlama, seçilebilir bir "scorer" motoruna devredilir (app/analysis/scoring).
    Varsayılan motor, walk-forward + k-fold değerlendirmesinin (evaluation.py)
    kazananıdır; Ayarlar'dan değiştirilebilir. `reasons`/`counter_points` serbest
    metninde emir kipi kullanılmaz; ayrı `action_label` alanı ise DISCLAIMER.md
    § 1.1 kapsamındaki tek-kullanıcı/local AL/TUT/SAT rozetidir.
    """
    related_news = _find_related_news(session, symbol, company_name)
    active_name = scorer_name or get_active_scorer_name(session)
    scorer = get_scorer(active_name) or get_scorer(DEFAULT_STANCE_SCORER)

    # Zengin özellik vektörü — günlük (daraltılmış) seriden. Enstrümanı bul:
    instrument = session.exec(select(Instrument).where(Instrument.symbol == symbol)).first()
    features = None
    if instrument is not None:
        df = load_daily_prices(session, instrument.id)
        if not df.empty:
            features = compute_features(df)

    if features is None or features.as_of_close is None or sig.last_close is None:
        return StockStance(
            symbol=sig.symbol,
            outlook="yetersiz_veri",
            outlook_label=_OUTLOOK_LABELS["yetersiz_veri"],
            action_label=_ACTION_LABELS["yetersiz_veri"],
            action_strength=_ACTION_STRENGTH.get("yetersiz_veri", "normal"),
            reasons=["Yeterli fiyat geçmişi yok — en az birkaç haftalık veri gerekir."],
            related_news=related_news,
        )

    # Haber yönü (kural tabanlı) — yalnızca news_aware motoru kullanır; diğerlerinde
    # bu alanların dolu olması sonucu değiştirmez.
    if active_name == "news_aware":
        from app.analysis.news_sentiment import aggregate_sentiment

        news_texts = [f"{n.title} {n.url}" for n in related_news]
        sent = aggregate_sentiment(news_texts)
        features.news_sentiment = sent.score
        features.news_label = sent.label

    regime = compute_macro_regime(session)
    res = scorer.score(features, regime, asset_class)

    reasons = list(res.reasons)
    counter_points = list(res.counter_points)

    # Volatilite/haber bağlamı — skoru değiştirmez, yalnızca gözlem
    if sig.atr_pct is not None and sig.atr_pct > 4 and not any("ATR" in c for c in counter_points):
        counter_points.append(
            f"Günlük volatilite (ATR) %{sig.atr_pct:.1f} ile yüksek — fiyat hareketleri sert olabilir."
        )
    if not reasons:
        reasons.append("Belirgin bir yönlü sinyal tespit edilmedi.")

    return StockStance(
        symbol=sig.symbol,
        outlook=res.outlook,
        outlook_label=_OUTLOOK_LABELS.get(res.outlook, res.outlook),
        action_label=res.action_label,
        action_strength=res.action_strength,
        reasons=reasons,
        counter_points=counter_points,
        related_news=related_news,
    )
