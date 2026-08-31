"""RSS haber ingestion — PLAN.md § 3.2, Ek A.

Geniş bir RSS ağından (global + Türkiye + kripto + jeopolitik) başlık/özet/link
toplar. Her feed bağımsız try/except ile çekilir: biri bozuk/ölü olsa bile diğerleri
etkilenmez (PLAN.md § 5.4 Dayanıklılık). De-dup, kaynak+başlık+url'in hash'i ile
registry katmanında (news_registry.py) yapılır — bu modül yalnızca çekip parse eder.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from time import mktime

import feedparser
import httpx
import structlog

log = structlog.get_logger()

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; EkonomikDanisman/0.1; local)"}


@dataclass(slots=True)
class RawNewsItem:
    source: str
    title: str
    summary: str
    url: str
    published_at: datetime | None


# Kaynak adı -> RSS URL. PLAN.md Ek A'dan seçildi; canlı doğrulanmış (2026-08-31).
# asset_hint: haberin ağırlıklı ilgilendiği varlık sınıfı ipucu (Faz 2 sınıflamasına
# yardımcı olur, şimdilik yalnızca bilgi amaçlı saklanmıyor).
FEEDS: dict[str, str] = {
    # Global — genel ekonomi/piyasa
    "BBC Business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "CNBC Top News": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "CNBC Markets": "https://www.cnbc.com/id/20910258/device/rss/rss.html",
    "MarketWatch Top Stories": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    "Investing.com Economy": "https://www.investing.com/rss/news_14.rss",
    "Investing.com Forex": "https://www.investing.com/rss/news_1.rss",
    "Investing.com Commodities": "https://www.investing.com/rss/news_11.rss",
    # Kripto
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    # Jeopolitik / genel dünya
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    # Türkiye
    "AA Ekonomi": "https://www.aa.com.tr/tr/rss/default?cat=ekonomi",
    "BloombergHT": "https://www.bloomberght.com/rss",
    "Dünya Gazetesi": "https://www.dunya.com/rss",
    "Investing.com Türkiye": "https://tr.investing.com/rss/news.rss",
}


def _parse_published(entry: dict) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        struct = entry.get(key)
        if struct:
            try:
                return datetime.fromtimestamp(mktime(struct))
            except (OverflowError, ValueError):
                continue
    return None


def fetch_feed(source_name: str, url: str, timeout: float = 12.0) -> list[RawNewsItem]:
    """Tek bir RSS feed'i çeker ve parse eder. Hata durumunda [] döner (loglanır)."""
    try:
        resp = httpx.get(url, headers=_HEADERS, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("rss.fetch_failed", source=source_name, url=url, error=str(exc))
        return []

    parsed = feedparser.parse(resp.content)
    if parsed.bozo and not parsed.entries:
        log.warning("rss.parse_failed", source=source_name, url=url, error=str(parsed.get("bozo_exception", "")))
        return []

    items: list[RawNewsItem] = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = (entry.get("summary") or entry.get("description") or "").strip()
        items.append(
            RawNewsItem(
                source=source_name,
                title=title,
                summary=summary,
                url=link,
                published_at=_parse_published(entry),
            )
        )
    return items


def fetch_all_feeds(feeds: dict[str, str] | None = None) -> list[RawNewsItem]:
    """Tüm feed'leri sırayla çeker. Bir feed başarısız olsa bile diğerleri devam eder."""
    feeds = feeds if feeds is not None else FEEDS
    all_items: list[RawNewsItem] = []
    for source_name, url in feeds.items():
        items = fetch_feed(source_name, url)
        log.info("rss.feed_fetched", source=source_name, count=len(items))
        all_items.extend(items)
    return all_items
