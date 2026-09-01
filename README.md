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
pytest
```

## Gizlilik

Tüm veriler (portföy, geçmiş raporlar) yalnızca `data/app.db` içinde, localde tutulur.
Dışarıya giden tek trafik: piyasa/haber veri sağlayıcılarına yapılan API çağrıları ve
(Faz 2'de) Claude API'ye yapılan analiz sentezi çağrısıdır. Portföyün Claude API'ye
gönderilip gönderilmeyeceği `.env` üzerinden (`SEND_PORTFOLIO_TO_LLM`) kontrol edilir.

## Lisans

Özel / tüm hakları saklıdır. Bkz. [LICENSE](LICENSE). Dağıtım amaçlanmamıştır.
