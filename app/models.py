"""SQLModel tabloları — bkz. PLAN.md Bölüm 7 (Veri Modeli).

Tüm veri localde tek bir SQLite dosyasında (data/app.db) tutulur.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from sqlalchemy import Index
from sqlmodel import Field, SQLModel


class AssetClass(str, Enum):
    BIST = "bist"
    FX = "fx"
    COMMODITY = "commodity"
    GLOBAL_EQUITY = "global_equity"
    CRYPTO = "crypto"
    RATE_BOND = "rate_bond"
    FUND = "fund"  # TEFAS fonları — para piyasası, borçlanma, döviz/Eurobond vb.


class Instrument(SQLModel, table=True):
    """İzlenen enstrüman (hisse, endeks, döviz çifti, emtia, kripto, fon...)."""

    id: int | None = Field(default=None, primary_key=True)
    symbol: str = Field(index=True, unique=True)
    name: str
    asset_class: AssetClass
    currency: str = "TRY"
    data_source: str = "yfinance"  # yfinance | stooq | evds | fred | coingecko | borsapy | tefas
    active: bool = True


class Price(SQLModel, table=True):
    """Günlük OHLCV kaydı — enstrüman + gün başına EN FAZLA bir satır.

    `UNIQUE(instrument_id, date)`: geçmişte dedup mantığı olmadan yapılan çekimler
    aynı gün için birden çok satır biriktirip tüm göstergeleri bozmuştu (bkz.
    app/analysis/price_series.py). Bu kısıt tekrarı DB seviyesinde engeller;
    ingestion tarafı da `date`'i güne normalize edip mevcut günü atlar."""

    __table_args__ = (
        Index("uq_price_instrument_day", "instrument_id", "date", unique=True),
    )

    id: int | None = Field(default=None, primary_key=True)
    instrument_id: int = Field(foreign_key="instrument.id", index=True)
    date: datetime = Field(index=True)
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    volume: float | None = None
    source: str = ""


class MacroSeries(SQLModel, table=True):
    """Makro gösterge tanımı — ör. TCMB_POLICY_RATE, FED_FUNDS_RATE, CPI_TR."""

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str
    source: str  # evds | fred
    unit: str = ""


