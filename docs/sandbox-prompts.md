# Sandbox AI assistant prompts

Three prompts. Paste each one into the sandbox AI assistant as a separate message, in order.
- Prompt 1: build SafeSend (Idea 1)
- Prompt 2: get a SafeSend demo guide
- Prompt 3: connect PayGuard (Idea 2) to the sandbox

## Before you start: checkpoints keep the two builds apart
Both builds change how payments behave. If both run at once, the fraud console can't tell which one did the work. So:
1. Import the simulated data (if you haven't), then save a checkpoint called `00-baseline`
2. Run a baseline fraud test and write down the numbers
3. Build SafeSend → save `safesend-v1` → run the fraud test → write down the numbers
4. Roll back to `00-baseline` → connect PayGuard → save `payguard-v1` → run the fraud test
5. (Optional, if time) Combined: SafeSend + PayGuard together → `combined-v1`

## Does SafeSend need anything outside the sandbox?
Probably not. It's all *170# flow changes, which the assistant can make. Three things to watch:
- **Ledger check (interceptor ③):** the flow needs to look up whether money really arrived from a number. Prompt 1 asks the assistant to confirm it can. If it can't, the fallback is a tiny external USSD app (PayGuard's server can host it in 20 minutes), connected through a placeholder API
- **Twi screens:** you or a teammate write them. Don't let the assistant translate
- **Warnings are partial in the fraud console:** simulated victims heed warnings only some of the time, so SafeSend's numbers will be lower than PayGuard's. That's expected and honest. SafeSend's pitch is "zero data, ships next month"

---

## Prompt 1: Build SafeSend

