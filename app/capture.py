"""Raw payload capture to disk (discovery, docs/03 Phase 0).

Files: captures/<decision_point>/<UTC ts>_<n>.json

Privacy: for SMS-like decision points, free-text strings (the message body) are replaced with
"<REDACTED_TEXT len=N>" so the key name and length stay visible for discovery but the text is never
written to disk. The hook secret header is always redacted.
"""
from __future__ import annotations

import itertools
import json
import logging
import re
from concurrent.futures import Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.logs import log_event

_counter = itertools.count(1)
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
TEXT_KEYS = {"text", "message", "body", "content", "msg", "sms", "smstext", "messagetext",
             "messagebody", "smsbody"}
SECRET_HEADERS = {"x-payguard-key", "authorization", "cookie", "x-api-key"}


def safe_name(decision_point: str) -> str:
    name = _SAFE.sub("_", decision_point).strip("._") or "unknown"
    return name[:80]


def is_sms_point(decision_point: str) -> bool:
    dp = decision_point.lower()
    return "sms" in dp or "message" in dp


def _looks_like_free_text(value: str) -> bool:
    return len(value) > 24 and " " in value.strip()


def redact_text(obj: Any, key: str | None = None) -> Any:
    """Recursively replace message-body strings. Phone numbers, ids, short codes stay intact."""
    if isinstance(obj, dict):
        return {k: redact_text(v, str(k)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_text(v, key) for v in obj]
    if isinstance(obj, str):
        k = (key or "").lower().replace("_", "").replace("-", "")
        if k in TEXT_KEYS or _looks_like_free_text(obj):
            return f"<REDACTED_TEXT len={len(obj)}>"
    return obj


def build_record(decision_point: str, path: str, method: str, body: bytes, headers: dict[str, str],
                 client_ip: str | None, auth_ok: bool | None) -> dict[str, Any]:
    parsed: Any
    parse_error: str | None = None
    try:
        parsed = json.loads(body) if body else None
    except (ValueError, UnicodeDecodeError) as exc:
        parsed = None
        parse_error = str(exc)[:200]

    raw_text: str | None = None
    if parsed is None and body:
        raw_text = body.decode("utf-8", errors="replace")[:20000]

    if is_sms_point(decision_point):
        parsed = redact_text(parsed)
        if raw_text is not None:
            raw_text = f"<REDACTED_TEXT len={len(raw_text)}>"

    clean_headers = {k: ("<redacted>" if k.lower() in SECRET_HEADERS else v) for k, v in headers.items()}
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "decision_point": decision_point,
        "path": path,
        "method": method,
        "client_ip": client_ip,
        "auth_ok": auth_ok,
        "headers": clean_headers,
        "json": parsed,
        "raw_text": raw_text,
        "parse_error": parse_error,
        "body_bytes": len(body),
    }


# Disk writes happen on one background thread so file-system latency (e.g. Windows Defender scanning
# a new file) never counts against the 1.5 s budget. Single worker keeps writes ordered.
_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="capture")
_pending: set[Future] = set()


def _log_failure(fut: Future) -> None:
    _pending.discard(fut)
    exc = fut.exception()
    if exc is not None:
        log_event("capture_write_failed", logging.ERROR, error=repr(exc))


def submit_capture(capture_dir: Path, record: dict[str, Any]) -> None:
    """Fire-and-forget: queue the write and return immediately."""
    fut = _writer.submit(save_capture, capture_dir, record)
    _pending.add(fut)
    fut.add_done_callback(_log_failure)


def flush(timeout: float = 5.0) -> None:
    """Wait for queued capture writes (tests, shutdown)."""
    wait(list(_pending), timeout=timeout)


def save_capture(capture_dir: Path, record: dict[str, Any]) -> Path:
    folder = Path(capture_dir) / safe_name(record["decision_point"])
    folder.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = folder / f"{ts}_{next(_counter)}.json"
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path
