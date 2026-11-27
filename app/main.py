"""FastAPI app: startup loads config, creates the SQLite schema, (later) loads the model."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import capture, store
from app.config import load_settings
from app.logs import log_event, setup_logging
from app.routers import admin, hooks


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings = load_settings()
    app.state.settings = settings
    app.state.db = store.init_db(settings.db_path)
    app.state.model = None  # M8: load models/payguard_gbt.joblib if present; rules-only otherwise
    if settings.capture_mode:
        settings.capture_dir.mkdir(parents=True, exist_ok=True)
    log_event("startup", version=settings.version, db_path=str(settings.db_path),
              capture_mode=settings.capture_mode, auth=bool(settings.hook_secret))
    try:
        yield
    finally:
        capture.flush()
        app.state.db.close()


def create_app() -> FastAPI:
    app = FastAPI(title="PayGuard", lifespan=lifespan)
    app.include_router(admin.router)
    app.include_router(hooks.router)
    return app


app = create_app()
