"""FastAPI application entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from .api import allocation, documents, export, geo, grid, models, projects, risk, system
from .config import BACKEND_DIR, get_settings
from .db import Project, get_engine, get_session
from .finance.engine import ENGINE_VERSION
from .services import load_demo


def migrate(database_url: str) -> None:
    cfg = Config(str(Path(BACKEND_DIR) / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(BACKEND_DIR) / "alembic"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    migrate(settings.database_url)
    get_engine()
    if settings.demo_mode:
        db = next(get_session())
        if not db.scalar(select(func.count()).select_from(Project)):
            load_demo(db)
        db.close()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="GridGate API",
        version=ENGINE_VERSION,
        description="BESS Development Risk & Capital Allocation Platform. Local-first; no telemetry.",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                       allow_methods=["*"], allow_headers=["*"])
    for r in (system.router, projects.router, models.router, grid.router, risk.router, allocation.router, geo.router, export.router, documents.router):
        app.include_router(r)
    return app


app = create_app()
