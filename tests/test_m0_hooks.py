"""M0: any JSON posted to any hook -> 200 allow in < 50 ms; timeouts/exceptions -> allow."""
import asyncio
import json
import random
import string
import time

import pytest

from app import capture
from app.routers import hooks
from app.store import TABLES

HOOK_PATHS = [
    "/hooks/payment-authorize",
    "/hooks/sms",
    "/hooks/call-connect",
    "/hooks/menu",
    "/hooks/bank.transfer",
    "/hooks/switch-routing",
    "/hooks/some/nested/unknown",
    "/hooks/typo-payment-authorise",
]

PAYLOADS = [
    {},
    {"decision_point": "payment.authorize", "amount": 800, "payer": "233241234567", "afterDelay": True},
    {"nested": {"deep": [1, 2, {"x": None}]}, "unicode": "GH₵ 800 ✓"},
    [],
    [1, "two", 3.0, None, True],
    "just a string",
    12345,
    None,
    True,
]

MAX_MS = 50.0


def _rand_json(rng: random.Random, depth: int = 0):
    kinds = ["str", "int", "float", "bool", "null"] + (["dict", "list"] if depth < 4 else [])
    kind = rng.choice(kinds)
    if kind == "str":
        return "".join(rng.choice(string.printable) for _ in range(rng.randint(0, 40)))
    if kind == "int":
        return rng.randint(-10**12, 10**12)
    if kind == "float":
        return rng.uniform(-1e6, 1e6)
    if kind == "bool":
        return rng.random() < 0.5
    if kind == "null":
        return None
    if kind == "list":
        return [_rand_json(rng, depth + 1) for _ in range(rng.randint(0, 6))]
    return {"".join(rng.choice(string.ascii_letters) for _ in range(rng.randint(1, 12))): _rand_json(rng, depth + 1)
            for _ in range(rng.randint(0, 8))}


def _post_timed(client, path, **kwargs):
    t0 = time.perf_counter()
    r = client.post(path, **kwargs)
    return r, (time.perf_counter() - t0) * 1000


def _assert_allow(r, ms):
    assert r.status_code == 200, r.text
    assert r.json() == {"decision": "allow"}
    assert ms < MAX_MS, f"took {ms:.1f} ms"


@pytest.mark.parametrize("path", HOOK_PATHS)
@pytest.mark.parametrize("payload", PAYLOADS, ids=lambda p: type(p).__name__)
def test_any_json_any_hook_allows_fast(client, path, payload):
    r, ms = _post_timed(client, path, content=json.dumps(payload), headers={"content-type": "application/json"})
    _assert_allow(r, ms)


def test_random_json_fuzz(client):
    rng = random.Random(1234)
    for i in range(200):
        path = rng.choice(HOOK_PATHS)
        r, ms = _post_timed(client, path, content=json.dumps(_rand_json(rng)),
                            headers={"content-type": "application/json"})
        _assert_allow(r, ms)


@pytest.mark.parametrize("body,ctype", [
    (b"", "application/json"),
    (b"{not json", "application/json"),
    (b"\xff\xfe\x00garbage", "application/octet-stream"),
    (b"a=1&b=2", "application/x-www-form-urlencoded"),
    (b"<xml>hi</xml>", "text/xml"),
])
def test_non_json_bodies_still_allow(client, body, ctype):
    for path in HOOK_PATHS[:5]:
        r, ms = _post_timed(client, path, content=body, headers={"content-type": ctype})
        _assert_allow(r, ms)


def test_large_payload_allows_fast(client):
    payload = {"items": [{"id": i, "msisdn": f"23324{i:07d}", "amount": i * 1.5} for i in range(2000)]}
    r, ms = _post_timed(client, "/hooks/payment-authorize", json=payload)
    _assert_allow(r, ms)


def test_internal_timeout_returns_allow(client, monkeypatch):
    async def slow(decision_point, body, request):
        await asyncio.sleep(5)

    monkeypatch.setitem(hooks.PROCESSORS, "payment.authorize", slow)
    client.app.state.settings.thresholds["request_timeout_ms"] = 100
    t0 = time.perf_counter()
    r = client.post("/hooks/payment-authorize", json={"amount": 1})
    ms = (time.perf_counter() - t0) * 1000
    assert r.status_code == 200 and r.json() == {"decision": "allow"}
    assert ms < 500


