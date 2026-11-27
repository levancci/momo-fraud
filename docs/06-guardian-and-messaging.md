# 06. Guardian flow, SMS and USSD app

## Why a guardian
The victim is being coached on the phone. Anything she sees, the scammer can talk her past. A trusted person reached on a separate channel (SMS to a different phone) is out of the scammer's reach. And for users who can't read, the guardian reads for them.

## Equity safeguards (non-negotiable; judges at a women-led event will check)
- **She chooses** the guardian and gives consent (enrolment via our USSD menu on her own phone, or by an agent with her present; demo can use `/admin/guardians`)
- **She can remove** the guardian anytime through the USSD menu, no questions asked
- **The guardian sees only** "<name> is sending GHS X to a new number". Never her balance, history, or other transactions
- **"Stop" cancels one payment only.** It never locks her account or future payments
- **No answer = she decides.** If the guardian doesn't answer by the retry, the payment goes through (with one more warning on her phone)
- Store only: user msisdn, guardian msisdn, language, consent timestamp, active flag

## Delay + guardian sequence
```
payment.authorize (high risk)
   └─► PayGuard returns DELAY (delay_minutes, default 10)
         ├─► SMS payer:    sms.delay
         └─► guardian enrolled?
               ├─ yes → SMS guardian: sms.guardian_request  (status = pending)
               └─ no  → status = none

guardian dials *<short code>#  → "1. Pending requests"
   └─► sees: "Ama is sending GHS 400 to a new number (0551234567). 1 Allow  2 Stop"
         ├─ 1 → status = allowed → SMS payer: sms.guardian_allowed
         └─ 2 → status = stopped → SMS payer: sms.guardian_stopped

payer retries after the delay → payment.authorize with afterDelay: true
   └─► policy step 3 (docs/05): stopped → reject · allowed → allow · none/pending → warn (phone) / allow (agent)
```

## USSD app (`/ussd/payguard`, 3 s limit)
State machine keyed by session id (in-memory dict with 5-minute expiry is fine).

```
CON PayGuard
1. Requests to approve
2. Add/change my guardian
3. Remove my guardian
4. Report a scam number
5. Language

1 → list pending delays where guardian_msisdn = caller (max 3, newest first)
     "Ama is sending GHS 400 to new number 055xxxx567. 1 Allow 2 Stop"
     → END "Done. Ama has been told." / "Stopped. The money stays with Ama."
     (no pending → END "No requests right now.")
2 → "Enter your guardian's number:" → "Confirm: 024xxxx321 will be told about risky payments.
     They will NOT see your balance. 1 Yes 0 No" → END "Guardian added. Remove anytime: option 3."
     Background: SMS guardian sms.guardian_enrolled
3 → "Remove your guardian 024xxxx321? 1 Yes 0 No" → END "Guardian removed."
4 → "Enter the scam number:" → "What happened? 1 Fake 'money sent by mistake' 2 Fake prize 3 Asked for PIN 4 Other"
     → END "Thank you. This number is now flagged." (local report + Glance report)
5 → "1 English 2 Twi 3 Ga 4 Ewe" → END "Saved."
```
Keep every screen under ~160 characters. The request/response wire format is unknown: implement `adapters.sandbox.parse_ussd()` / `to_ussd_response()` after capture.

## SMS client (`sms_client.py`)
- One client, per-network credentials from env: `SMS_<NETWORK>_BASE_URL`, `SMS_<NETWORK>_CLIENT_ID`, `SMS_<NETWORK>_API_KEY` (NETWORK ∈ MTN, TELECEL, AT)
- Route by recipient's network (prefix map, or the network seen on that number's events)
- `POST {base}/v1/sms/messages` body `{ "to": msisdn, "text": text }`; auth header format to be confirmed (try `X-Client-Id` + `X-Api-Key` only after Gabby confirms; don't guess silently, make it configurable `SMS_AUTH_STYLE`)
- 2 s timeout, 1 retry, log failures. Never in the request path
- `DRY_RUN_SMS=1` → log the SMS instead of sending (default on until creds exist)
- Cap: max 3 PayGuard SMS per recipient per 10 minutes (avoid spamming)

## Message writing rules (`config/messages.yaml`)
- Grade-6 English. Short sentences. ≤ 160 chars for SMS, ≤ ~120 chars for warn text
- Anti-coaching first: "If someone on the phone is telling you what to press, STOP."
- Name the specific trick when we know it
- Never blame the victim
- Every language has the same keys. Twi/Ga/Ewe entries start as `"[TWI] <english>"` placeholders until a native speaker writes them
- Sender name: `PayGuard`
