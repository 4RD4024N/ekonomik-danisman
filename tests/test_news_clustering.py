"""Faz 2: haber kümeleme testleri — LLM'siz, saf kural tabanlı Jaccard benzerliği."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, SQLModel, create_engine, select

from app.analysis.news_clustering import cluster_recent_news
from app.models import EventCluster, NewsItem


def _make_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _add_classified_news(session: Session, title: str, event_type: str, importance: int, raw_hash: str) -> NewsItem:
    item = NewsItem(
        source="Test",
        title=title,
        url=f"http://x.invalid/{raw_hash}",
        raw_hash=raw_hash,
        event_type=event_type,
        importance=importance,
        direction="notr",
        fetched_at=datetime.utcnow(),
        published_at=datetime.utcnow(),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def test_similar_titles_same_event_type_cluster_together():
    engine = _make_engine()
    with Session(engine) as session:
        _add_classified_news(session, "Fed faiz kararını açıkladı: politika faizi sabit tutuldu", "faiz", 3, "h1")
        _add_classified_news(session, "Fed faiz kararını açıkladı: politika faizi değişmedi", "faiz", 2, "h2")
        result = cluster_recent_news(session)

    assert result["items_clustered"] == 2
    assert result["clusters_created"] == 1

    with Session(engine) as session:
        news_items = session.exec(select(NewsItem)).all()
        assert news_items[0].cluster_id == news_items[1].cluster_id

        cluster = session.get(EventCluster, news_items[0].cluster_id)
        assert cluster.source_count == 2
        assert cluster.importance == 3  # max bileşen


def test_different_event_types_do_not_cluster():
    engine = _make_engine()
    with Session(engine) as session:
        _add_classified_news(session, "Merkez bankası faiz kararı açıkladı", "faiz", 2, "h3")
        _add_classified_news(session, "Büyük şirket birleşme anlaşması imzaladı", "sirket", 2, "h4")
        result = cluster_recent_news(session)

    assert result["clusters_created"] == 2
    assert result["items_clustered"] == 2


def test_unclassified_news_skipped():
    engine = _make_engine()
    with Session(engine) as session:
        session.add(NewsItem(source="Test", title="Sınıflandırılmamış haber", url="http://x.invalid/h5", raw_hash="h5"))
        session.commit()
        result = cluster_recent_news(session)

    assert result["processed"] == 0


def test_dissimilar_titles_same_event_type_get_separate_clusters():
    engine = _make_engine()
    with Session(engine) as session:
        _add_classified_news(session, "TÜFE yıllık %35 arttı", "enflasyon", 2, "h6")
        _add_classified_news(session, "ABD işsizlik verisi beklentilerin altında geldi", "enflasyon", 1, "h7")
        result = cluster_recent_news(session)

    assert result["clusters_created"] == 2
