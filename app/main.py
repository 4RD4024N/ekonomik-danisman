"""FastAPI uygulaması — giriş noktası.

Faz 0: iskelet — DB init, disclaimer akışı, boş dashboard sayfası.
Sonraki fazlarda app/api/routes_*.py router'ları burada mount edilecek.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with Session(engine) as session:
        added = seed_default_instruments(session)
        if added:
            log.info("seed.instruments", added=added)

    if settings.app_env != "test":
        start_scheduler()

    log.info("app.started", host=settings.app_host, port=settings.app_port)
    yield
    if settings.app_env != "test":
        shutdown_scheduler()
    log.info("app.stopped")


app = FastAPI(title="Ekonomik Danışman", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
app.include_router(dashboard_router)
app.include_router(settings_router)
app.include_router(analysis_router)
app.include_router(portfolio_router)
app.include_router(stocks_router)
app.include_router(backtest_router)
app.include_router(alerts_router)
app.include_router(funds_router)

DISCLAIMER_VERSION = "2"  # v2: AL/TUT/SAT rozeti eklendi (DISCLAIMER.md § 1.1) — kullanıcı yeniden onay verir


def _disclaimer_accepted() -> bool:
    with Session(engine) as session:
        ack = session.exec(
            select(DisclaimerAck).where(DisclaimerAck.version == DISCLAIMER_VERSION)
        ).first()
        return ack is not None


@app.get("/")
def index(request: Request):
    if not _disclaimer_accepted():
        return RedirectResponse(url="/disclaimer")
    return templates.TemplateResponse(
        request=request, name="dashboard.html", context={"settings": settings}
    )


@app.get("/disclaimer")
def disclaimer_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="disclaimer.html",
        context={"version": DISCLAIMER_VERSION},
    )


@app.get("/disclaimer/full")
def disclaimer_full():
    text = (BASE_DIR / "DISCLAIMER.md").read_text(encoding="utf-8")
    return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")


@app.post("/disclaimer/accept")
def disclaimer_accept():
    with Session(engine) as session:
        session.add(DisclaimerAck(version=DISCLAIMER_VERSION))
        session.commit()
    return RedirectResponse(url="/", status_code=303)


@app.get("/stocks")
def stocks_page(request: Request):
    return templates.TemplateResponse(request=request, name="stocks.html", context={})


@app.get("/stocks/{symbol}")
def stock_detail_page(request: Request, symbol: str):
    return templates.TemplateResponse(request=request, name="stock_detail.html", context={"symbol": symbol.upper()})


@app.get("/funds")
def funds_page(request: Request):
    return templates.TemplateResponse(request=request, name="funds.html", context={})


@app.get("/funds/{symbol}")
def fund_detail_page(request: Request, symbol: str):
    return templates.TemplateResponse(request=request, name="fund_detail.html", context={"symbol": symbol.upper()})


@app.get("/portfolio")
def portfolio_page(request: Request):
    return templates.TemplateResponse(request=request, name="portfolio.html", context={})


@app.get("/analysis")
def analysis_page(request: Request):
    return templates.TemplateResponse(request=request, name="analysis.html", context={})


@app.get("/backtest")
def backtest_page(request: Request):
    return templates.TemplateResponse(request=request, name="backtest.html", context={})


@app.get("/settings")
def settings_page(request: Request):
    return templates.TemplateResponse(request=request, name="settings.html", context={})


@app.get("/health")
def health():
    return {"status": "ok", "disclaimer_accepted": _disclaimer_accepted()}
