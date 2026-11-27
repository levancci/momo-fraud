"""/hooks/* routes called by the sandbox.

Contract (non-negotiable): ALWAYS 200 with a valid answer. Internal budget 1.5 s
(thresholds.yaml: request_timeout_ms); on timeout or any exception -> allow.
"""
from __future__ import annotations

import asyncio
import hmac
import logging
import time
from typing import Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app import capture
from app.adapters import sandbox
from app.logs import log_event
from app.models import Decision, safe_allow

router = APIRouter(prefix="/hooks")

# processor(decision_point, body_bytes, request) -> Decision
Processor = Callable[[str, bytes, Request], Awaitable[Decision]]


async def capture_only(decision_point: str, body: bytes, request: Request) -> Decision:
    """M0 processor: no analysis yet, carry on."""
    return safe_allow(decision_point, "capture mode: no analysis yet")


# Per decision point processors. M1+ replaces entries here; tests monkeypatch it.
PROCESSORS: dict[str, Processor] = {}


def _check_auth(request: Request) -> bool | None:
    secret = request.app.state.settings.hook_secret
    if not secret:
        return None  # auth not configured
    supplied = request.headers.get("x-payguard-key", "")
    return hmac.compare_digest(supplied.encode(), secret.encode())


async def _run(decision_point: str, request: Request) -> Decision:
    settings = request.app.state.settings
    body = await request.body()
    auth_ok = _check_auth(request)

    if settings.capture_mode:
        record = capture.build_record(
            decision_point, request.url.path, request.method, body, dict(request.headers),
            request.client.host if request.client else None, auth_ok,
        )
        capture.submit_capture(settings.capture_dir, record)

    if auth_ok is False:
        # Never block on our own auth problem: a 401 would just trigger the sandbox fallback anyway.
        log_event("hook_auth_failed", logging.WARNING, decision_point=decision_point,
                  client_ip=request.client.host if request.client else None)
        return safe_allow(decision_point, "auth failed: not analysed")

    processor = PROCESSORS.get(decision_point, capture_only)
    return await processor(decision_point, body, request)


async def handle_hook(decision_point: str, request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    timeout_s = request.app.state.settings.request_timeout_s
    try:
        decision = await asyncio.wait_for(_run(decision_point, request), timeout=timeout_s)
        payload = sandbox.to_response(decision_point, decision)
    except asyncio.TimeoutError:
        decision = safe_allow(decision_point, f"internal timeout {timeout_s:.2f}s -> allow")
        payload = sandbox.allow_response(decision_point)
        log_event("hook_timeout", logging.ERROR, decision_point=decision_point)
    except Exception as exc:  # noqa: BLE001 - our bugs must never block an honest user
        decision = safe_allow(decision_point, f"internal error {type(exc).__name__} -> allow")
        payload = sandbox.allow_response(decision_point)
        log_event("hook_error", logging.ERROR, exc_info=True, decision_point=decision_point,
                  error=repr(exc))

    decision.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    log_event("decision", decision_id=decision.decision_id, decision_point=decision_point,
              action=decision.action.value, scam_type=decision.scam_type.value, score=decision.score,
              latency_ms=decision.latency_ms, rule_ids=decision.rule_ids, reasons=decision.reasons)
    return JSONResponse(payload, status_code=200)


@router.post("/payment-authorize")
async def payment_authorize(request: Request) -> JSONResponse:
    return await handle_hook("payment.authorize", request)


@router.post("/sms")
async def sms(request: Request) -> JSONResponse:
    return await handle_hook("sms", request)


@router.post("/call-connect")
async def call_connect(request: Request) -> JSONResponse:
    return await handle_hook("call.connect", request)


@router.post("/menu")
async def menu(request: Request) -> JSONResponse:
    return await handle_hook("menu", request)


@router.api_route("/{name:path}", methods=["POST", "PUT", "GET"])
async def catch_all(name: str, request: Request) -> JSONResponse:
    """Mis-typed or unknown plug-in URL (bank/switch points etc.): capture + allow."""
    return await handle_hook(sandbox.decision_point_for(name.strip("/") or "unknown"), request)
