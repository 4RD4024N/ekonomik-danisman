"""Faz 0 duman testi: uygulama import edilebiliyor mu, disclaimer akışı çalışıyor mu."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_health_ok():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


def test_root_redirects_to_disclaimer_when_not_accepted():
    with TestClient(app, follow_redirects=False) as client:
        r = client.get("/")
        assert r.status_code in (302, 303, 307)
        assert "/disclaimer" in r.headers["location"]


def test_disclaimer_accept_then_dashboard_loads():
    with TestClient(app) as client:
        r = client.post("/disclaimer/accept", follow_redirects=True)
        assert r.status_code == 200
        assert "yatırım tavsiyesi değildir" in r.text.lower() or "Panel" in r.text


def test_disclaimer_full_text_served():
    with TestClient(app) as client:
        r = client.get("/disclaimer/full")
        assert r.status_code == 200
        assert "Yatırım Tavsiyesi" in r.text or "yatırım tavsiyesi" in r.text.lower()
