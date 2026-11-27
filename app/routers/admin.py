"""/health now; /admin/* and /dashboard arrive in M5."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app import store

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict:
    s = request.app.state.settings
    return {
        "status": "ok",
        "model_loaded": getattr(request.app.state, "model", None) is not None,
        "capture_mode": s.capture_mode,
        "db_ok": store.db_ok(getattr(request.app.state, "db", None)),
        "version": s.version,
    }
