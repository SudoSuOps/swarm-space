"""SwarmSpace FastAPI app."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api import (
    edge as edge_api,
    export as export_api,
    graph as graph_api,
    mcp_status as mcp_status_api,
    memo as memo_api,
    spaces as spaces_api,
    speakers as speakers_api,
    topics as topics_api,
    views,
)
from .config import settings
from .db import init_db


def create_app() -> FastAPI:
    init_db()
    app = FastAPI(title="SwarmSpace", version="0.1.0")
    app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")
    app.include_router(spaces_api.router)
    app.include_router(speakers_api.router)
    app.include_router(topics_api.router)
    app.include_router(memo_api.router)
    app.include_router(graph_api.router)
    app.include_router(export_api.router)
    app.include_router(edge_api.router)
    app.include_router(mcp_status_api.router)
    app.include_router(views.router)
    return app


app = create_app()
