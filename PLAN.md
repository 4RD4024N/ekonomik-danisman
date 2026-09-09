# Ekonomik Danışman Sistemi — Proje Planı

> **Durum:** Planlama (v1)
> **Tarih:** 2026-08-31
> **Hazırlayan:** Claude Code (planlama modeli: Opus)

---

## ⚠️ YASAL UYARI (Disclaimer)

**Bu yazılım yatırım tavsiyesi değildir.** Üretilen tüm çıktılar (analizler, sinyaller,
"tavsiye" olarak sunulan metinler dahil) yalnızca bilgilendirme ve kişisel araştırma
amaçlıdır. Sermaye Piyasası Kurulu (SPK) mevzuatı anlamında **yatırım danışmanlığı
faaliyeti teşkil etmez**. Yatırım danışmanlığı; yetkili kuruluşlar ile müşteri arasında
imzalanacak sözleşme çerçevesinde, kişilerin risk ve getiri tercihleri dikkate alınarak
verilir. Burada üretilen genel nitelikli değerlendirmeler yalnızca yazılımı çalıştıran
kişinin kendi kullanımı içindir; kâr garantisi vermez, geçmiş performans gelecek
performansın göstergesi değildir. Kullanıcı, tüm yatırım kararlarının ve sonuçlarının
sorumluluğunun kendisine ait olduğunu kabul eder.

Bu uyarı: (a) uygulama ilk açılışında modal olarak gösterilecek ve onay kutusu ile
kabul ettirilecek, (b) her rapor/analiz çıktısının başında ve sonunda yer alacak,
(c) `README.md`, `LICENSE` yanındaki `DISCLAIMER.md` dosyasında tam metin olarak
bulunacaktır. Uygulama tek kullanıcılık ve localde çalıştığı için üçüncü kişilere
dağıtım / erişim amaçlanmamıştır (bu da hukuki riski düşürür).

---

## 1. Amaç ve Kapsam

### 1.1 Ne yapacak?
Türkiye ve dünya gündemini (ekonomik + sosyolojik/jeopolitik haberler) ve piyasa
verilerini toplayıp, kullanıcının portföyü bağlamında **kişiselleştirilmiş, gerekçeli
piyasa değerlendirmesi** üreten, localde çalışan bir web uygulaması.

### 1.2 Kapsanan varlık sınıfları
| Sınıf | Örnek enstrümanlar | Öncelik |
|---|---|---|
| BIST / Türk hisseleri | XU100, XU030, tekil hisseler (ör. THYAO, ASELS) | Yüksek |
| Döviz | USD/TRY, EUR/TRY, DXY, EUR/USD | Yüksek |
| Kıymetli maden & emtia | Ons altın (XAU), gram altın, Brent petrol, doğalgaz, gümüş | Yüksek |
| ABD / Global hisse & endeks | S&P 500, Nasdaq 100, Dow, DAX, mega-cap teknoloji (AAPL, MSFT, NVDA...) | Yüksek |
| Kripto | BTC, ETH + seçili majör altcoinler | Orta |
| Faiz & tahvil | TCMB politika faizi, Fed funds rate, ECB, TR 2Y/10Y tahvil, US 10Y | Yüksek |

### 1.3 Haber/olay kapsamı
- **Merkez bankası kararları:** Fed, ECB, TCMB, BoE, BoJ — faiz kararları, tutanaklar, üye konuşmaları
- **Makro veri:** enflasyon (TÜFE/ÜFE, CPI/PCE), işsizlik, PMI, büyüme, cari denge, bütçe
- **Büyük şirket hareketleri:** bilanço açıklamaları, büyük M&A, CEO değişimi, hisse geri alımı, temettü, regülasyon/ceza
- **Jeopolitik & sosyolojik:** savaş/çatışma, seçim, yaptırım, ticaret anlaşmazlıkları, enerji krizi, doğal afet, salgın, büyük sosyal hareketler — piyasaya etkisi olabilecek her şey
- **Türkiye özel gündem:** ekonomi yönetimi açıklamaları, KKM/kur politikası, vergi düzenlemeleri, jeopolitik konum

---

## 2. Mimari Genel Bakış

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (tarayıcı)                        │
│   Dashboard · Portföy · Haber akışı · Analiz raporu · Ayarlar    │
│              (HTML + Vanilla JS/Alpine.js + Chart.js)             │
└────────────────────────────┬────────────────────────────────────┘
                             │ REST / SSE (localhost)
