"""pytest ortam ayarları.

- APP_ENV=test: main.py'nin scheduler'ı başlatmasını engeller (production yan etkisi yok).
- fresh_db (autouse): her test fonksiyonu için taze, izole bir SQLite dosyası oluşturur
  ve app.db.engine ile tüm route modüllerinin import ettiği `engine` referansını buna
  yönlendirir. Bu olmadan testler tek bir paylaşılan data/app.db üzerinde çalışır ve
  "disclaimer kabul edildi" gibi durumlar testler arasında sızar (test sırasına bağımlı
  kırılganlık) — bkz. Faz 1d'de test_smoke.py'de görülen sızıntı.
"""

from __future__ import annotations

import os

os.environ["APP_ENV"] = "test"

import tempfile
from pathlib import Path

import pytest
from sqlmodel import Session, SQLModel, create_engine


@pytest.fixture(autouse=True)
def fresh_db(monkeypatch, tmp_path):
    """Her test fonksiyonundan önce çalışır: yeni bir SQLite dosyası + engine kurar,
    app.db.engine ve bunu import etmiş modüllerdeki `engine` adını bu yeni engine'e
    yönlendirir."""
    db_path = tmp_path / "test.db"
    test_engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})

    from app import models  # noqa: F401 — tabloları metadata'ya kaydettirir

    SQLModel.metadata.create_all(test_engine)

    import app.db as db_module

    monkeypatch.setattr(db_module, "engine", test_engine, raising=True)

    # `from app.db import engine` ile modül seviyesinde kopyalanan referansları da
    # güncelle — aksi halde bu modüller hâlâ eski (gerçek data/app.db'ye bağlı) engine'i kullanır.
    for mod_name in (
        "app.main",
        "app.scheduler",
        "app.api.routes_dashboard",
        "app.api.routes_settings",
        "app.api.routes_analysis",
        "app.api.routes_portfolio",
        "app.api.routes_stocks",
        "app.api.routes_backtest",
        "app.api.routes_alerts",
        "app.api.routes_funds",
    ):
        try:
            mod = __import__(mod_name, fromlist=["engine"])
        except ImportError:
            continue
        if hasattr(mod, "engine"):
            monkeypatch.setattr(mod, "engine", test_engine, raising=True)

    yield test_engine
