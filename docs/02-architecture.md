# 02. Architecture

## Big picture
```
                    Sandbox (our team's MoMo world)
   ┌───────────────────────────────────────────────────────────┐
   │ customer phones · agents · networks (MTN/Telecel/AT)       │
   │ decision points:  sms │ call.connect │ menu │ payment.auth │
   └──────┬────────────────┬───────────────┬──────────┬─────────┘
          │  HTTPS POST (2 s timeout, fallback = carry on)
          ▼                ▼               ▼          ▼
   ┌───────────────────────────────────────────────────────────┐
   │ ngrok / cloudflared tunnel → laptop :8000                 │
   └───────────────────────────────────────────────────────────┘
          ▼
   ┌──────────────────────── PayGuard (FastAPI) ───────────────┐
   │ /hooks/*  →  adapters/sandbox.py  (raw JSON → models)     │
   │                 │                                          │
   │                 ▼                                          │
   │   store (SQLite event log) ◄──── every event written       │
   │                 │                                          │
   │                 ▼                                          │
   │   features.py → rules.py (hard rules) → scoring.py        │
   │                 │        (heuristic + optional GBT model)  │
   │                 ▼                                          │
   │   policy.py  (score + rules + channel + allowed actions)   │
   │                 │                                          │
   │                 ▼                                          │
   │   Decision ──► adapters/sandbox.py (models → sandbox JSON) │
   │        │                                                   │
   │        └─► background: sms_client (user/guardian SMS),     │
   │                        glance.report, decision log         │
   │                                                            │
   │ /ussd/payguard  (guardian approve/stop, enrol, report)     │
   │ /admin/* + /dashboard  (live decision feed for the demo)   │
   └───────────────────────────────────────────────────────────┘
          ▲                         ▲
   Glance client (mock now)   Ledger client (sandbox API if it exists,
                              else our own payment log)
```

## Why we keep our own event log
The sandbox has no live call feed. The only way to know "this recipient called the payer 4 minutes ago" at payment time is to remember it ourselves. Every call.connect, SMS and payment event that reaches us is written to SQLite. At payment time, features are computed from that log. Historical CSVs are also loaded into the same tables (`make seed`) so "first-time recipient" and "account age" work from minute one.

## Request lifecycle (payment.authorize)
1. Raw JSON arrives at `/hooks/payment-authorize`
2. If `CAPTURE_MODE=1`, write raw JSON + headers to `captures/<decision_point>/<ts>.json` (always also continue)
3. `adapters.sandbox.parse_payment(raw)` → `PaymentEvent`
4. `store.insert_payment_attempt(event)`
5. `features.for_payment(event, store, glance)` → `FeatureVector` (Glance lookup has a 300 ms timeout and cache)
6. `rules.evaluate_payment(event, features)` → list of `RuleHit` (hard rules may force reject)
7. `scoring.score(features)` → probability 0..1 + scam type candidates
8. `policy.decide(event, features, hits, score)` → `Decision` (action, scam_type, reasons, message key, delay minutes)
9. `store.insert_decision(decision)`
10. Schedule background tasks (SMS to payer/guardian, Glance report) WITHOUT awaiting them
11. `adapters.sandbox.to_response("payment.authorize", decision)` → JSON returned
12. Whole handler wrapped in `asyncio.wait_for(..., 1.5 s)`; on timeout/exception → allow + log error

## Directory layout
```
payguard/
├── CLAUDE.md
├── Makefile
├── pyproject.toml            # or requirements.txt
├── .env.example
├── config/
│   ├── thresholds.yaml
│   ├── messages.yaml
│   └── prefixes.yaml
├── app/
│   ├── main.py               # FastAPI app, routers, startup (load config, model, db)
│   ├── config.py             # settings from env + YAML
│   ├── models.py             # normalized events, FeatureVector, RuleHit, Decision
│   ├── adapters/
│   │   └── sandbox.py        # ONLY place with sandbox field names; parse_* and to_response
│   ├── capture.py            # raw payload capture to disk
│   ├── store.py              # SQLite schema + queries
│   ├── features.py           # feature computation from the event log
│   ├── sms_parse.py          # credit-alert detection → flags (text never stored)
│   ├── rules.py              # hard rules
│   ├── scoring.py            # heuristic score + optional GBT model
│   ├── policy.py             # action ladder, channel handling, downgrade to allowed actions
│   ├── messages.py           # message rendering by scam type + language
│   ├── sms_client.py         # network SMS API client (per-network creds)
│   ├── ledger.py             # LedgerClient interface: SandboxLedger | LocalLedger
│   ├── glance.py             # GlanceClient interface: MockGlance | HttpGlance
│   ├── guardian.py           # guardian enrolment, pending approvals, retry resolution
│   ├── ussd.py               # USSD app state machine
│   ├── routers/
│   │   ├── hooks.py          # /hooks/*
│   │   ├── ussd.py           # /ussd/payguard
│   │   └── admin.py          # /health, /admin/*, /dashboard
│   └── static/dashboard.html
├── scripts/
│   ├── seed_from_csv.py
│   ├── replay_eval.py
│   ├── train_model.py
│   └── capture_report.py
├── models/                   # trained model (gitignored)
├── data/raw/                 # sandbox CSVs (gitignored)
├── captures/                 # raw payload captures (gitignored)
└── tests/
    ├── fixtures/             # sample payloads (start synthetic, replace with captured)
    ├── test_rules.py
    ├── test_policy.py
    ├── test_scenarios.py     # Ama reversal, nephew delay, mule cash-out, etc.
    └── test_latency.py
```

## Interfaces (swap implementations without touching logic)
- `LedgerClient.has_matching_credit(payer, from_msisdn, amount, since) -> bool | None` (None = unknown)
- `LedgerClient.balance(msisdn) -> float | None`
- `GlanceClient.check(msisdn) -> GlanceRisk` and `GlanceClient.report(msisdn, category, note)`
- `SmsClient.send(to, text) -> None` (fire-and-forget, logs failures)

Pick `SandboxLedger` only if discovery shows a ledger/transaction-history endpoint. Otherwise `LocalLedger` answers from our own payment log (seeded from CSV + live payments).

## Concurrency and performance
- Single uvicorn worker (SQLite + in-process caches). That's plenty for a sandbox.
- SQLite WAL mode, indexes on (msisdn, ts) for every event table.
- Keep feature queries to indexed lookups over short windows (minutes to hours). No full scans in the request path.
- Model loaded once at startup. Inference on one row must be < 10 ms.