┌────────────────────────────┴────────────────────────────────────┐
│                     BACKEND — FastAPI (Python)                    │
│                                                                  │
│  ┌────────────┐  ┌──────────────┐  ┌───────────────────────┐   │
│  │  API Layer │  │  Scheduler   │  │   Analysis Engine     │   │
│  │  (routes)  │  │ (APScheduler)│  │  (bkz. Bölüm 5)       │   │
│  └─────┬──────┘  └──────┬───────┘  └──────────┬────────────┘   │
│        │                │                     │                 │
│  ┌─────┴────────────────┴─────────────────────┴────────────┐   │
│  │                  Data Ingestion Layer                     │   │
│  │  ┌─────────┐ ┌──────────┐ ┌─────────┐ ┌──────────────┐  │   │
│  │  │ Market  │ │  News    │ │ Macro   │ │  Sentiment/   │  │   │
│  │  │ data    │ │  (RSS +  │ │ (EVDS,  │ │  Event        │  │   │
│  │  │(yfinance│ │  API)    │ │  FRED)  │ │  extraction   │  │   │
│  │  │ etc.)   │ │          │ │         │ │               │  │   │
│  │  └─────────┘ └──────────┘ └─────────┘ └──────────────┘  │   │
│  └──────────────────────────┬───────────────────────────────┘   │
│                             │                                    │
│  ┌──────────────────────────┴───────────────────────────────┐   │
│  │        Storage — SQLite (+ SQLModel/SQLAlchemy)           │   │
│  │  prices · news · events · macro_series · portfolio ·      │   │
│  │  analyses · settings · api_usage                          │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
```

### 2.1 Neden bu mimari?
- **Tek kullanıcı, local:** ağır altyapı (Docker cluster, Postgres, Redis) gereksiz. SQLite fazlasıyla yeterli.
- **FastAPI:** async I/O (çok sayıda RSS/API çağrısı paralel), otomatik OpenAPI dokümantasyonu, Pydantic ile veri doğrulama.
- **Basit frontend:** build adımı yok, bir `python -m app` ile her şey ayağa kalkar. Chart.js grafik için yeterli.
- **Modülerlik:** Data ingestion / analysis / API katmanları ayrık — bir kaynak bozulursa sistem çalışmaya devam eder (graceful degradation).

---

## 3. Veri Kaynakları — Değerlendirme (Bölüm 3, karar bekliyor)

Kullanıcı tercihi: *"Karar planlama aşamasında verilsin — ücretsiz vs ücretli karşılaştırılsın."*

### 3.1 Piyasa verisi (fiyat, hacim, teknik)

| Kaynak | Kapsam | Maliyet | Limit / Not | Öneri |
|---|---|---|---|---|
| **yfinance** (Yahoo Finance, resmi olmayan) | Global hisse, endeks, döviz, emtia, kripto, ABD tahvil getirileri | Ücretsiz | Rate limit belirsiz, ara sıra bozulur; ticari kullanımda gri alan ama kişisel kullanım OK | ✅ Birincil |
| **Stooq** (stooq.com CSV) | Endeks, döviz, emtia, bazı hisseler; günlük veri | Ücretsiz | yfinance yedeği olarak iyi | ✅ Yedek |
| **TCMB EVDS** (evds3.tcmb.gov.tr) | USD/TRY, EUR/TRY resmi kurları, faiz, TÜFE, tüm TR makro | Ücretsiz | Günlük/aylık güncelleme; intraday yok. Kalıcı API-anahtarı sistemi hâlâ çalışıyor ama 2026 yenilemesiyle URL formatı değişti (bkz. § 3.1.1) | ✅ TR-özel makro (politika faizi, TÜFE) için birincil |
| **FRED** (St. Louis Fed) | ABD & global makro: Fed funds, CPI, işsizlik, DGS10, VIX | Ücretsiz (API key) | Çok güvenilir, tarihsel derinlik | ✅ Global makro için birincil |
| **Borsa İstanbul / borsapy, isyatirimhisse** | BIST endeks & hisse, TL bazlı | Ücretsiz (kütüphane) | Topluluk kütüphaneleri; kırılganlık riski | ✅ BIST için birincil, yfinance (`.IS` sonekiyle) yedek |
| **CoinGecko** | Kripto fiyat, hacim, market cap | Ücretsiz tier (~30 çağrı/dk) | API key opsiyonel | ✅ Kripto için birincil |
| **Alpha Vantage** | Hisse, forex, kripto, 50+ teknik gösterge, haber+sentiment | Ücretsiz: 25 çağrı/gün (çok kısıtlı); Premium $50+/ay | Ücretsiz tier yetersiz | ⚠️ Sadece opsiyonel/ileri |
| **Finnhub** | Hisse, şirket haberleri, kazanç takvimi | Ücretsiz: 60 çağrı/dk | İyi ücretsiz tier | ✅ Şirket haberleri & kazanç takvimi için değerli |
| **Twelve Data** | Global piyasa, intraday | Ücretsiz: 800 çağrı/gün, 8/dk | BIST dahil | 🔄 Alternatif |

#### 3.1.1 TCMB EVDS — 2026 URL formatı değişikliği (çözüldü)

Faz 1a sırasında keşfedildi: TCMB, EVDS'i 2026'da tamamen yeniledi (React SPA,
`evds3.tcmb.gov.tr`). İlk denemede eski `evds2.tcmb.gov.tr/service/evds` GET-API'si
302 ile `evds3`'e yönlendirilip yalnızca web arayüzünün HTML'ini döndüğü için "API
tamamen kapandı" sanılmıştı; kullanıcının tarayıcı network trafiğinden yakaladığı
**web-login isteği CAPTCHA içerdiğinden** (`userInputCaptcha`), önce otomatik
login/JWT yaklaşımı denenmiş ve bu yol CAPTCHA nedeniyle terk edilmişti.

**Gerçek çözüm:** Topluluk kütüphanesi `borsapy`'nin kaynak kodu incelenerek doğrulandı
— TCMB'nin **kalıcı API-anahtarı sistemi hâlâ çalışıyor** (CAPTCHA sadece profil
sayfasından anahtarı *kopyalarken*, bir kerelik çıkıyor — API isteklerinde yok).
Değişen sadece:
- **Base path:** `/service/evds` yerine `/igmevdsms-dis`.
- **Query formatı:** standart `?a=b&c=d` değil, **path-style** — parametreler `?`
  olmadan doğrudan path'e eklenir (`.../igmevdsms-dis/series=X&startDate=...`).
  `httpx.get(url, params=...)` kullanılırsa `?` eklenip gateway 404 döner; query
  string elle inşa edilmeli.
- **Kimlik doğrulama:** `key` HTTP header'ı hâlâ geçerli (değişmedi).
- **Aylık seriler** (ör. TÜFE) `frequency=3` ister ve tarihi `"YYYY-M"` formatında
  döner (günlük seriler `"DD-MM-YYYY"`) — ikisi de parse ediliyor.

Uygulandı ve doğrulandı: `app/ingestion/macro_evds.py`, TCMB politika faizi
(%37, güncel haberlerle örtüşüyor), USD/TRY resmi kur ve TÜFE endeksi için canlı
çalıştırmada başarıyla veri çekti (962 / 683 / 72 gözlem).

⚠️ Güvenlik notu: Bu süreçte kullanıcının EVDS şifresi bu konuşmada bir kez düz
metin paylaşıldı (kullanılmadı, hiçbir dosyaya yazılmadı) — kullanıcıya EVDS
şifresini değiştirmesi önerildi. Ayrıca ilk commit'te `.env.example` şablonuna
yanlışlıkla gerçek EVDS/FRED anahtarları girilip push edilmişti; bu, sonraki
commit'te şablon değerlere geri döndürüldü ve kullanıcıya bu anahtarları TCMB/FRED
panelinden yenilemesi (rotate) önerildi (bkz. § 10 Riskler).

### 3.2 Haber verisi

| Kaynak | Kapsam | Maliyet | Not | Öneri |
|---|---|---|---|---|
| **RSS feed'ler** (bkz. Ek A) | Reuters, AP, BBC, Bloomberg, CNBC, FT (başlık), AA, Bloomberg HT, Dünya, Ekonomim, Investing.com TR/EN | Ücretsiz | Tam metin genelde yok, başlık+özet var | ✅ Birincil, geniş ağ |
| **Finnhub company news** | Ticker bazlı şirket haberleri | Ücretsiz tier | Portföydeki hisseler için hedefli | ✅ Tamamlayıcı |
| **GDELT Project** | Global olay/haber veritabanı, jeopolitik olaylar, ton analizi | Ücretsiz | Çok güçlü ama karmaşık; jeopolitik "nabız" için | 🔄 Faz 2 |
| **NewsAPI.org** | 150k+ kaynak, arama | Ücretsiz: sadece geliştirme, 24 saat gecikmeli, 100/gün | Ücretsiz tier prod'a uygun değil | ⚠️ Opsiyonel |
| **Marketaux** | Finans haberleri + entity/sentiment | Ücretsiz: 100 çağrı/gün | Küçük ama sentiment hazır | 🔄 Alternatif |
| **NewsData.io** | Haber API, TR dahil | Ücretsiz: 200 kredi/gün | TR kapsamı iyi | 🔄 Alternatif |

### 3.3 KARAR / ÖNERİ

**Faz 1 için tamamen ücretsiz yığın yeterlidir ve önerilir:**
- Piyasa: `yfinance` + `Stooq` (yedek) + `TCMB EVDS` + `FRED` + `CoinGecko` + `Finnhub` (ücretsiz)
- Haber: geniş **RSS ağı** + `Finnhub` şirket haberleri
- Toplam maliyet: **0 TL** (sadece ücretsiz API key kayıtları: EVDS, FRED, Finnhub, opsiyonel CoinGecko)

**Ücretli'ye ne zaman geçilir?**
- RSS'in başlık-only sınırı analiz kalitesini bozarsa → NewsAPI/Marketaux ($0–50/ay)
- Intraday BIST verisi / daha fazla teknik gösterge gerekirse → Twelve Data / Alpha Vantage premium
- Bu bir **Faz 3 kararı**; mimari her iki durumu da destekleyecek şekilde soyutlanacak (`DataSource` arayüzü, config'ten sağlayıcı seçimi).

---

## 4. Analiz / Tavsiye Motoru — 3 Yaklaşımın Değerlendirmesi

Kullanıcı tercihi: *"Hepsini güzelce değerlendirelim."* Aşağıda üç yaklaşım karşılaştırılıyor
ve **hibrit** bir tasarım öneriliyor.

### 4.1 Yaklaşım A — Kural Tabanlı + Göstergeler

**Nasıl çalışır:** Sayısal sinyaller deterministik kurallardan üretilir.
- Trend: fiyat > 200 günlük MA → "yukarı trend"; MA50/MA200 golden/death cross
- Momentum: RSI(14) < 30 aşırı satım / > 70 aşırı alım; MACD kesişimi
- Volatilite / risk: VIX seviyesi ve değişimi; ATR
- Makro rejim: Fed/TCMB faiz yönü (son 3 karar), reel faiz, getiri eğrisi (10Y-2Y) tersine dönmüş mü
- Korelasyon: DXY ↑ → altın/EM hisse baskısı; petrol ↑ → TR cari açık baskısı
- Kur: USD/TRY momentum, TCMB rezerv trendi (EVDS)

**Artıları:** Maliyetsiz, hızlı, tekrarlanabilir, şeffaf (neden bu sinyal — açıkça izlenebilir),
backtest edilebilir, LLM halüsinasyonu yok.

**Eksileri:** Haber/olayları "anlamıyor" (bir savaş haberi ile rutin bir açıklamayı ayırt edemez),
niteliksel bağlamı kaçırır, kör noktalar (kural yazılmamış durum = sinyal yok), aşırı basitleştirme.

### 4.2 Yaklaşım B — LLM Tabanlı (Claude API)

**Nasıl çalışır:** Toplanan haberler + piyasa görüntüsü + portföy, yapılandırılmış bir prompt
ile Claude API'ye gönderilir; model gerekçeli değerlendirme üretir (JSON şema ile: her varlık
sınıfı için görünüm, riskler, izlenecek olaylar, güven düzeyi).

**Artıları:** Niteliksel bağlamı yakalar (haber → etki zinciri), yeni/görülmemiş durumlara
uyum sağlar, doğal dilde açıklama, çok kaynağı sentezler, sosyolojik/jeopolitik nüansı anlar.

**Eksileri:** API maliyeti (aşağıda), halüsinasyon/aşırı güven riski, tekrarlanamazlık
(aynı girdi ≠ aynı çıktı), güncel olmayan bilgiyle karışma riski, "kendinden emin ama yanlış"
tehlikesi, girdi kalitesine çok bağımlı (RSS başlık-only ise sığ kalır).

**Maliyet tahmini (Claude API, Sonnet sınıfı):**
- Günlük brifing: ~15–40k girdi token + ~3k çıktı → kabaca $0.05–0.15/çalıştırma
- Günde 1 otomatik + birkaç manuel → **~$3–10/ay**
- Haber özetleme için daha ucuz model (Haiku) kullanılırsa daha da düşer

### 4.3 Yaklaşım C — Hibrit (ÖNERİLEN)

**Katmanlı tasarım:**

```
1) DETERMINISTIK KATMAN (kurallar + göstergeler)  ── her çalıştırmada
   → Teknik sinyaller, makro rejim sınıflaması, risk skorları, korelasyon uyarıları
   → Çıktı: yapılandırılmış "piyasa durumu" tablosu (sayısal, denetlenebilir)

2) OLAY ÇIKARMA KATMANI (kural + hafif NLP/LLM-Haiku)  ── haber geldikçe
   → RSS/haber akışından: hangi varlık sınıfını ilgilendiriyor, olay tipi (faiz/enflasyon/
     jeopolitik/şirket), önem (0-3), ilk yön tahmini (+/-/nötr)
   → De-duplikasyon, kümeleme (aynı olayın 10 kaynağı = 1 olay)