class MacroObservation(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    series_id: int = Field(foreign_key="macroseries.id", index=True)
    date: datetime = Field(index=True)
    value: float


class NewsItem(SQLModel, table=True):
    """RSS / haber API'sinden çekilen tekil haber kaydı."""

    id: int | None = Field(default=None, primary_key=True)
    source: str
    title: str
    summary: str = ""
    url: str = Field(index=True)
    published_at: datetime | None = None
    fetched_at: datetime = Field(default_factory=datetime.utcnow)
    asset_classes: str = ""  # virgülle ayrılmış AssetClass değerleri (Faz 2'de doldurulur)
    event_type: str = ""  # faiz | enflasyon | jeopolitik | sirket | diger (Faz 2)
    importance: int = 0  # 0-3 (Faz 2)
    direction: str = ""  # pozitif | negatif | notr (Faz 2)
    cluster_id: int | None = Field(default=None, foreign_key="eventcluster.id")
    raw_hash: str = Field(index=True, unique=True)  # de-dup için (title+url hash)


class EventCluster(SQLModel, table=True):
    """Aynı olayı bildiren birden çok haberin kümelendiği kayıt (Faz 2)."""

    id: int | None = Field(default=None, primary_key=True)
    canonical_title: str
    event_type: str = ""
    importance: int = 0
    first_seen: datetime = Field(default_factory=datetime.utcnow)
    source_count: int = 1


class PortfolioPosition(SQLModel, table=True):
    """Kullanıcının portföy pozisyonu.

    quantity/avg_cost, Transaction kayıtlarından otomatik hesaplanır (bkz.
    app/api/routes_portfolio.py — recompute_position_from_transactions). Elle
    değiştirilmemeli; API artık pozisyon güncellemesini BUY/SELL işlemi ekleyerek
    yapıyor (Faz 1d'deki doğrudan PATCH miktar/maliyet akışının yerini aldı)."""

    id: int | None = Field(default=None, primary_key=True)
    instrument_id: int | None = Field(default=None, foreign_key="instrument.id")
    manual_label: str = ""  # instrument eşleşmiyorsa serbest metin
    asset_class: AssetClass
    quantity: float
    avg_cost: float
    currency: str = "TRY"
    opened_at: datetime | None = None
    notes: str = ""


class TransactionType(str, Enum):
    BUY = "buy"
    SELL = "sell"


class Transaction(SQLModel, table=True):
    """Bir pozisyona ait tekil alım/satım kaydı — gerçek bir işlem defteri.

    PortfolioPosition.quantity/avg_cost bu kayıtlardan hesaplanır (ağırlıklı
    ortalama maliyet yöntemi — satışlar maliyeti değiştirmez, yalnızca miktarı
    azaltır ve realized_pnl üretir)."""

    id: int | None = Field(default=None, primary_key=True)
    position_id: int = Field(foreign_key="portfolioposition.id", index=True)
    type: TransactionType
    quantity: float
    price: float  # birim başına işlem fiyatı
    executed_at: datetime = Field(default_factory=datetime.utcnow)
    notes: str = ""


class Analysis(SQLModel, table=True):
    """Üretilen bir analiz/rapor kaydı — deterministik + (varsa) LLM sentezi."""

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    type: str = "manual"  # daily | manual
    trigger: str = ""
    deterministic_json: str = ""
    llm_json: str = ""
    markdown_report: str = ""
    model_used: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_estimate: float = 0.0


class Setting(SQLModel, table=True):
    """Basit key-value ayar deposu (watchlist, RSS listesi, schedule flag'leri...)."""

    key: str = Field(primary_key=True)
    value: str = ""


class ApiUsage(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    provider: str
    endpoint: str = ""
    ts: datetime = Field(default_factory=datetime.utcnow, index=True)
    tokens: int = 0
    cost: float = 0.0
    status: str = "ok"


class AlertType(str, Enum):
    PRICE_MOVE = "price_move"          # bir enstrüman günlük %X'in üzerinde hareket etti
    MACRO_THRESHOLD = "macro_threshold"  # VIX eşik aştı, yeni faiz kararı geldi, getiri eğrisi durumu değişti
    PORTFOLIO_NEWS = "portfolio_news"    # portföydeki bir enstrümanla ilgili önemli haber/KAP bildirimi


class Alert(SQLModel, table=True):
    """Kural motorunun ürettiği tekil bir uyarı kaydı — PLAN.md § 5.3 "Kural tabanlı
    uyarılar". Aynı olayın tekrar tekrar uyarı üretmemesi için dedup_key unique'tir
    (ör. "price_move:USDTRY=X:2026-08-31", "portfolio_news:cluster:42")."""

    id: int | None = Field(default=None, primary_key=True)
    type: AlertType
    title: str
    detail: str = ""
    severity: int = 1  # 1=bilgi, 2=önemli, 3=kritik
    instrument_id: int | None = Field(default=None, foreign_key="instrument.id")
    related_url: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    read_at: datetime | None = None
    dedup_key: str = Field(index=True, unique=True)


class IngestLog(SQLModel, table=True):
    """Bir veri kategorisi (prices | macro | news | alerts | analysis) için son
    çekme/güncelleme kaydı. "Bu veri en son ne zaman güncellendi?" sorusuna cevap
    verir — her endpoint kendi kategorisinin son IngestLog'unu döner.

    Her başarılı ingest sonunda o kategori için YENİ bir satır eklenir (geçmiş
    kalır, istatistik/teşhis için). UI genelde yalnızca en sonuncuyu gösterir."""

    id: int | None = Field(default=None, primary_key=True)
    category: str = Field(index=True)  # prices | macro | news | alerts | analysis
    ran_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    rows_written: int = 0        # eklenen + güncellenen satır
    sources_ok: int = 0
    sources_total: int = 0
    detail: str = ""             # serbest kısa açıklama


class DisclaimerAck(SQLModel, table=True):
    """Kullanıcının ilk açılışta yasal uyarıyı kabul ettiğinin kaydı."""

    id: int | None = Field(default=None, primary_key=True)
    accepted_at: datetime = Field(default_factory=datetime.utcnow)
    version: str = "1"
