"""One-process hosting for the public demo: the API under /api and the built web app everywhere else.

Local development keeps using the vite proxy; this file is only for a single free web service (Render).
Set LEMEAU_WEB_DIR to the folder that holds the built web app (index.html and assets)."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.main import app as api

WEB = Path(os.environ.get("LEMEAU_WEB_DIR", "/app/web"))

app = FastAPI(title="Lemeau", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


app.mount("/api", api)

if (WEB / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    """Real files (portraits, favicon) are served as they are; every other path gets the app, which routes by hash."""
    target = (WEB / path).resolve()
    if path and WEB.resolve() in target.parents and target.is_file():
        return FileResponse(target)
    return FileResponse(WEB / "index.html")