def test_default_timeout_is_1500ms(client):
    assert client.app.state.settings.request_timeout_s == pytest.approx(1.5)


def test_exception_returns_allow(client, monkeypatch):
    async def boom(decision_point, body, request):
        raise RuntimeError("bug in our code")

    for dp in ["payment.authorize", "sms", "call.connect", "menu"]:
        monkeypatch.setitem(hooks.PROCESSORS, dp, boom)
    for path in HOOK_PATHS[:4]:
        r, ms = _post_timed(client, path, json={"x": 1})
        _assert_allow(r, ms)


def test_bad_processor_return_value_still_allows(client, monkeypatch):
    async def wrong(decision_point, body, request):
        return "not a Decision"

    monkeypatch.setitem(hooks.PROCESSORS, "menu", wrong)
    r, ms = _post_timed(client, "/hooks/menu", json={})
    _assert_allow(r, ms)


def test_wrong_secret_still_allows_and_captures(client):
    client.app.state.settings.hook_secret = "s3cret"
    r, ms = _post_timed(client, "/hooks/call-connect", json={"caller": "1"}, headers={"X-PayGuard-Key": "wrong"})
    _assert_allow(r, ms)
    capture.flush()
    files = list((client.app.state.settings.capture_dir / "call.connect").glob("*.json"))
    rec = json.loads(files[-1].read_text(encoding="utf-8"))
    assert rec["auth_ok"] is False
    assert rec["headers"]["x-payguard-key"] == "<redacted>"


def test_get_on_catch_all_allows(client):
    r = client.get("/hooks/anything")
    assert r.status_code == 200 and r.json() == {"decision": "allow"}


# --- capture ---------------------------------------------------------------

def test_captures_written_per_decision_point(client):
    cap = client.app.state.settings.capture_dir
    client.post("/hooks/payment-authorize", json={"amount": 800, "afterDelay": True})
    client.post("/hooks/bank.transfer", json={"x": 1})
    capture.flush()
    rec_files = sorted((cap / "payment.authorize").glob("*.json"))
    assert rec_files
    rec = json.loads(rec_files[-1].read_text(encoding="utf-8"))
    assert rec["json"] == {"amount": 800, "afterDelay": True}
    assert rec["decision_point"] == "payment.authorize"
    assert list((cap / "bank.transfer").glob("*.json"))


def test_sms_text_never_written_to_captures(client):
    cap = client.app.state.settings.capture_dir
    text = "Payment received for GHS 800.00 from KOFI M. Current Balance: GHS 1,012.50"
    client.post("/hooks/sms", json={"from": "233241112222", "to": "233559998888", "message": text,
                                    "meta": {"body": "short"}, "id": "abc-123"})
    capture.flush()
    files = sorted((cap / "sms").glob("*.json"))
    content = files[-1].read_text(encoding="utf-8")
    assert "KOFI" not in content and "Payment received" not in content and "short" not in content
    rec = json.loads(content)
    assert rec["json"]["message"] == f"<REDACTED_TEXT len={len(text)}>"
    assert rec["json"]["from"] == "233241112222"
    assert rec["json"]["id"] == "abc-123"


def test_capture_mode_off_writes_nothing(client):
    cap = client.app.state.settings.capture_dir
    client.app.state.settings.capture_mode = False
    capture.flush()
    before = list(cap.rglob("*.json"))
    r, ms = _post_timed(client, "/hooks/menu", json={"a": 1})
    _assert_allow(r, ms)
    capture.flush()
    assert list(cap.rglob("*.json")) == before


# --- health + schema -------------------------------------------------------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db_ok"] is True
    assert body["capture_mode"] is True
    assert body["model_loaded"] is False
    assert "version" in body


def test_schema_created_with_wal_and_no_sms_text(client):
    db = client.app.state.db
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(TABLES) <= names
    assert db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    sms_cols = {r[1] for r in db.execute("PRAGMA table_info(sms_flags)")}
    assert not sms_cols & {"text", "message", "body", "content"}
