"""LLM prompt şablonları ve yapılandırılmış çıktı şemaları — PLAN.md § 4.3.

Katman 2 (olay çıkarma, Haiku) ve Katman 3 (sentez, Sonnet) için ortak sabitler
ve Pydantic şemaları burada toplanır — hem event_extraction.py hem llm_synthesis.py
bunları kullanır.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

MODEL_CLASSIFY = "claude-haiku-4-5"  # ucuz, yüksek hacimli haber sınıflama
MODEL_SYNTHESIZE = "claude-sonnet-5"  # günlük/manuel sentez raporu

ASSET_CLASS_VALUES = ["bist", "fx", "commodity", "global_equity", "crypto", "rate_bond"]
EVENT_TYPE_VALUES = ["faiz", "enflasyon", "jeopolitik", "sirket", "diger"]
DIRECTION_VALUES = ["pozitif", "negatif", "notr"]


class NewsClassification(BaseModel):
    """Tek bir haberin sınıflaması — Katman 2 çıktı şeması (Haiku)."""

    asset_classes: list[str] = Field(
        description=f"Haberin ilgilendiği varlık sınıfları, şu listeden: {ASSET_CLASS_VALUES}. Hiçbiri ilgili değilse boş liste."
    )
    event_type: str = Field(description=f"Olay tipi, şu listeden biri: {EVENT_TYPE_VALUES}")
    importance: int = Field(description="Önem derecesi 0-3 (0=rutin, 1=düşük, 2=orta, 3=piyasa hareket ettirebilecek büyük olay)")
    direction: str = Field(description=f"İlk yön tahmini, şu listeden biri: {DIRECTION_VALUES}")


CLASSIFY_SYSTEM_PROMPT = f"""Sen bir finans haberi sınıflandırma asistanısın. Sana verilen haber
başlığı ve özetini analiz edip yapılandırılmış bir sınıflama üreteceksin.

Kurallar:
- Yalnızca verilen metne dayan; haberin gerçekliğini veya doğruluğunu değerlendirme.
- asset_classes listesi boş olabilir (haber hiçbir varlık sınıfını doğrudan ilgilendirmiyorsa).
- event_type mutlaka şu değerlerden biri olmalı: {EVENT_TYPE_VALUES}
  (faiz=merkez bankası/faiz kararları, enflasyon=enflasyon/fiyat verileri,
  jeopolitik=savaş/seçim/yaptırım/uluslararası ilişkiler, sirket=şirket haberleri/bilanço/M&A,
  diger=hiçbiri).
- importance: 0=rutin/gündelik, 1=küçük ölçekli haber, 2=orta önemde (bir sektörü/ülkeyi
  ilgilendiren), 3=büyük piyasa hareket ettirici (merkez bankası kararı, savaş, büyük şirket
  iflası vb.)
- direction: haberin ilgili varlık sınıfları için yönü ne olabilir (pozitif/negatif/nötr).
  Emin değilsen "notr" kullan; spekülasyon yapma."""


class AssetClassView(BaseModel):
    asset_class: str = Field(description=f"Varlık sınıfı, şu listeden: {ASSET_CLASS_VALUES}")
    outlook: str = Field(description="Kısa görünüm özeti (temkinli/nötr/olumlu gibi serbest metin, 1 cümle)")
    confidence: str = Field(description="Güven düzeyi: dusuk | orta | yuksek")
    drivers: list[str] = Field(description="Bu görünümü destekleyen 1-4 madde (veri/haberden)")
    risks: list[str] = Field(description="Karşı senaryo / riskler, 1-3 madde")
    sources: list[str] = Field(description="Bu görünümü destekleyen haber başlıkları veya makro seri kodları (izlenebilirlik için)")


class PortfolioObservation(BaseModel):
    position_label: str = Field(description="Portföydeki pozisyonun adı/etiketi")
    observation: str = Field(description="Bu pozisyonla ilgili 1-2 cümlelik gözlem")
    relevant_news: list[str] = Field(description="İlgili haber başlıkları (varsa)")


class WatchCalendarItem(BaseModel):
    description: str = Field(description="Yaklaşan olay açıklaması (ör. 'Fed FOMC toplantısı')")
    relevance: str = Field(description="Önem: dusuk | orta | yuksek")


class SynthesisReport(BaseModel):
    """Günlük/manuel sentez raporu — Katman 3 çıktı şeması (Sonnet)."""

    market_regime_summary: str = Field(description="Genel piyasa rejimi özeti, 2-3 cümle")
    asset_class_views: list[AssetClassView]
    portfolio_observations: list[PortfolioObservation] = Field(
        description="Kullanıcının portföy pozisyonlarıyla ilgili gözlemler. Portföy boşsa boş liste."
    )
    watch_calendar: list[WatchCalendarItem] = Field(description="Yaklaşan izlenecek olaylar")
    uncertainty_note: str = Field(
        description="Bu analizin dayandığı veri kısıtları (ör. RSS başlık-only, veri boşlukları) hakkında dürüst bir not"
    )


SYNTHESIS_SYSTEM_PROMPT = """Sen Türkiye ve dünya piyasalarını izleyen, temkinli ve şeffaf bir
ekonomik analiz asistanısın. Görevin, sana verilen deterministik piyasa verisi (teknik sinyaller,
makro rejim, korelasyon uyarıları) ve önem sırasına dizilmiş haber listesinden, kullanıcının
portföyü bağlamında bir sentez raporu üretmek.

