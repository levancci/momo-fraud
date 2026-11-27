# 10. Running, tunnelling and demoing

## Run locally
```bash
cp .env.example .env        # fill in what you have
make dev                    # uvicorn app.main:app --reload --port 8000
```

## Expose to the sandbox (tunnel)
The sandbox must reach our laptop over HTTPS.

**Preferred: ngrok with a free static domain** (the URL never changes, so the sandbox plug-ins don't need reconfiguring after a restart):
```bash
ngrok config add-authtoken <token>
ngrok http --url=<your-static-domain>.ngrok-free.app 8000
```
**Alternative: cloudflared quick tunnel** (no account; URL changes every restart, so plug-ins must be updated each time):
```bash
cloudflared tunnel --url http://localhost:8000
```
After starting: open `<public-url>/health` from a phone on mobile data to confirm it's reachable.

Venue Wi-Fi tip: if the tunnel is unstable, tether the laptop to a phone hotspot. Keep the laptop plugged in and disable sleep.

## Environment variables (`.env.example`)
See the file. Key ones: `CAPTURE_MODE`, `PAYGUARD_HOOK_SECRET`, `ADMIN_TOKEN`, `DRY_RUN_SMS`, `SMS_<NET>_*`, `GLANCE_MODE`, `GLANCE_SEED`, `MODEL_PATH`, `DB_PATH`.

## Demo dashboard
`<public-url>/dashboard`: live table of decisions with action badges (green allow, yellow warn, orange delay, red reject), scam type, and the reasons list. Counters at the top: total decisions, rejects, delays, warns, median latency. Project it during the pitch while a teammate runs the scenarios on sandbox phones.

## Demo scenarios (run in this order)
Use sandbox phones: **Ama** (victim, MTN), **Kofi** (scammer, new SIM), **Efua** (Ama's guardian), **Yaw** (Ama's regular contact).

1. **Normal life (no friction):** Ama sends GHS 50 to Yaw (sent before). Dashboard: allow, ~ms latency. Point: honest users feel nothing
2. **Reversal scam, blocked three times:**
   - Kofi texts Ama "Payment received for GHS 800.00 from KOFI M. Current Balance: GHS 1,012.50..." → SMS rejected (S1); Ama gets a PayGuard SMS instead
   - Kofi calls Ama → call-screen warning (C2: new SIM, no prior contact, many calls today; prime Kofi by having him call several numbers first, or set calls_today via the sandbox)
   - Ama tries to send GHS 800 to Kofi → reject (R1). Show the reasons on the dashboard
3. **Unsure case → delay + guardian:** a new number claiming to be Ama's nephew calls, Ama sends GHS 400 → delay. Efua gets the SMS, dials the short code, presses 2 (Stop). Ama retries after the delay → reject (R2). Show the equity safeguards slide
4. **Mule cash-out:** send small amounts to one mule account from several victims (some flagged), then attempt cash out → reject (R3), "held before cash-out"
5. **Fraud console:** show before/after numbers from `docs/results.md`

## Pitch talking points tied to the build
- "PayGuard steps in at four moments: the fake SMS, the scam call, the payment, and the cash-out"
- "We reject only on near-proof; unsure cases get a short delay; honest transfers see nothing"
- "We never store message text, only flags (the same standard Telecel publishes)"
- "Answers in milliseconds, well inside the 2-second limit; if we ever fail, the payment goes through"
- "The guardian protects people who can't read, and can never control her money"
- Limits we say honestly: relative impersonation is hardest; thresholds tuned on synthetic 22%-fraud data would be retuned on real traffic; real deployment runs inside the operator
