"""Portföy aksiyon planı — "hangi hisse ile ne yapmalıyım?" sorusuna net,
okunabilir bir cevap üreten deterministik katman.

Bu modül YENİ bir sinyal motoru DEĞİLDİR — mevcut `stock_stance.compute_stance`
(teknik göstergeler + makro rejim) çıktısını alıp:

  1. Portföydeki her pozisyon için: AL/TUT/SAT rozeti + tek cümlelik sade bir
     "ne yapmalı" ifadesi + gerekçeler + karşı senaryo + (varsa) ilgili haber.
  2. İzleme listesinde olup portföyde OLMAYAN hisseler için: aynı motorla bir
     "alım adayı" skoru — AL çıkanlar öne çıkarılır, TUT/SAT olanlar da şeffaflık
     için listelenir.

PLAN.md § 5.1.4 + DISCLAIMER.md § 1.1: AL/TUT/SAT etiketi, kural tabanlı
göstergelerin deterministik bir özetidir; kişiye özel yatırım tavsiyesi değildir.
Bu modül o etikete yalnızca daha anlaşılır bir sunum katmanı ekler — yeni bir
"kesinlik" iddiası getirmez. Serbest metin ("ne yapmalı" cümlesi) DISCLAIMER § 1.1
kapsamındaki tek-kullanıcı/local kişisel kullanım istisnasına dayanır ve emir kipini
yalnızca yapılandırılmış rozetle tutarlı, kısa bir yönlendirme olarak kullanır.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import structlog
from sqlmodel import Session, select

from app.analysis.indicators import compute_signals
from app.analysis.stock_stance import StockStance, compute_stance
from app.models import AssetClass, Instrument, PortfolioPosition

log = structlog.get_logger()

# Alım adayı taraması yalnızca bu sınıflar için anlamlı (stock_stance motoru
# hisse/endeks odaklı; döviz/emtia/kripto için teknik+makro sinyali farklı yorumlanır).
_ADVICE_ASSET_CLASSES = {AssetClass.BIST, AssetClass.GLOBAL_EQUITY}

# outlook -> pozisyon sahibi için sade "ne yapmalı" cümlesi (elde tutan biri için).
_HOLD_ACTION_TEXT = {
    "guclu_yukari": "Teknik ve makro tablo birlikte güçlü yukarı yönde — pozisyonu korumak, hatta ortalama maliyeti bozmadan kademeli eklemek için elverişli bir zemin.",
    "yukari": "Yukarı yönlü eğilim sürüyor — pozisyonu tutmak makul; yeni alım için geri çekilmeleri beklemek daha ölçülü olur.",
    "notr": "Sinyaller karışık — acele bir hamle gerektirmiyor. Pozisyonu tutup net bir yön (trend/RSI/haber) belirene kadar beklemek uygun.",
    "asagi": "Aşağı yönlü baskı var — yeni alım için erken. Mevcut pozisyonu gözden geçirip zarar-kes seviyesi belirlemek, ya da ağırlığını azaltmayı değerlendirmek mantıklı.",
    "guclu_asagi": "Teknik ve makro tablo birlikte zayıf — pozisyon ağırlığını azaltmak veya zarar-kes disiplinini sıkılaştırmak öne çıkan seçenek. Yeni alım için uygun değil.",
    "yetersiz_veri": "Yeterli fiyat geçmişi yok — bir yön çıkarmak için birkaç haftalık veri birikmesini beklemek gerekiyor.",
}

# outlook -> alım adayı (henüz elde tutmayan biri) için sade "ne yapmalı" cümlesi.
_BUY_ACTION_TEXT = {
    "guclu_yukari": "Güçlü alım adayı — teknik ve makro sinyaller birlikte olumlu. Girişte tek seferde değil kademeli almak riski dağıtır.",
    "yukari": "Alım için değerlendirilebilir — eğilim olumlu ama güçlü değil. Bir geri çekilmede giriş daha iyi bir maliyet sağlayabilir.",
    "notr": "Şimdilik izle — net bir alım sinyali yok. Trend veya RSI belirgin şekilde dönerse yeniden bak.",
    "asagi": "Alım için uygun değil — düşen bir bıçağı yakalama riski. Dip teyidi (trend dönüşü + RSI toparlanması) beklemek daha güvenli.",
    "guclu_asagi": "Uzak dur — teknik ve makro tablo birlikte zayıf. Bu seviyede alım yüksek risk taşır.",
    "yetersiz_veri": "Değerlendirilemiyor — yeterli fiyat geçmişi yok.",
}


@dataclass(slots=True)
class HoldingAdvice:
    """Portföydeki tek bir pozisyon için aksiyon planı satırı."""

    position_id: int
    instrument_id: int | None
    symbol: str | None
    label: str
    asset_class: str
    quantity: float
    avg_cost: float
    last_price: float | None
    pnl_pct: float | None
    # Deterministik görünüm (stock_stance):
    action_label: str  # AL | TUT | SAT
    action_strength: str  # guclu | normal
    outlook: str
    outlook_label: str
    headline: str  # tek cümlelik sade "ne yapmalı"
    reasons: list[str] = field(default_factory=list)
    counter_points: list[str] = field(default_factory=list)
    related_news: list[dict] = field(default_factory=list)
    note: str = ""  # kapsam dışı / veri yok gibi durumlar için açıklama


@dataclass(slots=True)
class BuyCandidate:
    """İzleme listesinde olup portföyde olmayan bir hisse için alım adayı satırı."""

    instrument_id: int
    symbol: str
    label: str
    asset_class: str
    last_price: float | None
    action_label: str  # AL | TUT | SAT
    action_strength: str
    outlook: str
    outlook_label: str
    headline: str
    reasons: list[str] = field(default_factory=list)
    counter_points: list[str] = field(default_factory=list)
    rank_score: int = 0  # sıralama için (AL=güçlü > AL > TUT > ...)


@dataclass(slots=True)
class PortfolioAdvice:
    generated_note: str
    holdings: list[HoldingAdvice] = field(default_factory=list)
    buy_candidates: list[BuyCandidate] = field(default_factory=list)
    summary: str = ""


# outlook -> sıralama skoru (yüksek = daha güçlü alım sinyali)
_RANK = {
    "guclu_yukari": 5,
    "yukari": 4,
    "notr": 3,
    "yetersiz_veri": 2,
    "asagi": 1,
    "guclu_asagi": 0,
}


def _latest_close(session: Session, instrument_id: int) -> float | None:
    from app.models import Price

    row = session.exec(
        select(Price)
        .where(Price.instrument_id == instrument_id)
        .order_by(Price.date.desc(), Price.id.desc())
        .limit(1)
    ).first()
    return row.close if row else None


def _stance_for(session: Session, instrument: Instrument) -> StockStance | None:
    try:
        sig = compute_signals(session, instrument)
        return compute_stance(session, sig, instrument.symbol, instrument.name, instrument.asset_class)
    except Exception:  # noqa: BLE001 — aksiyon planı bir yan gösterimdir, çökmesin
        log.warning("portfolio_advice.stance_failed", symbol=instrument.symbol, exc_info=True)
        return None


def _news_to_dicts(stance: StockStance) -> list[dict]:
    return [
        {"title": n.title, "source": n.source, "url": n.url, "published_at": n.published_at}
        for n in stance.related_news[:3]
    ]


def build_portfolio_advice(session: Session) -> PortfolioAdvice:
    """Portföydeki her pozisyon için aksiyon planı + izleme listesinden alım adayları üretir."""
    positions = session.exec(select(PortfolioPosition).where(PortfolioPosition.quantity > 0)).all()
    held_instrument_ids = {p.instrument_id for p in positions if p.instrument_id is not None}

    holdings: list[HoldingAdvice] = []
    for pos in positions:
        instrument = session.get(Instrument, pos.instrument_id) if pos.instrument_id is not None else None
        last_price = _latest_close(session, pos.instrument_id) if pos.instrument_id is not None else None
        pnl_pct = None
        if last_price is not None and pos.avg_cost:
            pnl_pct = round((last_price - pos.avg_cost) / pos.avg_cost * 100, 2)

        base = dict(
            position_id=pos.id,
            instrument_id=pos.instrument_id,
            symbol=instrument.symbol if instrument else None,
            label=instrument.name if instrument else (pos.manual_label or "İsimsiz pozisyon"),
            asset_class=pos.asset_class,
            quantity=pos.quantity,
            avg_cost=pos.avg_cost,
            last_price=last_price,
            pnl_pct=pnl_pct,
        )

        if instrument is None or instrument.asset_class not in _ADVICE_ASSET_CLASSES:
            holdings.append(
                HoldingAdvice(
                    **base,
                    action_label="TUT",
                    action_strength="normal",
                    outlook="yetersiz_veri",
                    outlook_label="Kapsam dışı",
                    headline="Bu varlık sınıfı için kural tabanlı teknik+makro görünüm üretilmiyor — "
                    "değerlendirmeyi kendi takibinize bırakın.",
                    note="stock_stance motoru hisse/endeks odaklıdır; döviz, emtia, kripto, fon ve "
                    "serbest-isim pozisyonlar için AL/TUT/SAT üretilmez.",
                )
            )
            continue

        stance = _stance_for(session, instrument)
        if stance is None:
            holdings.append(
                HoldingAdvice(
                    **base,
                    action_label="TUT",
                    action_strength="normal",
                    outlook="yetersiz_veri",
                    outlook_label="Görünüm hesaplanamadı",
                    headline="Teknik görünüm şu an hesaplanamıyor (veri eksik olabilir) — "
                    "Panelden 'Şimdi Veri Çek' ile güncelleyin.",
                )
            )
            continue

        holdings.append(
            HoldingAdvice(
                **base,
                action_label=stance.action_label,
                action_strength=stance.action_strength,
                outlook=stance.outlook,
                outlook_label=stance.outlook_label,
                headline=_HOLD_ACTION_TEXT.get(stance.outlook, stance.outlook_label),
                reasons=stance.reasons[:4],
                counter_points=stance.counter_points[:3],
                related_news=_news_to_dicts(stance),
            )
        )

    # --- Alım adayları: izlenen ama portföyde olmayan BIST/global hisseler ---
    watched = session.exec(
        select(Instrument).where(Instrument.active == True)  # noqa: E712
    ).all()
    candidates: list[BuyCandidate] = []
    for inst in watched:
        if inst.id in held_instrument_ids:
            continue
        if inst.asset_class not in _ADVICE_ASSET_CLASSES:
            continue
        stance = _stance_for(session, inst)
        if stance is None or stance.outlook == "yetersiz_veri":
            continue
        candidates.append(
            BuyCandidate(
                instrument_id=inst.id,
                symbol=inst.symbol,
                label=inst.name,
                asset_class=inst.asset_class,
                last_price=_latest_close(session, inst.id),
                action_label=stance.action_label,
                action_strength=stance.action_strength,
                outlook=stance.outlook,
                outlook_label=stance.outlook_label,
                headline=_BUY_ACTION_TEXT.get(stance.outlook, stance.outlook_label),
                reasons=stance.reasons[:4],
                counter_points=stance.counter_points[:3],
                rank_score=_RANK.get(stance.outlook, 0),
            )
        )
    candidates.sort(key=lambda c: (c.rank_score, c.action_strength == "guclu"), reverse=True)

    return PortfolioAdvice(
        generated_note=(
            "Aşağıdaki AL/TUT/SAT değerlendirmeleri, hisse detay sayfasındaki ile aynı kural "
            "tabanlı motordan (RSI + trend + MACD + güncel faiz/risk iştahı) gelir. Kesinlik "
            "iddiası taşımaz, kişiye özel yatırım tavsiyesi değildir (bkz. Sorumluluk Reddi)."
        ),
        holdings=holdings,
        buy_candidates=candidates,
        summary=_build_summary(holdings, candidates),
    )


def _build_summary(holdings: list[HoldingAdvice], candidates: list[BuyCandidate]) -> str:
    """Tek paragraflık, en can alıcı noktaları içeren özet."""
    sat = [h.label for h in holdings if h.action_label == "SAT"]
    al = [h.label for h in holdings if h.action_label == "AL"]
    strong_buys = [c.label for c in candidates if c.outlook == "guclu_yukari"]
    parts: list[str] = []
    if sat:
        parts.append(f"Portföyde gözden geçirilmesi önerilen (SAT eğilimli): {', '.join(sat)}.")
    if al:
        parts.append(f"Görünümü güçlü, tutmaya/eklemeye elverişli pozisyonlar: {', '.join(al)}.")
    if not sat and not al:
        parts.append("Portföydeki hisselerde belirgin bir aksiyon sinyali yok — çoğunlukla 'tut ve izle'.")
    if strong_buys:
        parts.append(f"İzleme listesinden öne çıkan alım adayları: {', '.join(strong_buys[:5])}.")
    elif candidates and candidates[0].action_label == "AL":
        parts.append(f"İzleme listesinde değerlendirilebilecek en güçlü aday: {candidates[0].label}.")
    else:
        parts.append("İzleme listesinde şu an güçlü bir alım adayı öne çıkmıyor.")
    return " ".join(parts)
