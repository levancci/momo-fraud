"""The ONLY module that knows sandbox field names.

M0: response shape is the docs/03 placeholder. parse_* functions arrive in M1, built from real
captured payloads. Do not guess field names here before captures exist.
"""
from __future__ import annotations

from typing import Any

from app.models import Action, Decision

# Route slug -> sandbox decision point name. Unknown slugs pass through unchanged (catch-all).
ROUTE_TO_DECISION_POINT = {
    "payment-authorize": "payment.authorize",
    "sms": "sms",
    "call-connect": "call.connect",
    "menu": "menu",
}

# Which answers each decision point accepts (docs/03 table). Anything else: allow / reject only.
ALLOWED_ACTIONS: dict[str, set[Action]] = {
    "payment.authorize": {Action.allow, Action.warn, Action.delay, Action.reject},
    "sms": {Action.allow, Action.warn, Action.reject},
    "call.connect": {Action.allow, Action.warn, Action.reject},
    "menu": {Action.allow, Action.warn, Action.reject},
}
DEFAULT_ALLOWED = {Action.allow, Action.reject}


def decision_point_for(slug: str) -> str:
    return ROUTE_TO_DECISION_POINT.get(slug, slug)


def allowed_actions(decision_point: str) -> set[Action]:
    return ALLOWED_ACTIONS.get(decision_point, DEFAULT_ALLOWED)


def to_response(decision_point: str, decision: Decision) -> dict[str, Any]:
    """PLACEHOLDER until the sandbox confirms the response schema (docs/03, docs/04).

    Fail-safe: anything we can't express safely becomes allow.
    """
    action = decision.action if decision.action in allowed_actions(decision_point) else Action.allow
    body: dict[str, Any] = {"decision": action.value}
    if action == Action.warn and decision.message_text:
        body["message"] = decision.message_text
    if action == Action.delay and decision.delay_minutes:
        body["delayMinutes"] = decision.delay_minutes
    return body


def allow_response(decision_point: str) -> dict[str, Any]:
    return {"decision": Action.allow.value}
