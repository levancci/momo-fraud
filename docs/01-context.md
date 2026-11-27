# 01. Context

## The problem
Most mobile money (MoMo) fraud in Ghana is social engineering, not hacking. The victim presses every button herself because someone on the phone is telling her to. The most common scam ("reversal scam"):

1. Victim receives a fake SMS that looks like a MoMo credit alert: "Payment received for GHS 800.00 from KOFI M. Current Balance: ..." It comes from a regular phone number, and no money actually arrived.
2. Minutes later the same number calls: "I sent my child's hospital money to you by mistake, please send it back."
3. Victim dials *170# and sends real money while the scammer stays on the line coaching her.
4. The scammer or a mule account cashes out at an agent within minutes. The money is gone.

Rancard quoted at the bootcamp: the Bank of Ghana recorded almost 25,000 fraud cases last year, up nearly half, about 97% in mobile money and e-wallets.

## Who we design for (the worst case)
- Basic feature phone, no internet, no apps
- Low or no literacy; may navigate *170# from memory
- Rural, often transacts through a MoMo agent
- Actively coached on the phone ("ignore any warning, it's a system bug")

So all intelligence sits on the operator side. The victim only experiences: a warning on screen, a delayed payment, an SMS, or a call-screen warning.

## The hackathon
- InnoFemme Mobile Money Fraud Hackathon, KNUST, Kumasi, 26-28 Nov 2026
- Track: **03 Social Engineering Intervention Systems** ("slow it down, just enough")
- Track criteria: stops 60%+ of scams in testing; adds under 10 s to a normal transfer; 70%+ of testers would keep using it
- Submission: **Saturday 12:00 noon**
- Women-led, equity-focused event: judges care about women's financial autonomy (affects the guardian feature, docs/06)

## The sandbox (confirmed by the sandbox's AI assistant and the bootcamp)
- Private simulated MoMo world per team: MTN, Telecel, AT, 6 banks, a GhIPSS switch, agents, merchants, customer care
- Simulated data: 100,000+ transactions, ~4,000 wallets, ~22% fraudulent, fully synthetic. Tables: transactions, people, calls, SMS, SIM cards, complaints (CSV download)
- We act as the operator. Our API plugs into **decision points**:
  - `payment.authorize`: allow / warn / delay / reject. Delay refuses the payment for N minutes; the retry arrives with `afterDelay: true`
  - `menu`, `SMS`, `call.connect`: allow / warn / reject
  - everything else (bank transfers, switch routing): allow / reject
- `call.connect` provides: caller, callee, caller SIM registration date, whether they've called each other before, how many numbers the caller rang today
- `payment.authorize` includes `onCallWith` for the payer (contents during a live call undocumented: VERIFY)
- No live call feed or calls endpoint. `calls.csv` is historical only
- **Warnings only show on the customer phone UI.** At an agent counter or via API, warn = allow
- Several APIs on one decision point: strictest answer wins
- Timeout: 2 s per decision point (USSD apps: 3 s). On timeout the plug-in fallback applies (we set "carry on")
- We can send SMS via each network's API (`POST v1/sms/messages` with `to`, `text`), using a client ID + key from that network console's "API partners" tab. Sender name max 11 chars
- We cannot place voice calls
- We can create USSD short codes / apps
- Fraud console: runs simulated attacks; each incident ends **stopped** (victim lost nothing), **held before cash-out**, or **got through**, plus which step stopped it. Simulated victims heed warnings only sometimes; fraudsters never. False alarms = honest activity stopped. Results only on the console page
- 11 attack types: reversal scam, PIN phishing, SIM swap, agent fraud, mule chain, fake promo, request-to-pay abuse, fake merchant, relative impersonation, limit splitting, PIN guessing (simulator only)

## Real MTN message formats (from a real phone)
- Sender shows as `MobileMoney` (a sender name alone proves nothing)
- Received: `Payment received for GHS <amt> from <sender>. Current Balance: GHS <bal>. Available Balance: GHS <bal>. Reference: <ref>. Transaction ID: <id>. TRANSACTION FEE: <fee>`
- Sent: `Payment made for GHS <amt> to <recipient>. Current Balance: ...`
- Cash out: `Cash Out made for GHS<amt> to <agent>. ... Please do not pay any fees to the Agent.`
- Spacing, commas, capitals vary. Never rely on exact string matches. The real check is the ledger: does a matching credit exist?

## Real-world positioning
- MTN Ghana already blocks SMS that mimic transaction alerts (stated publicly, Jan 2026)
- Ghana Chamber of Telecommunications runs a shared blocklist; public reports via 419
- Telecel's privacy notice: logs call/message metadata, keeps no message content (we copy this standard)
- Our differentiator: we connect SMS → call → payment → cash-out at the moment of payment, and act automatically

## Sister build (not in this repo)
**SafeSend** lives inside the sandbox's own *170# flow (interceptor screens). PayGuard is the intelligence layer. Pitch line: "SafeSend fixes the screen. PayGuard decides when the screen matters."
