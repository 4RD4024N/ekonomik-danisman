"""Price tablosundaki çift günleri temizler + UNIQUE(instrument_id, date) kısıtını uygular.

Geçmişte dedup mantığı eklenmeden yapılan çekimler (ve gün-içi zaman damgalı
kayıtlar) aynı (instrument_id, gün) için birden çok Price satırı biriktirmişti.
Bu, MA/RSI/MACD pencerelerini gerçek takvim gününe göre kısaltıp tüm göstergeleri
ve backtest'i bozuyordu.

Bu betik:
  1. Her Price.date'i güne normalize eder (hour/minute/second/microsecond = 0).
  2. Aynı (instrument_id, gün) için EN BÜYÜK id'li (en son yazılan) satırı tutar,
     diğerlerini siler.
  3. SQLite'ta tabloya UNIQUE(instrument_id, date) kısıtı ekler (tablo yeniden
     yaratılarak — SQLite ALTER TABLE ADD CONSTRAINT desteklemez).

Çalıştırma:  python -m scripts.dedupe_prices  [--dry-run]

İdempotenttir: ikinci çalıştırmada silinecek satır bulamaz, kısıt zaten varsa atlar.
"""

from __future__ import annotations

import sys

from sqlalchemy import text
from sqlmodel import Session

from app.db import engine


def _normalize_dates(session: Session, dry_run: bool) -> int:
    """Gün-içi zaman damgalı Price.date değerlerini güne indirger."""
    rows = session.exec(
        text("SELECT COUNT(*) FROM price WHERE time(date) != '00:00:00'")
    ).one()
    n = rows[0]
    if n and not dry_run:
        session.exec(text("UPDATE price SET date = date(date) || ' 00:00:00' WHERE time(date) != '00:00:00'"))
        session.commit()
    return n


def _dedupe(session: Session, dry_run: bool) -> int:
    """Aynı (instrument_id, gün) için en büyük id'li satır dışındakileri siler."""
    dup_count = session.exec(
        text(
            """
            SELECT COUNT(*) FROM price p
            WHERE p.id NOT IN (
                SELECT MAX(id) FROM price GROUP BY instrument_id, date
            )
            """
        )
    ).one()[0]
    if dup_count and not dry_run:
        session.exec(
            text(
                """
                DELETE FROM price
                WHERE id NOT IN (SELECT MAX(id) FROM price GROUP BY instrument_id, date)
                """
            )
        )
        session.commit()
    return dup_count


def _has_unique_constraint(session: Session) -> bool:
    idx = session.exec(text("PRAGMA index_list('price')")).all()
    for row in idx:
        # row: (seq, name, unique, origin, partial)
        if row[2] == 1:
            cols = session.exec(text(f"PRAGMA index_info('{row[1]}')")).all()
            names = {c[2] for c in cols}
            if names == {"instrument_id", "date"}:
                return True
    return False


def _add_unique_constraint(session: Session, dry_run: bool) -> bool:
    """SQLite: kısıtı eklemek için tabloyu yeniden yaratır. Zaten varsa atlar."""
    if _has_unique_constraint(session):
        return False
    if dry_run:
        return True
    # En basit ve güvenli yol: kısıtlı bir unique index ekle (tablo yeniden
    # yaratmaya gerek yok; SQLModel.__table_args__ ile de uyumlu davranır).
    session.exec(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_price_instrument_day "
            "ON price (instrument_id, date)"
        )
    )
    session.commit()
    return True


def main() -> None:
    dry_run = "--dry-run" in sys.argv
    prefix = "[DRY-RUN] " if dry_run else ""

    with Session(engine) as session:
        before = session.exec(text("SELECT COUNT(*) FROM price")).one()[0]
        normalized = _normalize_dates(session, dry_run)
        removed = _dedupe(session, dry_run)
        constraint_added = _add_unique_constraint(session, dry_run)
        after = session.exec(text("SELECT COUNT(*) FROM price")).one()[0]

        distinct_days = session.exec(
            text("SELECT COUNT(*) FROM (SELECT DISTINCT instrument_id, date FROM price)")
        ).one()[0]

    print(f"{prefix}Price satırları: {before} -> {after}")
    print(f"{prefix}Gün-içi zaman damgası normalize edilen satır: {normalized}")
    print(f"{prefix}Silinen çift satır: {removed}")
    print(f"{prefix}(instrument, gün) benzersiz kombinasyon: {distinct_days}")
    print(f"{prefix}UNIQUE(instrument_id, date) kısıtı: {'eklendi' if constraint_added else 'zaten vardı'}")
    if dry_run:
        print("\nDeğişiklik yazılmadı. Gerçekten çalıştırmak için --dry-run'ı kaldırın.")


if __name__ == "__main__":
    main()
