"""RSS haberlerini SQLite'a yazan orkestrasyon katmanı — Faz 1b.

De-dup: kaynak+başlık+url'in SHA-256 hash'i (raw_hash, unique index) ile yapılır.
Aynı haberin farklı feed'lerde tekrar görünmesi (ör. hem AA hem Bloomberg HT aynı
Reuters haberini paylaşırsa) burada TEK bir kayıt olarak tutulmaz — her kaynağın
kendi kaydı olur; olay bazlı kümeleme (aynı olay = tek kayıt) Faz 2'nin işi
(EventCluster, bkz. app/models.py).
"""

from __future__ import annotations

import hashlib

import structlog
from sqlmodel import Session, select

from app.ingestion.base import FetchResult
from app.ingestion.news_rss import FEEDS, fetch_feed
from app.models import NewsItem

log = structlog.get_logger()


def _hash_item(source: str, title: str, url: str) -> str:
    raw = f"{source}|{title}|{url}".encode()
    return hashlib.sha256(raw).hexdigest()


def ingest_all_news(session: Session, feeds: dict[str, str] | None = None) -> dict[str, FetchResult]:
    """Tüm RSS feed'lerini çeker, yeni haberleri SQLite'a yazar (var olanları atlar)."""
    feeds = feeds if feeds is not None else FEEDS
    results: dict[str, FetchResult] = {}

    for source_name, url in feeds.items():
        raw_items = fetch_feed(source_name, url)
        if not raw_items:
            results[source_name] = FetchResult(source=source_name, ok=False, error="no_data")
            continue

        new_count = 0
        for item in raw_items:
            h = _hash_item(item.source, item.title, item.url)
            existing = session.exec(select(NewsItem).where(NewsItem.raw_hash == h)).first()
            if existing is not None:
                continue
            session.add(
                NewsItem(
                    source=item.source,
                    title=item.title,
                    summary=item.summary,
                    url=item.url,
                    published_at=item.published_at,
                    raw_hash=h,
                )
            )
            new_count += 1
        if new_count:
            session.commit()

        results[source_name] = FetchResult(
            source=source_name,
            ok=True,
            points_fetched=len(raw_items),
            rows_written=new_count,
        )
        log.info("ingest.news_ok", source=source_name, new=new_count, total_in_feed=len(raw_items))

    return results