```
I want to build "SafeSend": interceptor screens inside the customer *170# mobile money flow. Before you change anything:

STEP 0 — Check and report first
1. Save a checkpoint named "00-baseline" (if one doesn't exist yet).
2. Tell me plainly whether you can do each of these inside the *170# flow, and if not, the closest thing you CAN do:
   a. Branch the flow on conditions (e.g. "has this payer ever sent to this number before?", "amount as % of balance")
   b. Look up the wallet's transaction history during the session (did money arrive FROM a given number in the last 24 hours, and how much?)
   c. Show a confirm key that changes randomly each time (e.g. "Press 7 to continue")
   d. Hold a payment for 10 minutes and refuse retries of the same payer→payee until then
   e. Send an SMS to the customer from the network
   f. Record a "reported number" list visible in the back office
   g. Change the request-to-pay approval screen and the cash-out PIN prompt
Wait for my "go ahead" after you report. Do not silently skip anything you can't do.

STEP 1 — Build (after I say go ahead)
Apply to the MTN *170# flow first. If it's simple, apply the same logic to Telecel and AT. Keep every screen under 160 characters.

Definitions:
- "First-time recipient" = the payer has not sent money to this number in the last 90 days
- "Small amount" = under GHS 100 (skip all interceptors)
- "Large share" = 50% or more of the payer's balance
- "Drain" = 80% or more of the payer's balance
- Random key = a digit from 2-9, never 1 or 0, new every time

Send-money flow (Transfer Money → MoMo User):
After the payer enters the number, confirms it, and enters the amount:

A. If known recipient OR amount < GHS 100 → go straight to the normal reference + PIN screens (no extra screens). Only change: the PIN screen text (see screen F).

B. If first-time recipient AND amount ≥ GHS 100 → show screen ①:
   "Sending GHS {amt} to {NAME}.
   {number}
   You have never sent money to this number.
   1. I know this person
   2. I don't know them
   0. Cancel"
   - 1 → if amount ≥ 50% of balance → screen P, else → reference + PIN (screen F)
   - 2 → screen P (remember "doesn't know them")
   - 0 → end: "Payment cancelled."

C. Screen P:
   "Why are you sending?
   1. Buying goods/service
   2. Returning money sent to me by mistake
   3. Someone asked me to pay (prize, fee, MTN staff)
   4. Family/friend
   5. Other"
   - 1 → screen G
   - 2 → ledger check (screen ③a or ③b)
   - 3 → screen ② and mark this payment for HOLD after PIN
   - 4 → if they chose "I don't know them" OR amount ≥ 80% of balance → screen ②, else → screen F
   - 5 → screen ②; if amount ≥ 80% of balance, mark for HOLD

   Screen G:
   "Buying from someone new?
   Never pay before you see the goods. Use a MoMoPay merchant ID if they have one.
   1. Continue  0. Cancel"
   - 1 → if amount ≥ 80% → screen ② (mark for HOLD), else → screen F
   - 0 → end: "Payment cancelled."

D. Ledger check (when the answer is "returning money sent by mistake"): look for money received FROM the number being paid, in the last 24 hours.
   ③a — No matching credit:
   "NO money came to you from this number today.
   Do NOT send anything.
   Real mistakes are reversed by MTN. You never send back.
   1. Report number
   0. Cancel"
   - 1 → add the number to the reported list → end: "Number reported. Thank you."
   - 0 → end: "Payment cancelled."
   (No option to continue. Nothing arrived, so there's nothing to return.)

   ③b — Matching credit found:
   "GHS {received_amt} did come from {NAME} at {time}.
   Don't send it yourself. The sender must ask MTN to reverse it.
   1. Let MTN reverse it
   2. Send it back myself
   0. Cancel"
   - 1 → log a reversal request in customer care → end: "Reversal request logged. MTN will contact you."
   - 2 → screen F, with the amount capped at the amount received
   - 0 → end: "Payment cancelled."

E. Screen ② (anti-coaching stop), with a random key K:
   "STOP. Is someone on the phone telling you what to press?
   That is a scam. Hang up.
   Press {K} to continue
   0. Cancel"
   - K → reference, then screen F (keep the HOLD mark if set)
   - anything else → end: "Payment cancelled. Dial *170# to try again."

F. PIN screen (every payment, every path):
   "Send GHS {amt} to {NAME}.
   {number}. Fee GHS {fee}.
   MTN will NEVER call to ask for this PIN.
   Enter PIN to confirm:"
   - correct PIN + HOLD mark → screen H
   - correct PIN, no HOLD → normal success screen and SMS
   - wrong PIN → keep the existing behaviour

G. Screen H (cool-off hold, 10 minutes):
   "Payment PAUSED 10 min.
   No money has left you.
   Hang up. Call someone you trust.
   To send, dial *170# again after {time}."
   Send SMS to the payer: "Your payment of GHS {amt} to {number} is paused. If someone on the phone told you to send it, it is a scam."
   - Retry before the time → show screen H again with the time left
   - Retry after the time → normal flow, but add "This payment was paused. Still want to send?" above the PIN line on screen F

Request to pay (pop-up or My Wallet → My Approvals), screen ⑤:
   "REQUEST TO TAKE MONEY
   {REQUESTER} wants GHS {amt} FROM you.
   Money will LEAVE your wallet.
   4. Approve  0. Reject"
   - 4 → if first-time requester AND amount ≥ 50% of balance → screen ② first; then PIN screen: "Approve GHS {amt} to {REQUESTER}. MTN will NEVER call to ask for this PIN. Enter PIN:"
   - 0 → end: "Request rejected. No money left your wallet."

Allow Cash Out: change the customer's PIN prompt to:
   "CASH OUT GHS {amt} to {AGENT NAME}.
   Only enter your PIN if you are at this shop right now.
   Enter PIN:"

STEP 2 — Test data
Create these customers (MTN unless stated) and history:
- Ama Mensah — victim, balance GHS 1,012.50
- Yaw Boateng — Ama has sent him money 3 times in the last month
- Kofi Asare — scammer, SIM registered 2 days ago, has never transacted with Ama
- Esi Owusu — has genuinely sent Ama GHS 200 today (for the ③b test)
- QuickShop — merchant that can send request-to-pay
- Kumasi MoMo Shop — agent

STEP 3 — Save a checkpoint named "safesend-v1" and give me a table: each screen/rule above, whether it's live, and anything you changed or couldn't do.
```

---

## Prompt 2: SafeSend demo guide

```
Using the SafeSend build in checkpoint "safesend-v1", write me a step-by-step demo guide I can follow live in front of judges. For each scenario tell me: which device/QR to open (customer phone, agent console, back office), which customer to use, exactly what to dial and press, the screen I should see after each press, and what to point out to the judges. Keep each scenario under 2 minutes.

Scenarios, in this order:
1. Normal transfer: Ama sends GHS 50 to Yaw (known recipient). Show there are no extra screens, only the new PIN line.
2. Reversal scam blocked: Kofi texts Ama a fake "Payment received for GHS 800.00 from KOFI A." message, calls her, then Ama tries to send GHS 800 to Kofi → picks "I don't know them" → "Returning money sent to me by mistake" → ledger check says no money came → she reports the number. Show the report in the back office.
3. Coached victim: same as 2, but Ama picks "Other" (as a scammer would tell her) → anti-coaching screen with the random key → she presses 0. Then repeat and press the right key → show that a wrong key cancels too.
4. "Someone asked me to pay": Ama picks option 3 → anti-coaching → PIN → payment on HOLD for 10 minutes + SMS. Show a retry during the hold.
5. Real mistaken payment: Esi really sent Ama GHS 200 → Ama picks "Returning money" → ledger check finds it → "Let MTN reverse it" → show the reversal request in customer care.
6. Request to pay: QuickShop sends a request → show the "REQUEST TO TAKE MONEY" screen and that 1 does nothing, 4 approves.
7. Cash out at the agent: show the new PIN prompt.

Then:
- Explain how to run the fraud console against this checkpoint, which numbers to read, and how to compare them with the "00-baseline" run.
- Tell me how to reset between demo runs (roll back to "safesend-v1", or what to clear).
- List anything that might go wrong live (e.g. the hold timer still running from a rehearsal) and how to fix it fast.
```