3) SENTEZ KATMANI (LLM — Claude)  ── günlük + manuel talepte
   → Girdi: (1)'in sayısal tablosu + (2)'nin önem sırasına dizilmiş olay listesi + portföy
   → Prompt kuralları: "Sadece verilen veriye dayan, veri yoksa 'yetersiz bilgi' de,
     her iddiaya gerekçe ve karşı-senaryo ekle, kesin dil kullanma, olasılık/senaryo dili kullan"
   → Çıktı (JSON şema): varlık sınıfı bazında görünüm, portföy bazında gözlem,
     izlenecek yaklaşan olaylar (takvim), risk uyarıları, güven düzeyi + belirsizlik notu

4) SUNUM KATMANI
   → Rapor: deterministik tablo + LLM sentezi yan yana; kullanıcı ikisini de görür
   → LLM çıktısının her maddesi hangi veri/haberden geldiğini gösterir (izlenebilirlik)
```

**Neden hibrit?**
- Sayısal omurga deterministik → güvenilir, backtest edilebilir, LLM'i "zeminler"
- LLM sadece güçlü olduğu işte (niteliksel sentez) kullanılır, sayı üretmez
- Maliyet kontrol altında (LLM günde ~1–3 kez, kısa girdi)
- LLM bozulsa/kapalıysa sistem deterministik raporla çalışmaya devam eder
- Şeffaflık: kullanıcı ham sinyalleri de görür, kör güven oluşmaz

**Faz planı:**
- **Faz 1:** Katman 1 (deterministik) + Katman 4 (sunum) — LLM'siz çalışan MVP
- **Faz 2:** Katman 2 + 3 (olay çıkarma + LLM sentez) eklenir
- **Faz 3:** Backtest, uyarı kuralları, ücretli kaynak entegrasyonu (opsiyonel)

---

## 5. Özellikler (Fonksiyonel Gereksinimler)

### 5.1 Faz 1 — MVP (LLM'siz, çalışan iskelet)
- [x] Piyasa verisi ingestion: tüm varlık sınıfları için günlük fiyat/değişim çekme
      (yfinance birincil + Stooq yedek + CoinGecko kripto) — `app/ingestion/registry.py`
- [x] Makro seri ingestion: Fed faizi, CPI, 10Y/2Y getiri, VIX (FRED); TCMB politika
      faizi/TÜFE/USDTRY resmi kur (EVDS) — ikisi de canlı çalıştırmada doğrulandı (§ 3.1.1)
- [x] Haber ingestion: 16 RSS kaynağından (global + TR + kripto + jeopolitik, bkz. Ek A)
      başlık+özet+link toplama, SQLite'a yazma, hash bazlı de-dup — `app/ingestion/news_rss.py`,
      `news_registry.py`. Canlı doğrulandı: 16/16 kaynak başarılı.
- [x] Deterministik analiz motoru: teknik göstergeler (MA50/200, RSI14, MACD, ATR),
      makro rejim (faiz yönü, getiri eğrisi tersine dönmesi, VIX/volatilite rejimi),
      korelasyon uyarıları (DXY↔altın/EM, petrol↔TR, USD/TRY momentum, BTC risk iştahı)
      — `app/analysis/{indicators,macro_regime,correlations,report}.py`. 8 birim testiyle
      ve canlı çalıştırmada doğrulandı.
- [x] Portföy modülü: pozisyon CRUD (izlenen enstrümandan veya serbest isimle — ör.
      mevduat), güncel fiyatla değerleme (K/Z, %), varlık sınıfı dağılım grafiği
      (Chart.js, doughnut) — `app/api/routes_portfolio.py`, `/portfolio`. Fiyatı
      olmayan pozisyonlar (manuel etiketli) toplamda yanıltıcı sonuç vermesin diye
      "kısmen fiyatlı" durumda toplam K/Z bilerek `null` döner. 6 birim testi.
- [x] Dashboard: piyasa özeti + makro gösterge kartları + son haberler listesi
- [x] Rapor sayfası (`/analysis`): "Piyasa Durumu" — sayısal özet tablo + makro rejim +
      korelasyon uyarıları, disclaimer başta/sonda, minimal markdown->HTML render
      (harici kütüphane yok). LLM sentezi Faz 2'de bu raporun üzerine eklenecek.
- [x] Scheduler: günde 1 otomatik veri çekme + rapor üretimi (`run_daily_briefing_job`,
      Analysis tablosuna type="daily" ile kayıt) + opsiyonel aralıklı güncelleme
      (yalnızca veri çeker, rapor üretmez — DB şişmesin diye) — `app/scheduler.py`, `/settings`
- [x] Manuel "Şimdi Veri Çek" (dashboard) + "Şimdi Analiz Et" (/analysis) butonları — ikisi
      ayrı: analiz mevcut veritabanı verisinden hızlıca üretilir, yeniden veri çekmez
- [x] Ayarlar sayfası: zamanlama (günlük saat + aralıklı güncelleme) yapılmış durumda.
      RSS kaynak listesi hâlâ yalnızca kod içinde (news_rss.py) tanımlı, UI'dan
      düzenleme Faz 3'e ertelendi. Sabit varlıklar (endeks, döviz, emtia, global
      endeks, kripto — seed.py) da kod içinde sabit; bireysel BIST hisseleri ise
      artık kullanıcı tarafından UI'dan aranıp eklenebiliyor (bkz. § 5.1.1).
- [x] İlk açılış disclaimer modal + kabul kaydı
- [x] SQLite şema + init (`create_all` — basit MVP için Alembic yerine yeterli)

**→ Faz 1 (LLM'siz MVP) tamamlandı.** Tüm maddeler canlı çalıştırmada uçtan uca
doğrulandı: piyasa 11/11, makro 8/8, haber 16/16 kaynak; deterministik rapor ve
portföy değerlemesi doğru sonuç üretiyor. Toplam 20/20 birim testi geçiyor.

### 5.1.1 BIST Hisse Arama & Detay (Faz 1 sonrası ek — kullanıcı talebi)

Kullanıcı talebi: "BIST içerisindeki hisseleri ayrıntılı olarak çek, kullanıcı
istediği hisseyi el ile girebilsin (ör. Aselsan/ASELS, Türk Hava Yolları/THY)."

- [x] Şirket ismi VEYA sembolle arama ("aselsan" ya da "ASELS", "THY" ya da "THYAO")
      — `borsapy.search()` (TradingView + KAP verisi birleştirilmiş), anahtar
      gerektirmez. **Plan değişikliği:** başlangıçta Finnhub ile şirket haberi
      planlanmıştı (bkz. § 5.2'nin ilk taslağı), ama araştırma sırasında iki sorun
      çıktı: (1) Finnhub'ın ücretsiz tier'ı uluslararası/BIST haberlerini kapsamıyor
      (paid plan gerektiriyor), (2) zaten Faz 1a'da EVDS için kurulu olan `borsapy`
      kütüphanesi hem şirket ismiyle arama hem de KAP (Kamuyu Aydınlatma Platformu —
      Türkiye'nin resmi şirket duyuru sistemi) bildirimlerini tamamen ücretsiz ve
      anahtarsız sağlıyor. Finnhub'a hiç gerek kalmadı.
- [x] Eklenen hisseler `Instrument` tablosuna `data_source="borsapy"` ile yazılır ve
      mevcut ingestion/analiz/rapor sistemine (fiyat çekme, teknik göstergeler,
      deterministik rapor, LLM sentezi) otomatik dahil olur — ayrı bir kod yolu değil.
- [x] `app/ingestion/market_borsapy.py`: fiyat geçmişi (borsapy birincil, yfinance
      `.IS` suffix'i yedek), temel veriler (piyasa değeri, F/K, P/B, 52 hafta
      aralığı, halka açıklık/yabancı oranı — `fast_info`), KAP bildirimleri (`.news`).
- [x] `/stocks`: arama kutusu (debounce'lu canlı arama) + izleme listesi.
      `/stocks/{symbol}`: teknik sinyaller + temel veriler + son 15 KAP bildirimi.
- [x] 8 birim testi (borsapy ağ çağrıları mock'lanır) + canlı doğrulama: "aselsan" ve
      "THY" aramaları doğru sembolleri buldu, ekleme + veri çekme (180 gün, borsapy
      kaynağı) + detay sayfası (gerçek 15 KAP bildirimi, temel veriler) uçtan uca
      çalıştı, eklenen hisseler dashboard/analiz raporuna otomatik dahil oldu.

### 5.1.2 İşlem Tabanlı Portföy + Hisseye Özel Teknik Görünüm + Finnhub (kullanıcı talebi #2)

Kullanıcı talebi: "finnhub için de api koydum. eklenen hisseler proje durdurulup
tekrar çalıştığında silinmesin. mevcut portföye ekleme ve çıkarma yapılabilsin.
alınan ve satılan hisse miktarı işlenebilsin. seçilen hisselerle alakalı al sat
tavsiyesi yapılsın."

**Netleştirme (kullanıcı onayı ile):**
- "Al sat tavsiyesi" → **güçlü sinyal + gerekçe** olarak uygulandı, asla emir kipinde
  ("AL"/"SAT" etiketi) değil. Gerekçe: DISCLAIMER.md ve her rapor "yatırım tavsiyesi
  değildir" taahhüdü üzerine kurulu; doğrudan al/sat komutu SPK mevzuatı açısından bu
  taahhüdü çelişkiye düşürür. Bunun yerine yön + güç + gerekçe + karşı senaryo dili.
- "Hisseler silinmiyor" konusu araştırıldı: kod tarafında `data/app.db`'yi silen
  hiçbir yol yok (`init_db()` yalnızca `create_all`, var olan veriye dokunmaz);
  önceki oturumlarda geliştirme/test döngüsünde atılan `rm -f data/app.db` komutları
  kullanıcı verisini etkilememişti. Yine de garanti için portföy silme davranışı
  netleştirildi (aşağıda).

**Uygulananlar:**
- [x] **Transaction tablosu** (`app/models.py`): her pozisyon artık bir işlem
      defterinden oluşuyor — BUY/SELL kayıtları ayrı ayrı saklanır, `quantity`/
      `avg_cost` bunlardan **ağırlıklı ortalama maliyet** yöntemiyle otomatik
      hesaplanır (`recompute_position_from_transactions`, `routes_portfolio.py`).
      Satış maliyeti değiştirmez, yalnızca miktarı azaltır (standart muhasebe).
- [x] `POST /api/portfolio`: yeni pozisyon açar (= ilk BUY işlemi). Aynı enstrüman
      için zaten açık pozisyon varsa 409 döner (kullanıcı /transaction kullanmalı).
- [x] `POST /api/portfolio/{id}/transaction`: mevcut pozisyona BUY veya SELL ekler;
      SELL, mevcut miktardan fazlaysa 400 ile reddedilir. `GET .../transactions`:
      tam işlem geçmişi (ters kronolojik).
- [x] Miktarı 0'a düşen (tamamen satılan) pozisyonlar listede gösterilmez ama
      **silinmez** — Transaction geçmişi korunur. `DELETE /{id}` ise pozisyonu VE
      tüm geçmişini kalıcı siler (portföyden tamamen çıkarmak için).
- [x] `/portfolio` sayfası: "Yeni Pozisyon" formu (ilk BUY) + her satırda "İşlem"
      modalı (BUY/SELL ekleme + işlem geçmişi görüntüleme).
- [x] `/stocks/{symbol}` sayfasına "Portföye Ekle" hızlı formu eklendi — hisse
      detayından doğrudan miktar+fiyat girip pozisyon açılabiliyor.
- [x] **Hisseye özel teknik görünüm** (`app/analysis/stock_stance.py`): RSI + trend +
      MACD + golden cross kombinasyonundan kural tabanlı bir "güçlü yukarı / yukarı /
      nötr / aşağı / güçlü aşağı" skoru + gerekçe listesi + karşı senaryo listesi
      üretir. Emir kipi (al/sat) hiçbir yerde kullanılmaz — yalnızca "eğilim/risk/
      gözlem" dili (LLM sentez prompt'undaki § 4.3 Katman 3 ilkesiyle aynı, burada
      deterministik/anında). `/stocks/{symbol}` sayfasında "Teknik Görünüm" kartı.
- [x] `app/ingestion/market_finnhub.py`: ABD/global hisse profili + haberi (anahtar
      girildi, canlı test edildi: AAPL için çalışıyor). **BIST desteklenmiyor** —
      canlı test doğruladı: Finnhub ücretsiz tier'ı BIST sembollerinde
      `"You don't have access to this resource"` hatası veriyor (hem profile2 hem
      company-news). Bu modül şu an yalnızca altyapı olarak hazır; global hisse
      arama/ekleme akışına bağlanması (BIST'inkine benzer) Faz 3'e not düşüldü.
- [x] 12 yeni portföy testi (ortalama maliyet hesaplaması, kısmi/tam satış, 409/400
      hata yolları) + canlı doğrulama: 10@380 + 10@400 → 20 lot @ ortalama 390
      (doğru), 5 lot satış → 15 lot, ortalama hâlâ 390 (doğru — satış maliyeti
      değiştirmiyor). Toplam test: 46/46 geçiyor.

### 5.1.3 stock_stance'e Makro Rejim + Haber Taraması + İsteğe Bağlı LLM Derinleştirme

Kullanıcı sorusu: "al sat gibi tavsiyeleri verirken mevcut faiz veya haberlere
bakıyor muyuz, bakmıyorsak bakalım." Tespit: `stock_stance.py` (§5.1.2) yalnızca
teknik göstergelere bakıyordu, `llm_synthesis.py` ise (§5.2) makro+habere bakıyordu
ama genel varlık sınıfı seviyesinde, belirli bir hisseye özel değildi. İkisi
birbirine bağlı değildi.

**Uygulananlar (kullanıcı onayı: "ikisi birden" — deterministik varsayılan +
isteğe bağlı LLM derinleştirme):**
- [x] `stock_stance.py` artık `compute_macro_regime()` çağırıp varlık sınıfına göre
      skor katkısı üretiyor: BIST hisseleri için TCMB faiz yönü (yükseliş → karşı
      senaryo, düşüş → gerekçe), BIST+global_equity için VIX/risk iştahı, yalnızca
      global_equity için Fed faiz yönü. Canlı doğrulandı: ASELS görünümüne "Genel
      piyasa risk iştahı güçlü (VIX düşük)" satırı otomatik eklendi.
- [x] Genel RSS haber akışında (zaten çekilen NewsItem tablosu) şirket ismi/sembolü
      geçen son 5 haber kural tabanlı (case-insensitive substring, LLM yok) taranıp
      `related_news` alanında ayrıca listeleniyor — haberin yönü skora KATILMIYOR
      (LLM olmadan güvenilir çıkarılamayacağı için), yalnızca "izlenmesi gereken
      güncel gelişme var" bilgisi olarak sunuluyor.
- [x] **İsteğe bağlı LLM derinleştirme**: `/stocks/{symbol}` sayfasında "🤖 İncele
      (AI)" butonu — tıklanınca `llm_stock_synthesis.py` (Sonnet 5) teknik veri +
      makro bağlam + ilgili genel haberler + KAP bildirimlerinden niteliksel bir
      sentez üretir (`StockSynthesis` şeması: outlook_summary, drivers, risks,
      relevant_news_summary, uncertainty_note). Otomatik çalışmaz, yalnızca
      kullanıcı isteğinde (~$0.02/çağrı, canlı test edildi). Prompt kuralları
      llm_synthesis.py ile aynı: emir kipi kesinlikle yasak, her iddia gerekçeli +
      karşı senaryolu, uydurma kaynak yasak.
- [x] Aynı yapılandırılmış-çıktı güvenilirlik düzeltmesi (§5.2'deki
      `structured_output.py` — `messages.parse()` yerine elle strict şema) burada
      da kullanıldı, aynı kesik-JSON riskine karşı.
- [x] 8 yeni stance testi (makro rejim/haber taramasının gerçekten etki ettiğini
      doğrulayan + kelime bazlı "emir kipi yok" güvenlik testi) + 2 LLM sentez
      mock testi + canlı doğrulama: ASELS için LLM sentezi teknik veriyi, KAP
      bildirimlerini (Devre Kesici, Finansal Rapor) ve makro bağlamı (TCMB %37,
      VIX düşük) doğru birleştirdi, dürüst belirsizlik notu üretti, hiçbir yerde
      emir kipi kullanmadı. Toplam test: 56/56 geçiyor.

### 5.1.4 AL/TUT/SAT Özet Rozeti (kullanıcı talebi — kişisel kullanım)

Kullanıcı: "sadece kişisel kullanım yapacağım için alım satım emri belirtilebilir
sorun değil." Bu, §5.1.2'de bilinçli olarak alınmış "emir kipi hiçbir yerde
kullanılmaz" kararının kullanıcının kendi onayıyla kısmen geri alınması —
**yalnızca serbest metin dışında, yapılandırılmış bir alan için.**

- [x] `stock_stance.py`: `StockStance`'a `action_label` ("AL"/"TUT"/"SAT") ve
      `action_strength` ("guclu"/"normal") eklendi — mevcut 6 değerli `outlook`
      skalasının 3 değerli deterministik eşlemesi (`guclu_yukari`/`yukari` → AL,
      `notr`/`yetersiz_veri` → TUT, `asagi`/`guclu_asagi` → SAT). **`reasons`/
      `counter_points` serbest metni hâlâ emir kipi kullanmıyor** — rozet ayrı,
      deterministik bir alan; mevcut "emir kipi yok" testi değişmeden geçiyor.
- [x] `/stocks/{symbol}` sayfasında `.stance-card` header'ına büyük, renkli bir
      `.action-badge` rozeti eklendi (AL=yeşil, SAT=kırmızı, TUT=nötr gri; güçlü
      sinyal için daha koyu/belirgin varyant).
- [x] `DISCLAIMER.md` v2'ye çıkarıldı (§1.1 eklendi): rozetin yalnızca tek
      kullanıcı/local/üçüncü kişiye sunulmaksızın gösterildiği, genel "yatırım
      danışmanlığı teşkil etmez" hükmünü değiştirmediği netleştirildi.
      `app/main.py::DISCLAIMER_VERSION` `"1"` → `"2"` — kullanıcı yeniden onay verir.
- [x] LLM sistem prompt'ları (`SYNTHESIS_SYSTEM_PROMPT`, `STOCK_SYNTHESIS_SYSTEM_PROMPT`)
      **değiştirilmedi, sadece bilgilendirici bir not eklendi**: LLM hâlâ emir kipi
      kullanmıyor (halüsinasyon riski nedeniyle serbest metin için bu ilke korunuyor),
      yalnızca artık ayrı bir deterministik rozetin var olduğunu biliyor.

### 5.1.5 TEFAS Fon Entegrasyonu (kullanıcı talebi)

Kullanıcı: "farklı fonlar ile ilgili mesela gyp-1 gibi para piyasası fonları
eurobond gibi şeyleri de belirtmeli." Bunlar TEFAS'ta işlem görüyor, mevcut BIST/
global hisse/kripto/döviz/emtia kaynaklarında karşılığı yok.

- [x] **Kaynak kararı**: TEFAS'ın eski `BindHistoryInfo` (form-POST) uç noktası
      2026'da kaldırılmış (bağımsız web araştırmasıyla doğrulandı) — yerine
      `pytefas` (pip) paketi kullanıldı: TEFAS'ın yenilenen resmi
      `tefas.gov.tr/api/funds/...` uç noktalarını sarmalıyor, kimlik doğrulama
      gerektirmiyor, rate-limit'i (6 istek/dk) ve uzun tarih aralıklarını kendisi
      yönetiyor. Format değişikliği riski paketin bakımcısına devrediliyor —
      borsapy ile aynı "yarı-resmi kaynak" toleransı.
- [x] `app/models.py`: `AssetClass.FUND` eklendi (migration gerektirmedi).
- [x] `app/ingestion/market_tefas.py` (yeni): `search_funds()` (ayrı bir TEFAS arama
      uç noktası yok — günlük tüm-fon snapshot'ı üzerinde fund_code/fund_name
      substring eşleşmesi) + `fetch_history()` (`pytefas.Crawler().fetch()`
      sarmalar, yalnızca `close` doldurulur — TEFAS OHLC vermiyor). Hata/geçersiz
      kod durumunda `[]` döner (diğer kaynaklarla aynı dayanıklılık ilkesi).
- [x] `app/ingestion/registry.py`: `fetch_prices_for_instrument()`'a TEFAS dalı
      eklendi, fallback zinciri yok (fon verisi başka kaynakta yok).
- [x] Yeni `/api/funds/*` router'ı (`routes_stocks.py` ile birebir aynı desen) +
      `/funds`, `/funds/{symbol}` sayfaları (`funds.html`, `fund_detail.html`).
- [x] **Eurobond stratejisi**: TEFAS'ta döviz cinsi/"(DÖVİZ)" ibareli serbest fonlar
      genel arama akışına zaten dahil (canlı doğrulandı: 2026-08-28 snapshot'ında
      527 eşleşme) — ayrı bir özel akış gerekmedi. TEFAS dışı gerçek bir Eurobond
      için mevcut PortfolioPosition manuel giriş akışı (rate_bond) zaten yeterli.
- [x] 10 yeni test (`test_tefas_ingest.py`, `test_funds.py`, `test_registry_tefas.py`)
      — DataFrame→PricePoint dönüşümü, hata/boş sonuç toleransı, arama eşleşmesi,
      registry entegrasyonu, hepsi `pytefas.Crawler.fetch` mock'lanarak (gerçek ağ
      çağrısı yok). `tests/conftest.py`'ye `app.api.routes_funds` eklendi.
- [x] **Canlı doğrulama**: gerçek TEFAS API'siyle arama (`"para piyasası"` → 15
      sonuç, AAL/AC4/AIS/ALE/ANL...), fon ekleme, `/api/ingest/run` ile gerçek
      fiyat çekimi (`AAL: {ok: true, fetched: 120, source: "tefas"}`), teknik
      sinyal hesaplama (RSI 86 aşırı alım — para piyasası fonunun istikrarlı
      yükseliş karakteriyle tutarlı) ve AL/TUT/SAT rozeti üretimi doğrulandı.

### 5.2 Faz 2 — LLM Sentez
- [x] Olay çıkarma katmanı: haber → varlık sınıfı / olay tipi / önem / yön sınıflaması
      (Haiku 4.5) — `app/analysis/event_extraction.py`. Bir çalıştırmada en fazla 60
      sınıflandırılmamış haber işlenir (maliyet/süre kontrolü). Canlı testte 60/60 başarılı.
- [x] Haber kümeleme (aynı olayın çok kaynağı → tek olay, kaynak sayısı = önem sinyali)
      — `app/analysis/news_clustering.py`. LLM'siz, kural tabanlı (Jaccard başlık
      benzerliği + aynı event_type), 36 saatlik pencere. 4 birim testiyle doğrulandı.
- [x] Claude API entegrasyonu: sentez prompt'u (Sonnet 5), JSON şema çıktısı, hata
      yönetimi — `app/analysis/llm_synthesis.py`, `prompts.py`. ⚠️ Önemli bulgu:
      `client.messages.parse()` SDK yardımcısı iç içe (nested/$defs) obje tiplerine
      `additionalProperties: false` eklemiyor; karmaşık şemada (SynthesisReport) bu,
      modelin ara sıra kesik JSON üretmesine yol açtı (canlı testte doğrulandı: "EOF
      while parsing a string"). Çözüm: `structured_output.py` ile şema özyinelemeli
      olarak "strict" hale getirilip `messages.create()` + elle Pydantic doğrulama
      kullanılıyor (hem sentez hem sınıflama için ortak).
- [x] Kişiselleştirilmiş rapor: portföy pozisyonları bazında gözlem ve risk notları
      (PortfolioObservation) — portföy boşsa boş liste, uydurma gözlem üretilmiyor.
- [x] "İzlenecek olaylar takvimi": LLM, önem sırasına dizilmiş olaylardan + genel
      bilgisinden yaklaşan önemli tarihleri (TCMB PPK vb.) çıkarıyor (WatchCalendarItem).
- [x] LLM çıktısı izlenebilirlik: her asset class görünümünün `sources` alanı kullanılan
      haber başlıklarını/makro seri kodlarını gösteriyor (uydurma kaynak yasak, prompt'ta
      açıkça belirtildi).
- [x] API kullanım/maliyet takibi: `app/analysis/llm_client.py` — her çağrı ApiUsage'a
      kaydedilir, aylık bütçe (`LLM_MONTHLY_BUDGET_USD`) aşılırsa `BudgetExceeded` ile
      LLM adımları atlanır (sistem deterministik moda döner), `/api/analysis/usage/summary`
      ve `/analysis` sayfasında canlı gösterge.
- [x] Rapor geçmişi: `Analysis` tablosu zaten (Faz 1c) her raporu saklıyor;
      `/api/analysis/history` ve `/api/analysis/{id}` ile geçmiş raporlara erişim
      (Faz 2'de `llm_json` alanı da dolduruluyor). Kıyaslama UI'ı Faz 3'e bırakıldı.

**→ Faz 2 (LLM Sentez) tamamlandı.** Gizlilik: `SEND_PORTFOLIO_TO_LLM=false` ile
portföy yalnızca anonim varlık-sınıfı dağılımı olarak gönderilir (test edildi).
Sistem LLM'siz de (anahtar yok/bütçe aşıldı/istek hatası) tam işlevsel kalır —
rapor her durumda deterministik kısmıyla üretilir. Toplam test: 32/32 geçiyor.
Canlı çalıştırmada gerçek Claude API ile uçtan uca doğrulandı (~$0.16 maliyetle
60 haber sınıflama + 1 tam sentez).

### 5.3 Faz 3 — İleri (opsiyonel)
- [x] **Backtest** (kullanıcı talebi): `app/analysis/backtest.py` — "olay çalışması"
      (event study) yöntemi: her sinyal tipinin (RSI aşırı alım/satım, MACD yukarı/
      aşağı kesim, golden/death cross, "yukarı trend başlangıcı") izlenen tüm
      enstrümanların geçmiş verisinde tetiklendiği her anı bulur, 5/10/20 gün sonraki
      getiriyi hesaplar, başarı oranı (getiri>0 yüzdesi) + ortalama/medyan getiri
      üretir. Gerçek bir alım-satım simülasyonu DEĞİL (komisyon/kayma yok) — yalnızca
      sinyalin tarihsel davranışının şeffaf özeti. Örnek sayısı `MIN_SAMPLES=5`'in
      altındaysa sonuç `null` döner (istatistiksel gürültü anlamlı sinyal gibi
      gösterilmez — canlı testte doğrulandı: XU100 tek başına çoğu sinyalde
      yetersiz örnekle `null` döndü, 11 enstrüman birleşiminde ise MACD aşağı
      kesim sonrası 10 gün için 45 örnek/%77.8 başarı oranı gibi anlamlı sonuçlar
      çıktı). `/backtest` sayfası: genel özet (tüm enstrümanlar birleşik) +
      enstrüman bazlı detay seçici. 9 test (7 motor + 2 API, `_raw_returns` iç
      alanının JSON'a sızmadığını doğrulayan test dahil).
- [x] **Kural tabanlı uyarılar** (kullanıcı talebi — "sistem şu an tamamen pasif,
      uyarı/bildirim ekleyelim"): `app/analysis/alert_rules.py` — üç kategori, hepsi
      deterministik/LLM'siz: (1) fiyat hareketi — izlenen HERHANGİ bir enstrüman
      (portföydekiler dahil) günlük %3 üzeri hareket ederse (kripto için %6),
      (2) makro eşik — VIX düşük/yüksek eşik geçişi, TCMB/Fed'den yeni faiz gözlemi
      geldiğinde (karar değişikliği), ABD getiri eğrisi ters dönme durumu, (3)
      portföy özel haber — kullanıcının portföyündeki bir enstrümanla ilgili önemli
      (importance≥2) genel haber. Her uyarı `dedup_key` ile benzersiz (ör.
      `price_move:USDTRY=X:2026-08-31`) — aynı olay tekrar tekrar uyarı üretmez.
      Scheduler'ın hem günlük hem aralıklı işine, ve manuel "Şimdi Veri Çek"
      butonuna bağlandı. Dashboard'da "🔔 Uyarılar" bölümü + nav bar'da okunmamış
      sayısı rozeti (`base.html`, her sayfada). E-posta bildirimi SMTP ayarları
      netleşince eklenecek (kullanıcı onayı — şimdilik yalnızca uygulama içi).
      12 test (dedup, eşik altı/üstü, kripto farklı eşik, kategori izolasyonu —
      biri hata verse diğerleri çalışmaya devam eder) + canlı doğrulama: gerçek
      veriyle ASELS %-4.4 fiyat hareketi ve VIX düşük seviye uyarısı doğru üretildi,
      tekrar çalıştırmada dedup doğru çalıştı (yeni uyarı üretilmedi), okundu
      işaretleme test edildi.
- [ ] Bildirim: masaüstü notification / e-posta (localde SMTP) / Telegram bot
- [ ] Ücretli veri kaynağı entegrasyonu (config'ten aç/kapa)
- [ ] GDELT jeopolitik nabız entegrasyonu
- [ ] Senaryo analizi: "Fed 50bp indirirse portföyüme etkisi" — LLM what-if
- [ ] Çoklu portföy / hesap
- [ ] PDF rapor dışa aktarma
- [ ] İzlenen enstrüman listesi ve RSS kaynaklarını Ayarlar sayfasından ekleme/çıkarma
      (şu an Faz 1'de kod içinde sabit — seed.py, news_rss.py)
- [ ] Global hisse (ABD/dünya) arama & ekleme akışı — BIST'teki /stocks arayüzüne
      benzer, Finnhub'ı (market_finnhub.py, zaten kurulu ve test edildi) profil/haber
      kaynağı olarak kullanacak şekilde

### 5.3.1 Arayüz Sadeleştirme (kullanıcı talebi: "daha düzgün ve derli toplu")

Yedi sayfa boyunca birikmiş tutarsızlıklar giderildi:
- [x] `style.css` baştan tasarlandı: design token'ları (spacing scale, renkler),
      tek kaynaktan buton sistemi (`.btn` + `.btn-primary/secondary/ghost`, önceden
      her sayfada ayrı ayrı inline tanımlanıyordu), tutarlı form/kart/tablo/modal
      stilleri.
- [x] 9 template dosyasındaki **tüm 31 inline `style="..."`** kaldırıldı — ya
      utility class'a (`.mt-4`, `.hidden`, `.select-inline` vb.) ya da anlamlı bir
      component class'ına taşındı. `display:none` toggle'ları JS'te
      `classList.toggle('hidden')` haline getirildi (`!important` ile CSS
      display tipini ezmeden gizleme).
- [x] Nav bar artık aktif sayfayı vurguluyor (`data-nav` + prefix eşleşmesi, ör.
      `/stocks/ASELS` → "Hisseler" vurgulu kalır).
- [x] **Dashboard'ın asıl dağınıklık kaynağı** düzeltildi: önceden 11 piyasa + 8
      makro kartı (19 kart) eşit ağırlıkta art arda diziliyordu. Artık 6 "öne
      çıkan" enstrüman (BIST100, USD/TRY, altın, S&P500, BTC, DXY) üstte, geri
      kalanı "Tüm enstrümanları göster" ile açılan ayrı bir bölümde. Canlı
      doğrulandı: 12 enstrümandan 6'sı doğru şekilde öne çıkarıldı.
- [x] Ölü `/news` nav linki kaldırıldı (hiç route'u yoktu), yerine `/stocks` ve
      `/backtest` eklendi.
- Canlı doğrulama: tüm 9 sayfa 200 dönüyor, CSS geçerli (parantez dengeli), sıfır
  inline style kaldı, backend testleri (65/65) UI değişikliğinden etkilenmedi.

### 5.3.2 SSE ile Canlı Veri Güncelleme (kullanıcı talebi: "veri çek butonuna
tıklanınca f5 e basmasam bile veri çekildikçe ilgili yerler dolmalı")

Önceki durum: `POST /api/ingest/run` senkron çalışıyordu — dashboard.html tek bir
isteğin bitmesini bekleyip sonra 4 ayrı `GET` çağırıyordu, kullanıcı ilerlemeyi
görmüyordu.

- [x] `app/api/routes_dashboard.py`: yeni `GET /api/ingest/stream` — generator +
      `StreamingResponse(media_type="text/event-stream")`. Fiyat → makro → haber →
      uyarı sırasıyla aynı iş akışını çalıştırır (`/api/ingest/run` ile aynı), ama
      her aşama bitince ayrı bir SSE event'i (`data: {"stage": ..., ...}\n\n`)
      yollar. `POST /api/ingest/run` **kaldırılmadı** — geriye uyumluluk için
      korunuyor, dashboard.html artık onun yerine SSE kullanıyor.
- [x] `app/templates/dashboard.html`: `runIngest()` artık `EventSource` açıyor,
      her `onmessage`'da gelen aşamaya göre ilgili DOM bölümünü (piyasa/makro/
      haber/uyarı kartları) hemen tazeliyor — kullanıcı F5'e basmadan veri
      çekildikçe ekranın doldurulduğunu görüyor.
- [x] 3 yeni test (`test_ingest_stream.py`): SSE event sırasının doğruluğu
      (`prices → macro → news → alerts → done`), tüm kaynaklar başarısız olsa
      bile akışın tamamlanması, `/api/ingest/run`'ın geriye uyumlu çalışmaya
      devam ettiği — ingest fonksiyonları mock'lanarak (gerçek ağ çağrısı yok).
- [x] Canlı doğrulama: gerçek veri çekimiyle SSE akışı `curl -N` ile izlendi —
      5 event doğru sırada geldi (piyasa 11/11, makro 8/8, haber 15/16, 1 yeni
      uyarı, done), `Content-Type: text/event-stream` doğrulandı, `/api/ingest/run`
      geriye uyumlu çalışmaya devam ettiği doğrulandı.

**Geri alındı (SSE → düz POST):** SPA'ya taşındıktan sonra `EventSource` +
Vite proxy kombinasyonu kırılgan çıktı — akış birkaç saniyeyi geçince (fiyat
aşaması ~7 sn) `onerror` tetikleniyor, `useIngest` mutation'ı reddediliyor
("Veri çekme akışı kesildi"), ve akış ilk aşamadan sonra kesildiği için
**haberler ve makro hiç yüklenmiyordu** (kullanıcı: "veri çek diyorum haberler
gelmiyor"). Çözüm:
- `GET /api/ingest/stream` **kaldırıldı**. `POST /api/ingest/run` tek yol; artık
  düz sayaç alanları döner (`price_rows_written`, `news_sources_ok`, …) ki panel
  "✓ Güncellendi" mesajını doğrudan gösterebilsin.
- `useIngest` artık `api.post("/api/ingest/run")` — ~30-60 sn spinner, bitince
  `qc.invalidateQueries()` ile tüm bölümler tek seferde tazelenir. Aşama aşama
  dolma kayboldu ama güvenilirlik kazanıldı (panelde "…30-60 saniye sürebilir"
  uyarısı var).
- `test_ingest_stream.py` → `test_ingest_run.py`: düz sayaç alanları, kısmi
  başarı (bazı kaynaklar `ok=False`), ve her kategori için `IngestLog` satırı
  yazıldığının doğrulanması.
- Ayrıca: zamanlanmış işler (`run_ingest_job`, `run_daily_briefing_job`) veri
  çekiyordu ama `IngestLog` satırı yazmıyordu — scheduler çalışsa bile panelin
  "veri durumu" çubuğu eski tarih gösteriyordu. `scheduler._run_ingest` artık her
  kategori için `record_ingest` çağırıyor.

### 5.3.3 Kapsamlı Görsel Yenileme (kullanıcı talebi: "arayüzü daha kaliteli ve
animasyonlu olmalı")

Önceki durum (§5.3.1'de sadeleştirilmişti ama): hâlâ sıfır animasyon
(`@keyframes` yok), tek grafik (portfolio'daki doughnut), dark-only tema, tek
media query (640px, sadece news-item), 7 template'te tekrarlanan `escapeHtml`/
`fmtChange`/`fmtNum`/`timeAgo` tanımları.

- [x] **DRY refactor**: yeni `app/static/js/utils.js` — `escapeHtml`,
      `fmtChange`, `fmtNum`, `timeAgo`, `animateNumber` (sayı sayacı),
      `flashUpdate` (canlı güncelleme vurgusu). `base.html` her sayfadan önce
      yüklüyor (bundler yok, global fonksiyonlar). 7 template'ten tekrarlanan
      tanımlar silindi, davranış değişmedi.
- [x] Design token genişletmesi (`:root`): `--shadow-sm/md`, `--panel-2`,
      `--gradient-accent/pos/neg`, `--dur-fast/base/slow`. `prefers-reduced-motion`
      desteği (erişilebilirlik — animasyonlar otomatik kapanır).
- [x] Responsive: 900px ve 640px breakpoint'leri genişletildi (`.cards` grid
      daralması, `.topbar`/`nav` dikey düzene geçiş, `.stance-header` dikey
      düzen) — önceki tek media query'nin üstüne.
- [x] Animasyonlar: `@keyframes fadeInUp` (kart girişleri), `@keyframes
      flashHighlight` (SSE ile güncellenen bölümlerde `.flash-update` class'ı —
      dashboard.html'in `runIngest()`'i her aşamada ilgili konteynere bu
      class'ı ekliyor), buton `:active` scale efekti.
- [x] **Chart.js sparkline/grafik** (CDN zaten `portfolio.html`'de vardı, aynı
      pinned versiyon `dashboard.html`/`stock_detail.html`/`fund_detail.html`'e
      de eklendi):
      - `routes_dashboard.py::market_summary()` her enstrüman için son 14
        günlük kapanış serisini (`sparkline`) döner; dashboard'daki her piyasa
        kartına 84x30px mini line chart gömülü.
      - `routes_stocks.py`/`routes_funds.py::*_detail()` son ~6 aylık
        (`price_history`) kapanış serisini döner; hisse/fon detay sayfasında
        büyük bir fiyat grafiği (`price-chart` canvas) gösteriliyor.
- [x] AL/TUT/SAT rozetinin (§5.1.4) nihai görsel iyileştirmesi: `.action-badge`
      giriş animasyonu, `guclu` varyantı için ayrı vurgu.
- [x] Canlı doğrulama: tüm 7 sayfa (`/`, `/stocks`, `/funds`, `/portfolio`,
      `/analysis`, `/backtest`, `/settings`) + statik dosyalar (`utils.js`,
      `style.css`) 200 dönüyor; gerçek veriyle `market-summary`'de 14 elemanlı
      `sparkline` dizisi ve hisse detayında 180 elemanlı `price_history` dizisi
      doğrulandı; Chart.js CDN ve grafik render kodunun sayfalarda mevcut
      olduğu doğrulandı. Tam test paketi: 101/101 geçti (backend davranışı
      değişmedi, bu tur büyük ölçüde frontend/CSS/JS).

### 5.4 Fonksiyonel Olmayan Gereksinimler
- **Gizlilik:** Tüm portföy/veri localde SQLite'ta. Dışarı sadece: veri sağlayıcı API çağrıları
  (portföy içeriği gönderilmez) ve LLM sentez çağrısı (portföy özeti gönderilir — kullanıcı
  ayarlardan "portföyü LLM'e gönderme" seçeneğiyle kapatabilir, o zaman anonim varlık-sınıfı
  dağılımı gönderilir).
- **Dayanıklılık:** Bir kaynak hata verirse loglanır, diğerleri çalışır, rapor "X verisi
  alınamadı" notuyla üretilir.
- **Rate limit saygısı:** Her sağlayıcı için throttle + exponential backoff + local cache
  (aynı veriyi tekrar çekme).
- **Offline mod:** İnternet yoksa son çekilen veriyle çalışır, "veri N saat eski" uyarısı.
- **Loglama:** Yapılandırılmış log (structlog), `logs/` altında.
- **Test:** Kritik modüller için pytest — özellikle analiz motoru kuralları ve veri parse.
- **Performans:** Tam veri çekme + rapor üretimi < 2 dk (LLM hariç).

---

## 6. Teknoloji Yığını

| Katman | Seçim | Gerekçe |
|---|---|---|
| Dil | Python 3.11+ (mevcut ortam: 3.11.9) | Finans/veri ekosistemi |
| Web framework | FastAPI | Async, Pydantic, otomatik docs |
| ASGI server | Uvicorn | Standart |
| DB | SQLite + SQLModel | Sıfır kurulum, tek dosya, ORM |
| Migration | Alembic (veya basit `create_all` + versiyonlu init) | Şema evrimi |
| Scheduler | APScheduler | In-process cron, ekstra servis yok |
| Piyasa verisi | yfinance, requests (Stooq/EVDS/FRED/CoinGecko), pandas | — |
| Teknik göstergeler | pandas + `ta` kütüphanesi | RSI/MACD/MA — `pandas-ta` PyPI'da bakımsız/kurulamıyor, `ta` tercih edildi |
| Haber | feedparser (RSS), httpx (async), beautifulsoup4 (gerekirse) | — |
| LLM | anthropic (Claude API) — Sonnet sentez, Haiku sınıflama | Kullanıcı Claude ekosisteminde |
| Frontend | HTML + Alpine.js + Chart.js + Pico.css/Tailwind CDN | Build yok, hafif |
| Config | pydantic-settings + `.env` | API anahtarları |
| Loglama | structlog | Yapılandırılmış |
| Test | pytest, pytest-asyncio, respx (HTTP mock) | — |
| Kod kalite | ruff (lint+format), mypy (opsiyonel) | — |
| Paketleme | uv veya pip + `pyproject.toml` | Modern |
| Çalıştırma | `python -m app` → tarayıcıyı otomatik aç (`localhost:8000`) | Tek komut |

> **Not (Streamlit alternatifi):** Streamlit çok daha az kodla dashboard verir ama:
> (a) scheduler / arka plan işleri Streamlit'te zahmetli, (b) özelleştirme sınırlı,
> (c) çok sayfalı karmaşık UI için uygun değil. Bu proje bir "veri + zamanlanmış iş +
> LLM + zengin UI" projesi olduğu için **FastAPI + hafif frontend** daha doğru.
> İsteğe bağlı: hızlı bir prototip için Faz 0'da Streamlit ile 1 günlük POC yapılabilir.

---

## 7. Veri Modeli (SQLite — taslak)

```
instruments        (id, symbol, name, asset_class, currency, data_source, active)
prices             (id, instrument_id, date, open, high, low, close, volume, source)
macro_series       (id, code, name, source, unit)         -- ör. TCMB_POLICY_RATE
macro_observations (id, series_id, date, value)
news_items         (id, source, title, summary, url, published_at, fetched_at,
                    asset_classes[], event_type, importance, direction, cluster_id, raw_hash)
event_clusters     (id, canonical_title, event_type, importance, first_seen, source_count)
portfolio_positions(id, instrument_id | manual_label, asset_class, quantity, avg_cost,
                    currency, opened_at, notes)
analyses           (id, created_at, type[daily|manual], trigger,
                    deterministic_json, llm_json, markdown_report, model_used,
                    input_tokens, output_tokens, cost_estimate)
settings           (key, value)                            -- watchlist, schedule, flags
api_usage          (id, provider, endpoint, ts, tokens, cost, status)
disclaimer_ack     (id, accepted_at, version)
```

---

## 8. Proje Yapısı (taslak)

```
ekonomik-danisman/
├── PLAN.md                    # bu dosya
├── README.md
├── DISCLAIMER.md              # tam yasal metin
├── LICENSE                    # (öneri: özel/kapalı — dağıtım amaçlanmıyor; veya MIT + güçlü disclaimer)
├── pyproject.toml
├── .env.example               # API anahtarları şablonu (EVDS_KEY, FRED_KEY, FINNHUB_KEY, ANTHROPIC_API_KEY...)
├── .gitignore                 # .env, *.db, logs/, __pycache__
├── app/
│   ├── __main__.py            # uvicorn başlat + tarayıcı aç
│   ├── main.py                # FastAPI app, router mount
│   ├── config.py              # pydantic-settings
│   ├── db.py                  # engine, session, init
│   ├── models.py              # SQLModel tabloları
│   ├── api/
│   │   ├── routes_dashboard.py
│   │   ├── routes_portfolio.py
│   │   ├── routes_news.py
│   │   ├── routes_analysis.py
│   │   └── routes_settings.py
│   ├── ingestion/
│   │   ├── base.py            # DataSource ABC (soyutlama — ücretsiz/ücretli değişimi buradan)
│   │   ├── market_yfinance.py
│   │   ├── market_stooq.py
│   │   ├── macro_evds.py
│   │   ├── macro_fred.py
│   │   ├── crypto_coingecko.py
│   │   ├── news_rss.py
│   │   ├── news_finnhub.py
│   │   └── registry.py        # aktif kaynakları config'ten kur
│   ├── analysis/
│   │   ├── indicators.py      # RSI, MACD, MA, ATR
│   │   ├── macro_regime.py    # faiz yönü, getiri eğrisi, reel faiz
│   │   ├── correlations.py    # DXY/altın, petrol/TR vb.
│   │   ├── event_extraction.py# haber → sınıflama (Faz 2)
│   │   ├── llm_synthesis.py   # Claude sentez (Faz 2)
│   │   ├── prompts.py         # prompt şablonları + JSON şema
│   │   └── report.py          # markdown rapor üretimi + disclaimer sarma
│   ├── scheduler.py           # APScheduler işleri
│   ├── static/                # css, js (Alpine, Chart.js)
│   └── templates/             # Jinja2 sayfalar
├── tests/
│   ├── test_indicators.py
│   ├── test_macro_regime.py
│   ├── test_news_parse.py
│   └── test_report_disclaimer.py   # her raporda disclaimer var mı
├── data/                      # SQLite dosyası (gitignore)
└── logs/
```

---

## 9. Yol Haritası & Tahmini Efor

| Aşama | İçerik | Tahmini |
|---|---|---|
| **Faz 0** | Repo init, iskelet, config, DB şema, `.env.example`, disclaimer dosyaları, README | 0.5 gün |
| **Faz 1a** | Piyasa + makro + kripto ingestion + cache + SQLite yazma | 1–2 gün |
| **Faz 1b** | RSS haber ingestion + de-dup + saklama | 1 gün |
| **Faz 1c** | Deterministik analiz motoru (göstergeler + makro rejim + korelasyon) + testler | 1–2 gün |
| **Faz 1d** | Portföy modülü + değerleme | 1 gün |
| **Faz 1e** | Frontend: dashboard + portföy + haberler + rapor sayfaları | 2–3 gün |
| **Faz 1f** | Scheduler + günlük brifing + manuel tetik + disclaimer modal | 1 gün |
| **→ Faz 1 MVP tamamlanır** | Çalışan, LLM'siz sistem | **~9–13 gün** |
| **Faz 2a** | Olay çıkarma + haber kümeleme | 1–2 gün |
| **Faz 2b** | Claude API sentez + JSON şema + izlenebilirlik + maliyet takibi | 2–3 gün |
| **Faz 2c** | Kişiselleştirilmiş rapor + olay takvimi + rapor geçmişi | 1–2 gün |
| **→ Faz 2 tamamlanır** | Tam özellikli danışman | **+4–7 gün** |
| **Faz 3** | Backtest, uyarılar, bildirimler, ücretli kaynaklar, senaryo analizi | İhtiyaca göre |

---

## 10. Riskler ve Azaltımlar

| Risk | Etki | Azaltım |
|---|---|---|
| Ücretsiz veri kaynağı bozulur/kapanır (yfinance, borsapy) | Veri kesintisi | Çoklu kaynak + `DataSource` soyutlaması + Stooq/EVDS yedek + "veri eski" uyarısı |
| TCMB EVDS URL/format tekrar değişirse kırılır (2026'da bir kez değişti, §3.1.1) | TR-özel makro veri (politika faizi, TÜFE) kesintiye uğrar | USD/TRY zaten yfinance/Stooq'tan da geliyor (yedek); kesintide "veri eski" uyarısı gösterilir, sistemin geri kalanı çalışmaya devam eder. Referans: `borsapy` kütüphanesinin kaynak kodu (aynı sorunu çözmüş) |
| Sırla ilgili işlem hatası: `.env.example`'a bir kez gerçek API anahtarı girilip commit edildi | Anahtar geçmiş git commit'inde ifşa oldu (private repo) | Şablon değerlere geri döndürüldü; kullanıcıya EVDS/FRED anahtarlarını yenilemesi (rotate) önerildi. İleride: `.env.example`'a gerçek değer girilmemesi hatırlatması / pre-commit kontrolü değerlendirilebilir |
| RSS başlık-only → sığ analiz | Tavsiye kalitesi düşer | Çok kaynak (aynı olay çok açıdan) + BIST hisseleri için KAP resmi bildirimleri (§5.1.1, Finnhub yerine) + Faz 3'te ücretli seçenek |
| LLM halüsinasyonu / aşırı güven | Yanlış yönlendirme | Deterministik zeminleme + "sadece veriye dayan" prompt + her madde izlenebilir + kesin dil yasak + karşı-senaryo zorunlu |
| Yasal sorumluluk | Hukuki risk | Güçlü disclaimer (modal + her rapor + dosya) + tek kullanıcı/local + "yatırım tavsiyesi değildir" her yerde + SPK atfı |
| API maliyeti kontrolsüz büyür | Beklenmedik fatura | Token sayacı + aylık limit ayarı (`BudgetExceeded` ile otomatik durur) + Haiku ucuz model (sınıflama) + Sonnet (sentez, günde sınırlı) — ApiUsage tablosu + `/api/analysis/usage/summary` ile canlı takip |
| `client.messages.parse()` SDK yardımcısı karmaşık/nested şemalarda kesik JSON üretebiliyor (Faz 2'de canlı testte tespit edildi, §5.2) | LLM sentezi sessizce/yanlış başarısız olabilir | `structured_output.py`: şema özyinelemeli olarak strict (`additionalProperties: false` her nested objede) hale getirilip `messages.create()` + elle Pydantic doğrulama kullanılıyor; bu, hem event_extraction hem llm_synthesis'te uygulandı ve canlı testte doğrulandı |
| Rate limit / IP ban | Veri çekilemez | Throttle + backoff + cache + gece toplu çekim |
| Kur/BIST intraday verisi yetersiz (ücretsiz) | Gün içi analiz zayıf | Faz 1'de günlük kapanış yeterli; intraday Faz 3 (Twelve Data / ücretli) |
| Aşırı mühendislik / kapsam kayması | Proje bitmez | Katı faz disiplini — Faz 1 MVP LLM'siz bitmeden Faz 2'ye geçme |

---

## 11. Kararlar (netleşti — 2026-08-31)

1. **Veri kaynağı seti:** ✅ **Tamamen ücretsiz yığın** (Bölüm 3.3). yfinance + Stooq + TCMB EVDS
   + FRED + CoinGecko + Finnhub (ücretsiz) + geniş RSS ağı. Ücretli kaynaklar Faz 3'e ertelendi,
   mimari `DataSource` soyutlamasıyla ileride eklenebilir kalacak.
2. **LLM modeli & bütçe:** ✅ **Aylık ~$3–10 API maliyeti kabul edildi.** Sonnet sentez + Haiku
   sınıflama. Token sayacı + aylık limit ayarı yine de eklenecek.
3. **LICENSE:** ✅ **All rights reserved** (özel/kapalı). Dağıtım amaçlanmıyor.
4. **Repo görünürlüğü:** ✅ **Private.**
5. **Sabah brifingi saati:** Varsayılan **08:30 TSİ**, ayarlardan değiştirilebilir.
6. **İzlenecek başlangıç enstrüman listesi:** Makul bir varsayılan liste ile başlanacak
   (XU100, USD/TRY, EUR/TRY, gram altın, ons altın, Brent, BTC, ETH, S&P500, Nasdaq100,
   US10Y, DXY), kullanıcı ayarlardan düzenler.
7. **Faz 0 Streamlit POC:** Yapılmayacak — doğrudan FastAPI ile başlanacak.

---

## Ek A — RSS Kaynak Listesi (Faz 1b'de uygulandı, canlı doğrulandı)

Aşağıdaki 16 kaynak `app/ingestion/news_rss.py` içinde tanımlı ve 2026-08-31'de canlı
çalıştırmada tamamı başarıyla veri döndürdü. İlk taslakta yer alan bazı adaylar (Reuters'ın
genel RSS'i — 404, Financial Times, The Economist, Fed/ECB basın bültenleri, BigPara,
GDELT) ya feed'i kaldırmış ya da doğrudan RSS sunmuyor; bunlar kapsam dışı bırakıldı veya
Faz 2/3'e ertelendi (aşağıda not edildi).

**Global / İngilizce:**
- BBC Business, BBC World
- CNBC Top News, CNBC Markets
- MarketWatch Top Stories
- Yahoo Finance
- Investing.com (Economy, Forex, Commodities)

**Türkiye:**
- Anadolu Ajansı (Ekonomi)
- Bloomberg HT
- Dünya Gazetesi
- Investing.com Türkçe

**Kripto:**
- CoinDesk
- Cointelegraph

**Jeopolitik / genel:**
- Al Jazeera

**Ertelendi / kapsam dışı:**
- Reuters genel RSS'i artık yayınlanmıyor (404) — Reuters kapsamı diğer kaynaklarda
  (BBC, CNBC, Investing.com) alıntılanan haberlerle dolaylı olarak var.
- Financial Times, The Economist: RSS'leri paywall'lı/kısıtlı, kapsam dışı bırakıldı.
- Fed/ECB basın bültenleri, TCMB duyuruları, BIST/KAP bildirimleri: RSS formatında
  sunulmuyor — Faz 2/3'te ayrı scraper/duyuru API'si olarak değerlendirilebilir.
- GDELT: PLAN.md § 4.3'te zaten Faz 2/3 olarak planlanmıştı, değişmedi.

> Not: `app/ingestion/news_rss.py` her feed'i bağımsız try/except ile çeker — biri
> kaldırılır/bozulursa diğerleri etkilenmez, sadece o kaynağın sonucu `ok:false` döner.

---

## Ek B — Örnek LLM Sentez Çıktı Şeması (JSON)

```json
{
  "generated_at": "2026-08-31T08:30:00+03:00",
  "disclaimer": "Bu bir yatırım tavsiyesi değildir. ...",
  "market_regime": {
    "summary": "...",
    "fed_path": "indirim eğilimi",
    "tcmb_path": "...",
    "yield_curve": "normalleşiyor",
    "risk_sentiment": "nötr-pozitif"
  },
  "asset_class_views": [
    {
      "asset_class": "BIST",
      "outlook": "temkinli",
      "confidence": "orta",
      "drivers": ["...", "..."],
      "risks": ["...", "..."],
      "counter_scenario": "...",
      "sources": ["news_id:123", "macro:TCMB_POLICY_RATE"]
    }
  ],
  "portfolio_observations": [
    {
      "position": "THYAO",
      "observation": "...",
      "relevant_events": ["cluster_id:45"],
      "risk_note": "..."
    }
  ],
  "watch_calendar": [
    {"date": "2026-09-18", "event": "Fed FOMC kararı", "relevance": "yüksek"}
  ],
  "uncertainty_note": "RSS başlık verisiyle çalışıldığı için ... sınırlıdır.",
  "data_gaps": ["BIST intraday verisi yok"]
}
```

---

*Sonraki adım: Bölüm 11'deki açık kararlar netleştirilince Faz 0 (repo init + iskelet) başlar.*
