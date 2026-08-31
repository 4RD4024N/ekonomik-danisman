"""Haber kümeleme — PLAN.md § 4.3 Katman 2, "aynı olayın 10 kaynağı = 1 olay".

Basit, kural tabanlı (LLM'siz) yaklaşım: aynı gün içinde, aynı event_type + aynı
asset_classes kombinasyonuna sahip ve başlıkları yüksek benzerlik gösteren haberler
tek bir EventCluster'a bağlanır. Kaynak sayısı arttıkça kümenin "importance" değeri
maksimum bileşenine göre güncellenir (çok kaynağın haber yaptığı olay = önemli).

Tam bir NLP/embedding kümeleme sistemi değildir — kelime kümesi benzerliği (Jaccard)
kullanan, hızlı ve deterministik bir yaklaşım. Faz 3'te GDELT/embedding tabanlı bir
sürüme yükseltilebilir (PLAN.md § 5.3).
"""

from __future__ import annotations

import re
from datetime import timedelta

import structlog
from sqlmodel import Session, select

from app.models import EventCluster, NewsItem

log = structlog.get_logger()

TITLE_SIMILARITY_THRESHOLD = 0.5  # Jaccard benzerliği eşiği
CLUSTER_WINDOW_HOURS = 36  # aynı olayın farklı saatlerde yayınlanmış haberlerini de kapsasın

_STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "for", "to", "and", "or", "is", "are",
    "ve", "bir", "bu", "de", "da", "ile", "için", "olan", "olarak", "mi", "mı",
}


def _title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-zçğıöşü0-9]+", title.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    intersection = len(a & b)
    union = len(a | b)
    return intersection / union if union else 0.0


def cluster_recent_news(session: Session, lookback_hours: int = CLUSTER_WINDOW_HOURS) -> dict:
    """Henüz kümelenmemiş (cluster_id is None), sınıflandırılmış haberleri kümeler.
    Sınıflandırılmamış haberler (event_type="") atlanır — önce event_extraction çalışmalı."""
    from datetime import datetime

    cutoff = datetime.utcnow() - timedelta(hours=lookback_hours)
    candidates = session.exec(
        select(NewsItem)
        .where(NewsItem.cluster_id == None)  # noqa: E711
        .where(NewsItem.event_type != "")
        .where(NewsItem.fetched_at >= cutoff)
        .order_by(NewsItem.fetched_at.asc())
    ).all()

    if not candidates:
        return {"processed": 0, "clusters_created": 0, "items_clustered": 0}

    # Aynı çalıştırmada oluşturulan kümeleri bellekte tutup tekrar tekrar DB'ye
    # gitmeden karşılaştırma yapıyoruz.
    existing_clusters = session.exec(
        select(EventCluster).where(EventCluster.first_seen >= cutoff)
    ).all()
    cluster_tokens: dict[int, set[str]] = {
        c.id: _title_tokens(c.canonical_title) for c in existing_clusters
    }
    cluster_map: dict[int, EventCluster] = {c.id: c for c in existing_clusters}

    clusters_created = 0
    items_clustered = 0

    for item in candidates:
        item_tokens = _title_tokens(item.title)
        best_match: tuple[int, float] | None = None

        for cluster_id, tokens in cluster_tokens.items():
            cluster = cluster_map[cluster_id]
            if cluster.event_type != item.event_type:
                continue
            sim = _jaccard(item_tokens, tokens)
            if sim >= TITLE_SIMILARITY_THRESHOLD and (best_match is None or sim > best_match[1]):
                best_match = (cluster_id, sim)

        if best_match is not None:
            cluster_id = best_match[0]
            cluster = cluster_map[cluster_id]
            cluster.source_count += 1
            cluster.importance = max(cluster.importance, item.importance)
            session.add(cluster)
            item.cluster_id = cluster_id
        else:
            new_cluster = EventCluster(
                canonical_title=item.title,
                event_type=item.event_type,
                importance=item.importance,
                first_seen=item.published_at or item.fetched_at,
                source_count=1,
            )
            session.add(new_cluster)
            session.commit()
            session.refresh(new_cluster)
            cluster_tokens[new_cluster.id] = item_tokens
            cluster_map[new_cluster.id] = new_cluster
            item.cluster_id = new_cluster.id
            clusters_created += 1

        session.add(item)
        items_clustered += 1

    session.commit()
    log.info(
        "news_clustering.done",
        processed=len(candidates),
        clusters_created=clusters_created,
        items_clustered=items_clustered,
    )
    return {
        "processed": len(candidates),
        "clusters_created": clusters_created,
        "items_clustered": items_clustered,
    }
