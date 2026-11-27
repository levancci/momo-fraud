# 03. Sandbox integration (discovery first)

We do not yet know the exact request or response JSON for any decision point. This doc tells you how to find out safely, then how to lock it in.

## Phase 0: capture mode (build this first, ~30 min)
1. Implement `/hooks/{decision_point}` routes (see docs/04) that:
   - write the raw body + headers + timestamp to `captures/<decision_point>/<UTC ts>_<n>.json`
   - return the safest valid answer (allow) using the placeholder response shape below
   - never fail: wrap everything in try/except, always return 200 with allow
2. Also add a catch-all `POST /hooks/{anything}` so a mis-typed plug-in URL still gets captured.
3. Gabby starts a tunnel (docs/10), gives the sandbox AI assistant the URL (prompt in `sandbox-prompts.md`), and triggers each event in the sandbox:
   - an SMS between two sandbox phones
   - a call between two sandbox phones
   - a P2P payment from a customer phone via *170#
   - a P2P payment DURING an active call (to see what `onCallWith` contains)
   - a payment at an agent counter (cash out) and a merchant payment
   - a request-to-pay
   - a PIN reset / PIN change via menu, and a wrong PIN entry
   - a retry of a delayed payment (after we return delay once, manually)
4. Write `scripts/capture_report.py`: for each decision point, print the union of JSON keys with example values and types. Gabby pastes this back if you can't read `captures/` directly.

### Placeholder response (until the real format is confirmed)
```json
{ "decision": "allow" }
```
Ask Gabby for the exact response schema from the sandbox assistant BEFORE returning anything other than allow. Returning an invalid response triggers the plug-in fallback (carry on), so a wrong guess fails safe, but we don't want silent failures.

## Phase 1: lock in the adapter
Once payloads are known, implement in `app/adapters/sandbox.py`:
- `parse_payment(raw: dict) -> PaymentEvent`
- `parse_sms(raw: dict) -> SmsEvent`
- `parse_call(raw: dict) -> CallEvent`
- `parse_menu(raw: dict) -> MenuEvent`
- `to_response(decision_point: str, decision: Decision) -> dict`

Rules for the adapter:
- Tolerant parsing: missing optional fields become `None`, never crash
- Normalize MSISDNs to one format (e.g. `233XXXXXXXXX`); write `normalize_msisdn()` and use it everywhere
- Normalize timestamps to timezone-aware UTC
- Map sandbox payment types to our enum `PaymentType` (p2p, merchant, cash_out, cash_in, request_to_pay, bank_transfer, bill, airtime, other)
- Map channel to `Channel` (customer_phone, agent, api, unknown). This matters: warn = allow at agents
- Keep the original raw dict on the event as `raw` (in memory only; do not persist SMS raw)
- Replace synthetic fixtures in `tests/fixtures/` with real captured payloads (strip nothing; data is synthetic)

## Decision points we plug into
| Decision point | Our route | Allowed answers | What we do |
|---|---|---|---|
| `sms` | `/hooks/sms` | allow / warn / reject | Detect fake credit alerts / promo smishing; log flags; maybe reject |
| `call.connect` | `/hooks/call-connect` | allow / warn / reject | Log the call; warn or reject mass-calling new SIMs |
| `menu` | `/hooks/menu` | allow / warn / reject | Log PIN resets/changes, wrong PINs; reject PIN guessing |
| `payment.authorize` | `/hooks/payment-authorize` | allow / warn / delay / reject | Main decision |
| others (bank, switch) | `/hooks/{name}` | allow / reject | Capture only; allow (unless a hard rule clearly applies) |

Plug into all three networks (MTN, Telecel, AT) where the sandbox allows.

## Plug-in settings to request
- Timeout: default 2 s (don't ask for more; we target < 300 ms)
- Fallback on timeout/invalid answer: **carry on** (allow)
- Auth: if the sandbox supports a custom header, use `X-PayGuard-Key: <PAYGUARD_HOOK_SECRET>` and verify it. If not, accept unauthenticated (synthetic data, private sandbox) but log source IP

## Outbound: sending SMS
- Endpoint: `POST v1/sms/messages` with body `{ "to": "<msisdn>", "text": "<text>" }` on the NETWORK the recipient is on
- Credentials: client ID + API key issued by each network console's "API partners" tab (our team key does NOT work here)
- Base URL and auth header format: UNKNOWN → ask Gabby (from the sandbox assistant)
- Sender name: `PayGuard` (≤ 11 chars). Requested when creating the API partner, if configurable
- Network routing: `config/prefixes.yaml` maps prefixes to networks. If the sandbox's numbers don't follow real prefixes, discovery will show it; fall back to a lookup in our store (network field from events) or try each network

## Ledger / balance discovery
Ask (via Gabby) whether there's an endpoint to:
- fetch a wallet's recent transactions
- check whether a specific credit (from X to Y, amount Z, since T) happened
- fetch a balance
If yes → implement `SandboxLedger` with a 400 ms timeout and fall back to `LocalLedger` on timeout. If no → `LocalLedger` only.

## USSD app (our short code)
- Route: `POST /ussd/payguard`
- 3 s limit. Request/response format UNKNOWN → capture first, same as hooks
- Typical USSD apps receive: session id, msisdn, text/input so far, new-session flag; and return: text + whether to continue (CON) or end (END). Implement behind `adapters.sandbox.parse_ussd()` / `to_ussd_response()`

## Things to verify early (they change rules)
1. What `onCallWith` contains mid-call (if it's the other party's number, rule R7 in docs/05 becomes very strong)
2. Whether `payment.authorize` includes payer balance
3. Whether SMS hook includes full text and the sender ID
4. Whether SIM swap events reach any hook (otherwise SIM swap info only from CSV/SIM table snapshots)
5. Whether `afterDelay: true` retries include the same transaction reference (for matching delayed payments)
