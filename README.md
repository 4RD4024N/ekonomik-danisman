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

## Kurulum

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -e ".[dev]"
cp .env.example .env   # sonra .env içine kendi API anahtarlarınızı girin (hepsi opsiyonel)
```

## Çalıştırma

```bash
python -m app
```

Tarayıcı otomatik açılır: `http://127.0.0.1:8000`. İlk açılışta yasal uyarı ekranı
gösterilir ve kabul edilmeden panele geçilemez.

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
