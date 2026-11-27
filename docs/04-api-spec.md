# 04. API spec

## Endpoints

### Sandbox hooks (called by the sandbox)
| Method | Path | Purpose |
|---|---|---|
| POST | `/hooks/payment-authorize` | Main decision for payments |
| POST | `/hooks/sms` | SMS about to be delivered |
| POST | `/hooks/call-connect` | Call about to ring |
| POST | `/hooks/menu` | Menu action (PIN reset/change, etc.) |
| POST | `/hooks/{decision_point}` | Catch-all: capture + allow |

All hooks:
- Verify `X-PayGuard-Key` if `PAYGUARD_HOOK_SECRET` is set and the sandbox supports headers
- Capture raw payload when `CAPTURE_MODE=1`
- Respond within 1.5 s, else allow
- Return the sandbox's response format via `adapters.sandbox.to_response()`

### USSD app
| Method | Path | Purpose |
|---|---|---|
| POST | `/ussd/payguard` | Short code menu: guardian approvals, enrol/remove guardian, report a number, language |

### Admin / demo
| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | `{status, model_loaded, capture_mode, db_ok, version}` |
| GET | `/admin/decisions?limit=50&since=<iso>` | Recent decisions (newest first) |
| GET | `/admin/stats` | Counts by action, scam type, decision point; honest-stop estimate; p50/p95 latency |
| GET | `/admin/events?msisdn=<n>&minutes=60` | Timeline for one number (calls, SMS flags, payments, decisions) |
| POST | `/admin/guardians` | Enrol a guardian directly (demo setup): `{user_msisdn, guardian_msisdn, language}` |
| POST | `/admin/reports` | Add a scam report: `{msisdn, category, note}` |
| POST | `/admin/reset` | Clear live tables (keep seeded history). Protected by `ADMIN_TOKEN` |
| GET | `/dashboard` | Live feed page (polls `/admin/decisions` every 2 s) |

## Normalized models (`app/models.py`, pydantic v2)
```python
class Channel(str, Enum): customer_phone, agent, api, unknown
class PaymentType(str, Enum): p2p, merchant, cash_out, cash_in, request_to_pay, bank_transfer, bill, airtime, other
class Action(str, Enum): allow, warn, delay, reject
class ScamType(str, Enum):
    none, reversal_scam, pin_phishing, sim_swap, agent_fraud, mule_chain, fake_promo,
    request_to_pay_abuse, fake_merchant, relative_impersonation, limit_splitting, pin_guessing, unknown

class PaymentEvent(BaseModel):
    event_id: str                 # sandbox txn id/ref if present, else uuid
    ts: datetime
    network: str | None
    payer: str                    # normalized msisdn or account id
    payee: str
    payee_name: str | None
    amount: float
    currency: str = "GHS"
    payment_type: PaymentType
    channel: Channel
    payer_balance: float | None
    on_call_with: str | None      # normalized msisdn if present
    after_delay: bool = False
    initiated_by: str | None      # e.g. agent id / merchant id for cash_out / RTP
    raw: dict                     # in memory only

class SmsEvent(BaseModel):
    event_id: str; ts: datetime; network: str | None
    sender: str                   # msisdn or alphanumeric sender id
    sender_is_msisdn: bool
    recipient: str
    text: str                     # NEVER persisted
    raw: dict

class CallEvent(BaseModel):
    event_id: str; ts: datetime; network: str | None
    caller: str; callee: str
    caller_sim_registered_at: datetime | None
    prior_contact: bool | None
    caller_calls_today: int | None
    raw: dict

class MenuEvent(BaseModel):
    event_id: str; ts: datetime; network: str | None
    msisdn: str
    action: str                   # normalized: pin_reset, pin_change, wrong_pin, balance_check, other
    raw: dict

class SmsFlags(BaseModel):        # what we DO store about an SMS
    is_credit_alert_format: bool
    claimed_amount: float | None
    claimed_counterparty: str | None
    is_promo_format: bool         # "you have won", "claim your prize", "promo", fee requests
    has_link: bool
    link_is_official: bool | None
    mentions_pin_or_otp: bool

class RuleHit(BaseModel):
    rule_id: str                  # e.g. "R1_REVERSAL"
    action: Action                # action the rule demands (usually reject)
    scam_type: ScamType
    evidence: list[str]           # human-readable facts
    sources: set[str]             # subset of {"network", "ledger", "reputation", "guardian"}

class Decision(BaseModel):
    decision_id: str
    decision_point: str
    event_id: str
    ts: datetime
    action: Action
    score: float                  # 0..1
    scam_type: ScamType
    reasons: list[str]            # fired signals + rules, human-readable
    rule_ids: list[str]
    message_key: str | None       # key into messages.yaml
    message_text: str | None      # rendered (for warn screens)
    delay_minutes: int | None
    latency_ms: float
    model_version: str | None
```

