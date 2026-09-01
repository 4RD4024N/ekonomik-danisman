"""Kural tabanlı haber/KAP yön (duygu) çıkarımı — Türkçe finans sözlüğü.

LLM YOK: bir haber başlığındaki/özetindeki olumlu ve olumsuz terimleri sayıp
net bir yön (-1..+1) üretir. KAP bildirimleri için ayrıca bildirim tipine göre
(temettü, geri alım, pay satışı, dava, iflas...) sabit bir ağırlık uygular.

Bu, event_extraction.py'nin (Haiku) çok daha basit/ücretsiz bir alternatifidir.
Amacı hisse görünüm skoruna küçük bir haber bileşeni katmaktır (bkz. scoring/
scorers.py NewsAwareScorer). Doğruluğu evaluation.py ile ayrıca ölçülür.

Yaklaşım bilinçli olarak muhafazakâr: belirgin sinyal yoksa 0 döner
(spekülasyon yapmaz), tek bir zayıf terim sinyali yön üretmez.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Terim -> ağırlık. Kök hâlleri; kelime sınırıyla eşleşir (Türkçe ekler tolere edilir).
_POSITIVE = {
    "rekor": 1.0,
    "zirve": 0.8,
    "güçlü büyüme": 1.0,
    "büyüme": 0.4,
    "kâr artışı": 1.0,
    "net kâr": 0.5,
    "kârını artırdı": 1.0,
    "beklenti üzeri": 1.0,
    "beklentiyi aştı": 1.0,
    "tahminleri aştı": 1.0,
    "temettü": 0.7,
    "kâr payı": 0.7,
    "geri alım": 0.8,
    "hisse geri alım": 1.0,
    "yatırım kararı": 0.5,
    "yeni sözleşme": 0.8,
    "ihale kazan": 1.0,
    "sözleşme imzala": 0.7,
    "kapasite artış": 0.6,
    "satın alma": 0.4,
    "birleşme": 0.3,
    "olumlu": 0.5,
    "yükseliş": 0.5,
    "prim yaptı": 0.7,
    "hedef fiyat yüksel": 0.9,
    "tavan": 0.6,
    "teşvik belgesi": 0.6,
    "ihracat artış": 0.6,
    "kredi notu yüksel": 0.9,
    "anlaşma sağla": 0.6,
}

_NEGATIVE = {
    "zarar": -0.9,
    "net zarar": -1.0,
    "zarara geçti": -1.0,
    "kâr düşüşü": -0.9,
    "beklenti altı": -1.0,
    "beklentiyi karşılamadı": -1.0,
    "tahminlerin altında": -1.0,
    "dava": -0.6,
    "soruşturma": -0.8,
    "ceza": -0.7,
    "para cezası": -0.8,
    "iflas": -1.5,
    "konkordato": -1.5,
    "temerrüt": -1.2,
    "pay satış": -0.5,
    "hisse satış": -0.5,
    "bedelli sermaye artırım": -0.6,
    "zarar açıkla": -1.0,
    "üretim durdur": -1.0,
    "fabrika yangın": -1.2,
    "grev": -0.7,
    "olumsuz": -0.5,
    "düşüş": -0.4,
    "taban": -0.6,
    "kredi notu düşür": -1.0,
    "hedef fiyat düşür": -0.9,
    "istifa": -0.4,
    "yaptırım": -0.7,
    "el konuldu": -1.3,
    "kayyum": -1.3,
    "sözleşme fesih": -0.9,
    "ihale iptal": -0.8,
    "gümrük vergisi": -0.5,
    "resesyon": -0.6,
}

# KAP bildirim başlığında geçen kalıplara göre sabit yön (borsapy .news title'ları).
_KAP_PATTERNS = [
    (r"kar\s*pay[ıi]\s*da[ğg][ıi]t", 0.7),
    (r"temett[üu]", 0.7),
    (r"geri\s*al[ıi]m", 0.8),
    (r"pay\s*geri\s*al", 0.9),
    (r"yat[ıi]r[ıi]m\s*te[şs]vik", 0.6),
    (r"ihale.*kazan|kazan.*ihale", 0.9),
    (r"s[öo]zle[şs]me.*imzalan", 0.6),
    (r"birle[şs]me|devral", 0.3),
    (r"bedelli\s*sermaye", -0.6),
    (r"zarar", -0.8),
    (r"dava\s*a[çc][ıi]l|dava\s*edil", -0.6),
    (r"konkordato|iflas", -1.4),
    (r"[üu]retim.*durdur", -1.0),
    (r"pay\s*sat[ıi][şs]|hisse\s*sat[ıi][şs]", -0.5),
    (r"kayyum|el\s*konul", -1.3),
]


@dataclass(slots=True)
class NewsSentiment:
    score: float               # -1..+1 (sınırlanır)
    matched_positive: list[str]
    matched_negative: list[str]
    item_count: int
    label: str                 # "olumlu" | "olumsuz" | "notr" | "veri_yok"


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def score_text(text: str) -> tuple[float, list[str], list[str]]:
    t = _norm(text)
    pos_hits: list[str] = []
    neg_hits: list[str] = []
    raw = 0.0
    for term, w in _POSITIVE.items():
        if term in t:
            raw += w
            pos_hits.append(term)
    for term, w in _NEGATIVE.items():
        if term in t:
            raw += w
            neg_hits.append(term)
    return raw, pos_hits, neg_hits


def score_kap_title(title: str) -> float:
    t = _norm(title)
    total = 0.0
    for pattern, w in _KAP_PATTERNS:
        if re.search(pattern, t):
            total += w
    return total


def aggregate_sentiment(
    news_texts: list[str],
    kap_titles: list[str] | None = None,
    *,
    recency_decay: float = 0.85,
) -> NewsSentiment:
    """Birden çok haber/KAP başlığından tek bir yön skoru üretir.

    En yeni haber en yüksek ağırlığı alır (recency_decay^i). Skor tanh ile
    (-1,1)'e sıkıştırılır. Hiç eşleşme yoksa (score≈0) label='notr',
    hiç girdi yoksa 'veri_yok'.
    """
    kap_titles = kap_titles or []
    if not news_texts and not kap_titles:
        return NewsSentiment(0.0, [], [], 0, "veri_yok")

    total = 0.0
    weight_sum = 0.0
    all_pos: list[str] = []
    all_neg: list[str] = []

    for i, txt in enumerate(news_texts):
        w = recency_decay**i
        raw, p, n = score_text(txt)
        total += raw * w
        weight_sum += w
        all_pos.extend(p)
        all_neg.extend(n)

    for i, title in enumerate(kap_titles):
        w = (recency_decay**i) * 0.8  # KAP başlıkları biraz daha düşük ağırlık (kısa metin)
        total += score_kap_title(title) * w
        weight_sum += w

    import math

    norm_raw = total / weight_sum if weight_sum else 0.0
    score = math.tanh(norm_raw / 1.5)

    if abs(score) < 0.12:
        label = "notr"
    elif score > 0:
        label = "olumlu"
    else:
        label = "olumsuz"

    return NewsSentiment(
        score=round(score, 3),
        matched_positive=sorted(set(all_pos)),
        matched_negative=sorted(set(all_neg)),
        item_count=len(news_texts) + len(kap_titles),
        label=label,
    )
