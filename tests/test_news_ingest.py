"""Faz 1b: haber de-dup mantığı testleri (ağ çağrısı yapmadan, RSS modülü mock'lanır)."""

from __future__ import annotations

from datetime import datetime
from unittest.mock import patch

from sqlmodel import Session, SQLModel, create_engine, select

from app.ingestion.news_registry import ingest_all_news
from app.ingestion.news_rss import RawNewsItem
from app.models import NewsItem  # noqa: F401 — tablo kaydı için gerekli


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def test_ingest_deduplicates_same_item_across_runs():
    engine = _make_engine()
    fake_feeds = {"TestSource": "http://example.invalid/rss"}
    items = [
        RawNewsItem(
            source="TestSource",
            title="Test Başlık",
            summary="Özet metni",
            url="http://example.invalid/haber-1",
            published_at=datetime(2026, 8, 31, 10, 0),
        )
    ]

    with patch("app.ingestion.news_registry.fetch_feed", return_value=items):
        with Session(engine) as session:
            result1 = ingest_all_news(session, feeds=fake_feeds)
        assert result1["TestSource"].ok
        assert result1["TestSource"].rows_written == 1  # 1 yeni haber yazıldı
        assert result1["TestSource"].points_fetched == 1  # feed'de 1 haber vardı

        # Aynı haber tekrar çekilirse yeni kayıt eklenmemeli.
        with Session(engine) as session:
            result2 = ingest_all_news(session, feeds=fake_feeds)
        assert result2["TestSource"].ok
        assert result2["TestSource"].rows_written == 0  # yeni kayıt yok
        assert result2["TestSource"].points_fetched == 1  # feed hâlâ 1 haber içeriyor

        with Session(engine) as session:
            all_items = session.exec(select(NewsItem)).all()
        assert len(all_items) == 1
        assert all_items[0].title == "Test Başlık"


def test_ingest_handles_empty_feed_as_failure():
    engine = _make_engine()
    fake_feeds = {"EmptySource": "http://example.invalid/rss"}

    with patch("app.ingestion.news_registry.fetch_feed", return_value=[]):
        with Session(engine) as session:
            result = ingest_all_news(session, feeds=fake_feeds)

    assert result["EmptySource"].ok is False
    assert result["EmptySource"].error == "no_data"
