# 07. Glance (Rancard) client

## What Glance is
A shared fraud-intelligence service for mobile numbers, run by Rancard. Banks, fintechs and telcos report suspicious numbers; every member can check them. It does not move money. It is NOT connected to the sandbox; we call it ourselves.

From the bootcamp, the two main calls:
- **Risk check** on a number → status, risk level, history
- **Fraud report** on a number with a category/type

Their suggested flow (which we follow): user starts transfer → check recipient → warn if reported → user continues or cancels → report confirmed scams back.

We do NOT have docs or an API key yet. Build behind an interface with a mock.

## Interface (`app/glance.py`)
```python
class GlanceRisk(BaseModel):
    msisdn: str
    level: Literal["none", "low", "medium", "high"]
    report_count: int
    categories: list[str]
    last_reported_at: datetime | None
    source: Literal["glance", "mock", "unavailable"]

class GlanceClient(Protocol):
    async def check(self, msisdn: str) -> GlanceRisk: ...
    async def report(self, msisdn: str, category: str, note: str | None = None) -> None: ...
```

## MockGlance (use now)
- Backed by the local `reports` table
- level: 0 reports → none; 1 → low; 2 → medium; ≥ 3 → high (thresholds in config)
- `report()` inserts into `reports` with source = "glance_mock"
- Optional seed file `data/glance_seed.csv` (msisdn, category, count) for demo setup ONLY. Never load it when measuring results against the fraud console, or we'd be cheating with labels. Controlled by `GLANCE_SEED=0/1` (default 0)

## HttpGlance (when access arrives)
- Env: `GLANCE_BASE_URL`, `GLANCE_API_KEY`, `GLANCE_MODE=mock|http`
- `check()`: 300 ms timeout; on timeout/error → `GlanceRisk(level="none", source="unavailable")` and DO NOT cache the failure
- Cache successful results in memory for `glance.cache_ttl_s` (default 600 s)
- `report()`: background only, retry once
- Map their risk levels/categories to ours in one function `map_glance_response()`. Keep their raw response in logs for debugging
- Category mapping from our ScamType: reversal_scam → "mistaken transfer / reversal", fake_promo → "fake promotion", pin_phishing → "PIN/OTP phishing", mule_chain → "mule account", others → "other". Adjust to their real category list

## How Glance feeds the engine
- `payee_glance_level` feature (score weight + R4 hard rule)
- Caller reputation at call.connect (C1, C3)
- Reports flow back from: payment rejects, SMS S1 rejects, USSD "report a scam number", guardian "stop" (only as low-weight report category "guardian_stopped")

## Pitch point
"When PayGuard blocks a scam, Glance learns about the number, so the next bank, fintech or telco is protected too."
