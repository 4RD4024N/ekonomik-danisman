"""FastAPI uygulaması — giriş noktası.

Sunucu artık yalnızca bir JSON API'dir; kullanıcı arayüzü ayrı bir Vite + React
(TypeScript) SPA'sıdır (`frontend/`). Build çıktısı `app/static_frontend/`'e yazılır
ve buradan servis edilir; `/api/*` dışındaki tüm yollar SPA'nın `index.html`'ine
düşer (client-side routing). Disclaimer akışı da API üzerinden yürür
(`/health` → `disclaimer_accepted`, `/disclaimer/accept`, `/disclaimer/full`).

Geliştirme: `cd frontend && npm run dev` (Vite :5173, /api → :8000 proxy).
Üretim/tek komut: `cd frontend && npm run build`, ardından `python -m app`.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from app.api.routes_alerts import router as alerts_router
from app.api.routes_analysis import router as analysis_router
from app.api.routes_backtest import router as backtest_router
from app.api.routes_dashboard import router as dashboard_router
from app.api.routes_funds import router as funds_router
from app.api.routes_portfolio import router as portfolio_router
from app.api.routes_settings import router as settings_router
from app.api.routes_stocks import router as stocks_router
from app.config import BASE_DIR, get_settings
from app.db import engine, init_db
from app.models import DisclaimerAck
from app.scheduler import shutdown_scheduler, start_scheduler
from app.seed import seed_default_instruments

log = structlog.get_logger()
settings = get_settings()

FRONTEND_DIST = BASE_DIR / "app" / "static_frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(engine) as session:
        added = seed_default_instruments(session)
        if added:
            log.info("seed.instruments", added=added)

    if settings.app_env != "test":
        start_scheduler()
        if not (FRONTEND_DIST / "index.html").exists():
            log.warning(
                "frontend.not_built",
                hint="Arayüz için: cd frontend && npm install && npm run build",
            )

    log.info("app.started", host=settings.app_host, port=settings.app_port)
    yield
    if settings.app_env != "test":
        shutdown_scheduler()
    log.info("app.stopped")


app = FastAPI(title="Ekonomik Danışman", lifespan=lifespan)
app.include_router(dashboard_router)
app.include_router(settings_router)
app.include_router(analysis_router)
app.include_router(portfolio_router)
app.include_router(stocks_router)
app.include_router(backtest_router)
app.include_router(alerts_router)
app.include_router(funds_router)

DISCLAIMER_VERSION = "2"  # v2: AL/TUT/SAT rozeti eklendi (DISCLAIMER.md § 1.1)


def _disclaimer_accepted() -> bool:
    with Session(engine) as session:
        ack = session.exec(
            select(DisclaimerAck).where(DisclaimerAck.version == DISCLAIMER_VERSION)
        ).first()
        return ack is not None


@app.get("/health")
def health():
    return {"status": "ok", "disclaimer_accepted": _disclaimer_accepted()}


@app.get("/disclaimer/full")
def disclaimer_full():
    text = (BASE_DIR / "DISCLAIMER.md").read_text(encoding="utf-8")
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")


@app.post("/disclaimer/accept")
def disclaimer_accept():
    with Session(engine) as session:
        session.add(DisclaimerAck(version=DISCLAIMER_VERSION))
        session.commit()
    return {"accepted": True, "version": DISCLAIMER_VERSION}


# --- SPA statik servis ---
# /assets ve diğer build çıktıları; ardından her (API olmayan) yol index.html'e düşer.
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    """API dışındaki tüm GET yolları React SPA'ya devredilir (client-side routing).
    Build edilmemişse açıklayıcı bir mesaj döner."""
    # Bilinmeyen /api, /docs, /openapi.json vb. yollar SPA'ya düşmesin — 404 dönsün.
    if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
        raise HTTPException(404, "Not Found")
    index = FRONTEND_DIST / "index.html"
    if not index.exists():
        return PlainTextResponse(
            "Arayüz henüz derlenmedi. Şunu çalıştırın:\n\n"
            "  cd frontend\n  npm install\n  npm run build\n\n"
            "Geliştirme için: cd frontend && npm run dev (http://localhost:5173)",
            status_code=503,
        )
    return FileResponse(index)
