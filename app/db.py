"""SQLite engine, session yönetimi ve şema init."""

from __future__ import annotations

from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

settings = get_settings()

# check_same_thread=False: FastAPI + APScheduler farklı thread'lerden erişebilir;
# tek kullanıcı/local senaryoda SQLite için bu güvenli.
engine = create_engine(
    settings.database_url,
    echo=False,
    connect_args={"check_same_thread": False},
)


def init_db() -> None:
    """Tabloları oluşturur (yoksa). Basit MVP için Alembic yerine create_all yeterli."""
    # models modülü import edilmeden SQLModel.metadata boş kalır.
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
