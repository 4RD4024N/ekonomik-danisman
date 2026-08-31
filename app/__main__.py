"""`python -m app` ile çalıştırma: sunucuyu ayağa kaldırır ve tarayıcıyı açar."""

from __future__ import annotations

import threading
import webbrowser

import uvicorn

from app.config import get_settings


def _open_browser(url: str) -> None:
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()


def main() -> None:
    settings = get_settings()
    url = f"http://{settings.app_host}:{settings.app_port}"
    _open_browser(url)
    uvicorn.run("app.main:app", host=settings.app_host, port=settings.app_port, reload=False)


if __name__ == "__main__":
    main()