## Response mapping
`adapters.sandbox.to_response(decision_point, decision)` translates our `Decision` into whatever the sandbox expects. Until confirmed, use:
```json
{ "decision": "allow|warn|delay|reject",
  "message": "<warn text, only for warn>",
  "delayMinutes": 10 }
```
`policy.downgrade(action, allowed_actions)` guarantees we never return an action the decision point doesn't accept:
- delay not allowed → reject if a hard rule fired, else warn (if allowed) else allow
- warn not allowed → allow (unless score ≥ reject threshold with 2+ sources → reject)

## SQLite schema (`app/store.py`)
```sql
CREATE TABLE calls (id TEXT PRIMARY KEY, ts TEXT, network TEXT, caller TEXT, callee TEXT,
  caller_sim_registered_at TEXT, prior_contact INTEGER, caller_calls_today INTEGER, source TEXT); -- source: live|seed
CREATE INDEX ix_calls_callee_ts ON calls(callee, ts);
CREATE INDEX ix_calls_caller_ts ON calls(caller, ts);

CREATE TABLE sms_flags (id TEXT PRIMARY KEY, ts TEXT, network TEXT, sender TEXT, sender_is_msisdn INTEGER,
  recipient TEXT, flags_json TEXT, source TEXT);          -- NO text column, ever
CREATE INDEX ix_sms_recipient_ts ON sms_flags(recipient, ts);

CREATE TABLE payments (id TEXT PRIMARY KEY, ts TEXT, network TEXT, payer TEXT, payee TEXT, amount REAL,
  payment_type TEXT, channel TEXT, status TEXT, source TEXT);  -- status: attempted|completed|rejected|delayed|seeded
CREATE INDEX ix_pay_payer_ts ON payments(payer, ts);
CREATE INDEX ix_pay_payee_ts ON payments(payee, ts);

CREATE TABLE menu_events (id TEXT PRIMARY KEY, ts TEXT, msisdn TEXT, action TEXT, source TEXT);
CREATE INDEX ix_menu_msisdn_ts ON menu_events(msisdn, ts);

CREATE TABLE sims (msisdn TEXT PRIMARY KEY, registered_at TEXT, last_swap_at TEXT, network TEXT);

CREATE TABLE decisions (id TEXT PRIMARY KEY, ts TEXT, decision_point TEXT, event_id TEXT, action TEXT,
  score REAL, scam_type TEXT, reasons_json TEXT, rule_ids_json TEXT, latency_ms REAL, payer TEXT, payee TEXT);

CREATE TABLE delays (id TEXT PRIMARY KEY, created_ts TEXT, delay_until TEXT, payer TEXT, payee TEXT,
  amount REAL, event_ref TEXT, scam_type TEXT, guardian_status TEXT,  -- pending|allowed|stopped|none
  resolved_ts TEXT);

CREATE TABLE guardians (user_msisdn TEXT PRIMARY KEY, guardian_msisdn TEXT, language TEXT,
  consent_ts TEXT, active INTEGER);

CREATE TABLE reports (id TEXT PRIMARY KEY, ts TEXT, msisdn TEXT, category TEXT, source TEXT, note TEXT);
CREATE INDEX ix_reports_msisdn ON reports(msisdn);

CREATE TABLE user_prefs (msisdn TEXT PRIMARY KEY, language TEXT);
```
Note: "payment completed" status. If the sandbox doesn't tell us whether an allowed payment completed, treat allowed payments as completed for feature purposes (good enough for the sandbox).

## Errors and logging
- Structured JSON logs to stdout: one line per decision with decision_id, point, action, scam_type, score, latency_ms, rule_ids
- Exceptions in hooks: log with stack trace, return allow
- Outbound failures (SMS, Glance): log, never raise into the request path
