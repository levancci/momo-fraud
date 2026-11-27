# 09. Build plan (deadline: Saturday 12:00 noon)

Priorities are top-down. If time runs out, cut from the bottom. Each milestone ends with passing tests and a commit.

## M0: Skeleton + capture mode (45 min) [MUST]
- Project setup, Makefile, config loading, `.env.example`
- `/health`, all `/hooks/*` routes in capture mode returning allow, catch-all route
- SQLite schema created at startup
- Timeout wrapper (1.5 s → allow) + exception → allow
- Test: posting arbitrary JSON to any hook returns 200 allow in < 50 ms
- **Stop: ask Gabby to start the tunnel and run the sandbox integration prompt; wait for captures**

## M1: Adapters from real payloads (45 min) [MUST]
- `capture_report.py`; read captures; implement `adapters/sandbox.py` parse/to_response
- Replace fixtures with real payloads; adapter tests
- **Stop: confirm response format with Gabby; first real "warn" round-trip test in sandbox**

## M2: Event store + SMS/call/menu handling (1.5 h) [MUST]
- Store inserts for all event types (SMS flags only, never text)
- `sms_parse.py` + rules S1-S4 (unit tests with real MTN formats + typo variants)
- call rules C1-C3, menu rules M1-M2
- Seed loader stub (works with whatever CSVs exist)

## M3: Payment engine (2 h) [MUST]
- `features.py`, `rules.py` (R1-R7), heuristic `scoring.py`, `policy.py` incl. agent channel, fraudster-side, downgrade
- Scenario tests (`tests/test_scenarios.py`):
  1. Ama reversal: fake credit SMS from X → call from X → payment to X ⇒ reject R1
  2. Known recipient, normal amount ⇒ allow, no extra friction
  3. Nephew: new SIM calls, first-time recipient, 50% wallet ⇒ delay
  4. Mule: payee receives from 7 strangers (3 flagged) then cashes out ⇒ reject R3
  5. Agent channel warn ⇒ allow or delay, never warn
  6. Retry after delay with guardian stopped ⇒ reject; allowed ⇒ allow; no answer ⇒ warn
  7. Glance high + called payer 3 min ago ⇒ reject R4
  8. RTP from first-time requester ⇒ warn
- Latency test: 200 payment decisions, p95 < 300 ms

## M4: Delay, guardian, SMS client, USSD app (1.5 h) [MUST]
- `sms_client.py` with DRY_RUN default; per-network creds
- Delay rows + retry resolution; guardian enrolment; USSD state machine
- **Stop: ask Gabby for SMS API creds + USSD short code format**

## M5: Glance mock + dashboard (1 h) [SHOULD]
- MockGlance + interface; report-back side effects
- `/admin/*` endpoints + `/dashboard` live feed (table: time, point, parties, action badge, scam type, reasons; auto-refresh 2 s; counters at top)

## M6: Seed + replay evaluation (1.5 h) [SHOULD]
- Needs CSVs. `--inspect`, mapping, seed, replay report, threshold tuning on first 70%
- Print the rule precision table; downgrade weak reject rules

## M7: Fraud console loop (with Gabby) [MUST, but needs M3+]
- Gabby runs baseline (no PayGuard plugged in) BEFORE plugging in. Save numbers in `docs/results.md`
- Plug in, rerun, record stopped / held / got through per attack type + honest activity stopped
- Iterate thresholds (don't hardcode attack signatures)

## M8: Model (1.5 h) [COULD]
- train script, startup loading, blended score, feature importances

## M9: Polish [COULD]
- Twi/Ga/Ewe messages once written by a native speaker
- Rate limits on PayGuard SMS
- README for judges

## Definition of done
- [ ] All hooks answer valid sandbox responses in < 300 ms p95; never error out
- [ ] Ama reversal scenario rejected live in the sandbox, with a PayGuard SMS sent
- [ ] Delay + guardian flow works end to end with the USSD short code
- [ ] Dashboard shows decisions with readable reasons
- [ ] Fraud console before/after numbers recorded in `docs/results.md`
- [ ] No SMS text stored anywhere (grep the DB schema and logs)
- [ ] Rules-only mode works with the model file deleted