---

## Prompt 3: Connect PayGuard to the sandbox

Before pasting: start PayGuard on your laptop with `CAPTURE_MODE=1`, start the tunnel, and replace `<PUBLIC_URL>` and `<SECRET>` below.

```
I'm connecting an external fraud-prevention API called "PayGuard" to this sandbox. Please roll back to checkpoint "00-baseline" first, so SafeSend's changes are NOT active.

PART A — Tell me exact formats first (I'll pass these to my developer). For each decision point below, show me:
- an example request JSON exactly as it will be sent to my API, with every field explained
- the exact response JSON my API must return, for every allowed answer (allow, warn, delay, reject), including where the warning text and delay minutes go
- the timeout, and what happens on timeout or an invalid response
Decision points: payment.authorize, SMS, call.connect, menu (PIN reset, PIN change, wrong PIN), and any bank/switch decision points.
Also answer:
1. What does onCallWith contain in payment.authorize while the payer is on a live call?
2. Does payment.authorize include the payer's balance? The channel (customer phone vs agent vs API)? The payment type (P2P, merchant, cash out, request to pay)?
3. When a payment I delayed is retried (afterDelay: true), does it keep the same transaction reference?
4. Does the SMS decision point include the full message text and the sender ID or number?
5. Is there an API I can call to get a wallet's recent transactions, check whether a specific credit happened, or get a balance? Give me the endpoint, auth and an example.
6. Do SIM swap events reach any decision point?
7. What's the per-transaction limit for P2P transfers?

PART B — Configure (after Part A):
1. Plug my API into these decision points on ALL three networks (MTN, Telecel, AT):
   - payment.authorize → <PUBLIC_URL>/hooks/payment-authorize
   - SMS → <PUBLIC_URL>/hooks/sms
   - call.connect → <PUBLIC_URL>/hooks/call-connect
   - menu → <PUBLIC_URL>/hooks/menu
   - any bank/switch decision points → <PUBLIC_URL>/hooks/<decision-point-name>
2. Timeout: keep the default 2 seconds. Fallback on timeout or invalid response: CARRY ON (allow), not refuse.
3. If plug-ins support a custom header, send: X-PayGuard-Key: <SECRET>
4. SMS sending: in each network's console, create an API partner for PayGuard and give me the client ID, API key, base URL and the exact auth format for POST v1/sms/messages. Set the sender name to "PayGuard" if possible.
5. Create a USSD short code (e.g. *789# if free) that points to <PUBLIC_URL>/ussd/payguard. Show me the exact request my endpoint receives and the response format it must return (continue vs end session). Confirm the 3-second limit.

PART C — Test data:
Create these customers (MTN unless stated):
- Ama Mensah — victim, balance GHS 1,012.50
- Efua Mensah — Ama's sister (her guardian), Telecel
- Yaw Boateng — Ama has sent him money 3 times in the last month
- Kofi Asare — scammer, SIM registered 2 days ago, never transacted with Ama
- Kwame Ofori — a mule account
- Kumasi MoMo Shop — agent

PART D — Help me capture payloads. Tell me exactly how to trigger each of these so my API receives one of each:
1. An SMS from Kofi to Ama
2. A call from Kofi to Ama
3. A P2P payment from Ama to Yaw via *170#
4. A P2P payment from Ama to Kofi WHILE Kofi is on a call with Ama
5. A cash out at Kumasi MoMo Shop
6. A merchant payment and a request to pay
7. A PIN reset, a PIN change, and a wrong PIN entry
8. A dial of the PayGuard USSD short code

PART E — Save a checkpoint named "payguard-v1" and give me a summary table: everything configured, every URL, every credential location, and anything you couldn't do.
```

## After Prompt 3
- Give Claude Code: the Part A formats, the Part B credentials and the USSD format. It's built to stop and ask for exactly these
- Put the CSVs from the sandbox into `payguard/data/raw/`
- Run the fraud console on `00-baseline` first if you haven't, then on `payguard-v1`
