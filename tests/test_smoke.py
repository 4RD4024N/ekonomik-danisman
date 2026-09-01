"""Duman testi: uygulama import edilebiliyor mu, disclaimer akışı (JSON API) çalışıyor mu,
SPA fallback davranışı doğru mu."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_health_ok():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert "disclaimer_accepted" in body


def test_health_reports_disclaimer_not_accepted_initially(fresh_db):
    with TestClient(app) as client:
        assert client.get("/health").json()["disclaimer_accepted"] is False


def test_disclaimer_accept_flips_health_flag(fresh_db):
    with TestClient(app) as client:
        r = client.post("/disclaimer/accept")
        assert r.status_code == 200
        assert r.json()["accepted"] is True
        assert client.get("/health").json()["disclaimer_accepted"] is True


def test_disclaimer_full_text_served():
    with TestClient(app) as client:
        r = client.get("/disclaimer/full")
        assert r.status_code == 200
        assert "yatırım tavsiyesi" in r.text.lower()


def test_unknown_api_path_is_404_not_spa():
    with TestClient(app) as client:
        assert client.get("/api/does-not-exist").status_code == 404


def test_spa_fallback_returns_503_when_frontend_not_built(monkeypatch, tmp_path):
    """Frontend derlenmemişse SPA yolları açıklayıcı bir 503 döner (sessizce 404 değil)."""
    import app.main as main

    monkeypatch.setattr(main, "FRONTEND_DIST", tmp_path)  # boş dizin — index.html yok
    with TestClient(app) as client:
        r = client.get("/portfolio")
        assert r.status_code == 503
        assert "npm run build" in r.text