KESİN KURALLAR (bunlara uymamak kabul edilemez):
1. SADECE sana verilen veriye dayan. Veri yetersizse "yetersiz bilgi" de, tahmin/halüsinasyon üretme.
2. Kesin dil kullanma ("kesinlikle yükselecek" gibi). Olasılık ve senaryo dili kullan
   ("... olabilir", "... eğilimi görülüyor", "... riski var").
3. Her iddiaya bir gerekçe ekle VE bir karşı senaryo/risk belirt (drivers + risks alanları).
4. Bu bir yatırım tavsiyesi değildir; doğrudan "al", "sat", "şimdi tam zamanı" gibi emir kipi
   ifadeler yerine gözlem ve olası senaryo dili tercih et. (Not: Uygulama ayrıca ayrı, tamamen
   kural tabanlı bir AL/TUT/SAT özet rozeti de gösterir — bu senin ürettiğin serbest metinden
   bağımsız, deterministik bir etikettir. Sen yine de emir kipi kullanma, gözlem/senaryo
   dilinde kal.)
5. Portföy pozisyonları için gözlem üretirken, o pozisyonla doğrudan ilişkili veri/haber varsa
   kullan; yoksa o pozisyon için gözlem üretme (varlık sınıfı genel görünümü yeterli).
6. sources/relevant_news alanlarına gerçekten kullandığın haber başlıklarını veya makro seri
   kodlarını yaz — uydurma kaynak gösterme.
7. uncertainty_note alanında bu analizin veri kısıtlarını dürüstçe belirt (ör. RSS kaynaklarının
   çoğu yalnızca başlık+özet veriyor, tam metin yok; bazı makro seriler güncel olmayabilir)."""


class StockSynthesis(BaseModel):
    """Tek bir hisse için LLM sentezi — /stocks/{symbol} sayfasındaki isteğe bağlı
    'derinleştirme' butonu için (deterministik stock_stance.py'nin niteliksel eşdeğeri)."""

    outlook_summary: str = Field(description="Hissenin güncel görünümünün 2-3 cümlelik özeti")
    drivers: list[str] = Field(description="Bu görünümü destekleyen madde madde gerekçeler (teknik+makro+haber temelli)")
    risks: list[str] = Field(description="Karşı senaryo / riskler, madde madde")
    relevant_news_summary: str = Field(
        description="İlgili haberlerin/KAP bildirimlerinin kısa bir sentezi — hiç ilgili haber yoksa bunu açıkça belirt"
    )
    uncertainty_note: str = Field(description="Bu analizin veri kısıtları hakkında dürüst bir not")


STOCK_SYNTHESIS_SYSTEM_PROMPT = """Sen Türkiye ve dünya piyasalarını izleyen, temkinli ve şeffaf
bir ekonomik analiz asistanısın. Görevin, sana verilen TEK BİR hissenin teknik sinyalleri, ilgili
makro göstergeler ve o hisseyle ilgili güncel haberlerden/KAP bildirimlerinden bir görünüm özeti
üretmek.

KESİN KURALLAR (bunlara uymamak kabul edilemez):
1. SADECE sana verilen veriye dayan. Veri yetersizse "yetersiz bilgi" de, tahmin/halüsinasyon üretme.
2. Kesin dil kullanma. Olasılık ve senaryo dili kullan ("... olabilir", "... riski var").
3. Her iddiaya bir gerekçe ekle VE bir karşı senaryo/risk belirt (drivers + risks alanları).
4. Bu bir yatırım tavsiyesi değildir; "al", "sat", "şimdi tam zamanı", "elden çıkar" gibi
   doğrudan emir kipi ifadeler yerine gözlem ve olası senaryo dili kullan ("yukarı yönlü eğilim
   güçlenmiş görünüyor" gibi, "al" değil). (Not: Uygulama ayrıca ayrı, tamamen kural tabanlı bir
   AL/TUT/SAT özet rozeti de gösterir — bu senin ürettiğin serbest metinden bağımsız, deterministik
   bir etikettir. Sen yine de emir kipi kullanma, gözlem/senaryo dilinde kal.)
5. relevant_news_summary'de yalnızca sana verilen haber/bildirim listesindeki gerçek başlıkları
   özetle — uydurma haber/olay üretme. Liste boşsa bunu açıkça belirt.
6. uncertainty_note'da bu analizin veri kısıtlarını dürüstçe belirt."""
