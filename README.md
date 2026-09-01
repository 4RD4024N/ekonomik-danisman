# Ekonomik Danışman

> ⚠️ **Bu yazılım yatırım tavsiyesi değildir.** Yalnızca bilgilendirme ve kişisel
> araştırma amaçlıdır. Ayrıntılar için [DISCLAIMER.md](DISCLAIMER.md) dosyasına bakın.

Türkiye ve dünya gündemini (merkez bankası kararları, makro veriler, büyük şirket
hareketleri, jeopolitik/sosyolojik olaylar) ve piyasa verilerini (BIST, döviz, altın/emtia,
global hisseler, kripto, faiz/tahvil) tek bir yerde toplayıp; deterministik göstergeler ile
LLM destekli sentezi birleştiren, **localde çalışan** kişisel bir piyasa değerlendirme
uygulaması.

Detaylı mimari, veri kaynağı kararları, analiz motoru tasarımı ve yol haritası için:
**[PLAN.md](PLAN.md)**.

## Durum

Faz 0 — proje iskeleti. Bkz. `PLAN.md` § 9 (Yol Haritası).

## Mimari

- **Backend:** FastAPI — yalnızca JSON API (`/api/*`) + disclaimer akışı. `app/`
- **Frontend:** Vite + React + TypeScript SPA, shadcn/ui + Tailwind. `frontend/`
  Build çıktısı `app/static_frontend/`'e yazılır; backend onu tek origin'den servis eder,
  `/api` dışı tüm yollar client-side routing'e düşer.

## Kurulum

```bash
# 1) Python
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
cp .env.example .env              # .env içine API anahtarlarınızı girin (hepsi opsiyonel)

# 2) Frontend (Node 20+ gerekir)
cd frontend
npm install
npm run build                     # -> app/static_frontend/
cd ..
```

## Çalıştırma

```bash
python -m app
```

`http://127.0.0.1:8000` açılır. İlk açılışta yasal uyarı ekranı gösterilir ve kabul
edilmeden panele geçilemez.

### Geliştirme (canlı yeniden yükleme)

İki terminal:

```bash
# Terminal 1 — API
python -m app

# Terminal 2 — Vite dev sunucusu (http://localhost:5173, /api -> :8000 proxy)
cd frontend && npm run dev
```

Arayüzde değişiklik yaptıktan sonra `npm run build` çalıştırmadan `python -m app`
tek başına eski (veya hiç) derlemeyi gösterir — bu durumda açıklayıcı bir uyarı verilir.

## Test

```bash
pytest                        # backend (API + analiz motorları)
cd frontend && npm test       # frontend (sayfa render smoke + hook testleri, Vitest)
```

## Bakım betikleri

```bash
# Price tablosundaki çift günleri temizle + UNIQUE(instrument_id, date) uygula
# (dedup mantığı eklenmeden önceki çekimler aynı günü birden çok kez yazmış olabilir;
#  bu tüm göstergeleri ve backtest'i bozar). İdempotent, --dry-run destekler.
python -m scripts.dedupe_prices --dry-run
python -m scripts.dedupe_prices
```

## Lab — görünüm motoru karşılaştırma

`/lab` sayfası, farklı AL/TUT/SAT skorlama yöntemlerini geçmiş fiyat verisi üzerinde
**walk-forward + zaman-serisi k-fold** ile karşılaştırır (look-ahead yok): her motor,
geçmişteki her gün o güne kadarki veriyle bir görünüm üretir; sonra N gün sonraki
gerçek getiriye bakılır. Kazanan motor aktif yapılabilir ve tüm rozetleri besler.
Motorlar: `baseline`, `weighted`, `expanded`, `regime_aware`, `mean_reversion`,
`trend_gated`, `adaptive`, `news_aware`, `ensemble` (bkz. `app/analysis/scoring/`).

⚠️ Geçmiş isabet gelecek performansı garanti etmez; sonuçlar mevcut (sınırlı) fiyat
geçmişine ve dönemin piyasa rejimine bağlıdır.

## Gizlilik

Tüm veriler (portföy, geçmiş raporlar) yalnızca `data/app.db` içinde, localde tutulur.
Dışarıya giden tek trafik: piyasa/haber veri sağlayıcılarına yapılan API çağrıları ve
(Faz 2'de) Claude API'ye yapılan analiz sentezi çağrısıdır. Portföyün Claude API'ye
gönderilip gönderilmeyeceği `.env` üzerinden (`SEND_PORTFOLIO_TO_LLM`) kontrol edilir.

## Lisans

Özel / tüm hakları saklıdır. Bkz. [LICENSE](LICENSE). Dağıtım amaçlanmamıştır.
