# 05. Detection engine

Three layers, in order: **features → hard rules → score → policy**. All thresholds come from `config/thresholds.yaml` (names in `backticks` below). Tune them with `make replay` once CSVs are available.

## 1. SMS handling (`/hooks/sms`, `sms_parse.py`)
Compute `SmsFlags` from the text in memory, then discard the text.

- `is_credit_alert_format`: case-insensitive, whitespace/punctuation tolerant match for credit-alert language: "payment received", "you have received", "received GHS", "cash in received", "credit alert", "new balance", "current balance", "transaction id". Score it: ≥ 2 of these cues → true. Fraudsters insert typos on purpose, so also try a fuzzy match (e.g. normalized Levenshtein ≤ 2 per keyword, or simple character-class normalization: 0→o, 1→l, remove spaces inside words)
- `claimed_amount`: first amount after GHS / GH¢ / ¢ (regex tolerant of "GHS800", "GHS 800.00", "GH¢ 800")
- `claimed_counterparty`: name/number after "from"
- `is_promo_format`: "you have won", "winner", "promo", "prize", "claim", "lucky", "reward", combined with a fee/pay/send request
- `has_link`, `link_is_official` (official = `mtnmymomo.onelink.me` or other domains we whitelist in config)
- `mentions_pin_or_otp`: "PIN", "OTP", "code", "verification" + "send/share/tell"

### SMS rules
| Rule | Condition | Action |
|---|---|---|
| S1_FAKE_CREDIT | `is_credit_alert_format` AND `sender_is_msisdn` (a regular number, not an official sender ID) | **reject** (block the SMS). Background: send the recipient a PayGuard SMS (`sms.fake_credit_blocked`) |
| S2_PROMO_SMISH | `is_promo_format` AND `sender_is_msisdn` | warn (if allowed) else allow + flag |
| S3_PIN_SMISH | `mentions_pin_or_otp` AND `sender_is_msisdn` | warn + flag |
| S4_BAD_LINK | `has_link` AND NOT `link_is_official` AND (credit or promo format) | warn + flag |

Always store the flags row (even on allow). The payment engine uses these flags later.

Note: if the official MoMo sender in the sandbox is also a plain number (discovery will show), add it to `config/prefixes.yaml: official_senders` so it's never flagged.

## 2. Call handling (`/hooks/call-connect`)
Store the call. Then:
| Rule | Condition | Action |
|---|---|---|
| C1_MASS_NEW_SIM | caller SIM age ≤ `call_connect.new_sim_days` AND `prior_contact` false AND `caller_calls_today` ≥ `call_connect.mass_calls_reject` AND (Glance level high OR ≥ 1 report on caller) | **reject** |
| C2_SUSPECT_CALLER | caller SIM age ≤ `new_sim_days` AND no prior contact AND `caller_calls_today` ≥ `mass_calls_warn` | warn (message `call.suspect_caller`) |
| C3_REPORTED_CALLER | caller has Glance high OR ≥ `reports.min_for_warn` reports AND no prior contact | warn |

## 3. Menu handling (`/hooks/menu`)
Store the event. Then:
| Rule | Condition | Action |
|---|---|---|
| M1_PIN_GUESSING | ≥ `pin_guessing.wrong_pins` wrong PINs for this msisdn within `pin_guessing.window_minutes` | **reject** further attempts in the window |
| M2_PIN_RESET_AFTER_CALL | PIN reset/change AND a call from a non-contact in the last `windows.recent_contact_minutes` AND that caller is a suspect (C2 conditions or reported) | warn (message `menu.pin_reset_warning`); reject if caller Glance high |

## 4. Payment features (`features.py → FeatureVector`)
All lookups are indexed and windowed. `now` = event ts.

| Feature | Definition |
|---|---|
| `first_time_recipient` | No payment payer→payee in last `first_time_lookback_days` (seeded + live) |
| `prior_txn_count` | Count payer→payee payments in lookback |
| `wallet_share` | amount / payer_balance (None if balance unknown) |
| `payee_called_payer_min` | Minutes since last call payee→payer (None if none in `recent_contact_minutes`) |
| `payee_sms_payer_min` | Minutes since last SMS payee→payer |
| `fake_credit_from_payee` | Any `sms_flags` row to payer within `fake_credit_lookback_minutes` with `is_credit_alert_format` where sender = payee OR claimed_counterparty matches payee, AND `ledger.has_matching_credit(payer, payee, claimed_amount ± ledger_match_tolerance_pct, since=sms_ts - 5 min)` is False |
| `fake_credit_any` | Same as above but sender ≠ payee (scammer used another number to text) |
| `real_credit_from_payee` | Ledger shows a real credit payee→payer in the last 24 h (for genuine send-backs) |
| `on_call_with_payee` | `on_call_with` == payee |
| `on_call_with_suspect` | `on_call_with` is set and is a suspect caller (C2 conditions, reported, or Glance ≥ medium) |
| `payee_sim_age_days` | From `sims` or the latest call event for payee |
| `payee_calls_today` | From latest call event for payee as caller |
| `payer_sim_swap_hours` | Hours since payer's last SIM swap (None if unknown) |
| `payer_pin_reset_hours` | Hours since payer's last PIN reset/change |
| `payee_unique_senders_window` | Distinct payers → payee in last `mule.unique_senders_window_hours` |
| `payee_flagged_inbound_window` | Payments → payee in that window that we delayed/rejected or that are linked to fake-credit flags |
| `payee_account_age_days` | Days since payee first seen in any table |
| `payee_glance_level` | none / low / medium / high (300 ms timeout, cached) |
| `payee_report_count` | Our own reports on payee |
| `split_count_window` | payer→payee payments in last `limit_splitting.window_minutes` |
| `near_limit` | amount ≥ `limit_splitting.near_limit_ratio` × per-transaction limit (limit from config, discover real limit) |
| `is_rtp_first_time_requester` | payment_type == request_to_pay AND first time with that requester |
| `is_merchant_new` | payment_type == merchant AND payee_account_age_days ≤ `merchant.new_days` |
| `channel`, `payment_type`, `after_delay` | From event |

Signal **sources** (for the "2 independent sources" reject rule):
- `network`: call/SMS-derived (payee_called_payer, fake credit SMS part, on_call_with, SIM age, calls_today, SIM swap)
- `ledger`: money-flow derived (no matching credit, mule pattern, wallet share, split count)
- `reputation`: Glance level, our reports
- `guardian`: guardian answer

## 5. Payment hard rules (`rules.py`)
| ID | Name | Condition | Action | Scam type |
|---|---|---|---|---|
| R1 | Reversal scam | `fake_credit_from_payee` (network: SMS + ledger: no credit) | **reject** | reversal_scam |
| R1b | Reversal via other number | `fake_credit_any` AND `payee_called_payer_min` ≤ recent AND first_time_recipient | **reject** | reversal_scam |
| R2 | Guardian said stop | `after_delay` AND matching delay row has guardian_status = stopped | **reject** | (scam type of the delay) |
| R3 | Mule cash-out | payment_type ∈ {cash_out, p2p, bank_transfer} by an account whose `payee_unique_senders_window` (as payee) ≥ `mule.unique_senders_min` AND flagged inbound ≥ `mule.flagged_inbound_min` | **reject** | mule_chain |
| R4 | Confirmed scam recipient on the line | payee Glance high (or reports ≥ `reports.min_for_reject`) AND (`payee_called_payer_min` ≤ recent OR `on_call_with_payee`) | **reject** | inferred from flags, else unknown |
| R5 | Limit splitting, second round | `split_count_window` ≥ `limit_splitting.count_min` AND near_limit AND a delay already issued for this pair in the window | **reject** | limit_splitting |
| R6 | Account takeover drain | `payer_sim_swap_hours` ≤ `sim_swap.recent_hours` AND `payer_pin_reset_hours` ≤ `sim_swap.recent_hours` AND first_time_recipient AND wallet_share ≥ `amounts.drain_share` | **delay** (not reject: real people lose phones) | sim_swap |
| R7 | Paying the scam caller live | `on_call_with_payee` AND first_time_recipient AND (payee SIM age ≤ new_sim_days OR payee_calls_today ≥ mass_calls_warn) | **delay** | relative_impersonation or reversal_scam if fake credit present |

Hard rules with action reject always win. Delay rules set a floor (action at least delay).

## 6. Score (`scoring.py`)
### Heuristic score (always available)
Start at 0, add points, clip to [0, 1]:
| Signal | Points |
|---|---|
| fake_credit_from_payee | +0.60 |
| fake_credit_any | +0.30 |
| payee_called_payer_min ≤ recent | +0.25 |
| payee_sms_payer_min ≤ recent | +0.10 |
| on_call_with_payee | +0.25 |
| on_call_with_suspect | +0.20 |
| first_time_recipient | +0.15 |
| wallet_share ≥ drain_share | +0.20 (else ≥ large_share: +0.10) |
| payee SIM age ≤ new_sim_days | +0.15 |
| payee_calls_today ≥ mass_calls_warn | +0.20 |
| payer_sim_swap_hours ≤ recent | +0.30 |
| payer_pin_reset_hours ≤ recent | +0.25 |
| payee Glance high / medium | +0.35 / +0.15 |
| payee_report_count ≥ 1 | +0.20 |
| mule pattern on payee | +0.30 |
| is_rtp_first_time_requester | +0.20 |
| is_merchant_new | +0.15 |
| split_count_window ≥ count_min | +0.20 |
| prior_txn_count ≥ 2 (known recipient) | −0.30 |
| amount < amounts.small_ghs | −0.15 |
Put these weights in `thresholds.yaml: heuristic_weights` so they can be tuned.

### Model score (optional, docs/08)
If `models/payguard_gbt.joblib` exists: `score = 0.6 × p_model + 0.4 × heuristic`. Otherwise `score = heuristic`.

### Scam type
1. If a hard rule fired → its scam type
2. Else if the model is multi-class → argmax over scam classes (if p ≥ 0.4)
3. Else map the strongest signal group: fake credit → reversal_scam; promo flags → fake_promo; SIM swap/PIN reset → sim_swap / pin_phishing; RTP → request_to_pay_abuse; new merchant → fake_merchant; split → limit_splitting; mule → mule_chain; call from new SIM + first-time recipient → relative_impersonation; else unknown

## 7. Action policy (`policy.py`)
```
hits = hard rules
if any hit.action == reject:                         action = reject
elif score >= risk.reject and len(sources) >= 2:     action = reject
elif score >= risk.delay or any hit.action == delay: action = delay
elif score >= risk.warn:                             action = warn
else:                                                action = allow
```
Then adjust:
1. **Agent / API channel:** warn = allow there. If action == warn and channel != customer_phone: escalate to delay when score ≥ `risk.agent_escalate`, else allow
2. **Fraudster-side actions** (scam type mule_chain, agent_fraud, or payer is a suspected scammer): never warn (fraudsters ignore warnings). warn → delay if score ≥ `risk.agent_escalate` else allow
3. **Retry after delay** (`after_delay: true`): find the delay row (match by event_ref if the sandbox keeps it, else payer+payee+amount within delay window):
   - guardian stopped → reject (R2)
   - guardian allowed → allow
   - no guardian or no answer → warn on customer phone with `warn.after_delay` text; allow at agents
   - BUT if a new hard reject rule fires on fresh evidence (e.g. the scammer called again during the delay and is now Glance high) → reject
4. **Downgrade** to the decision point's allowed actions (docs/04)
5. Set `message_key` by scam type + action (config/messages.yaml), render in user language (default English)

### What is never enough to reject on its own
first-time recipient · large amount · recent SIM swap · new SIM · one Glance report · late night · relative-impersonation signals. These raise the score; they never satisfy a reject rule alone.

## 8. Side effects (background tasks, never awaited in the request)
| Action | Side effect |
|---|---|
| reject (payment) | SMS payer: message by scam type (`sms.reject.<scam_type>`); Glance report + local report on payee if scam_type ∈ {reversal_scam, fake_promo, pin_phishing, mule_chain} |
| delay | Create delay row; SMS payer (`sms.delay`); if guardian enrolled → SMS guardian (`sms.guardian_request`) and set guardian_status = pending, else none |
| reject (SMS S1) | SMS recipient `sms.fake_credit_blocked`; local report on sender |
| warn | nothing extra |

## 9. Explainability
`reasons` must be readable by a judge, e.g.:
- "Payee 0551234567 sent a credit-alert-style SMS to payer at 10:02 (regular number)"
- "Ledger: no GHS 800 credit from 0551234567 to payer since 09:57"
- "Payee called payer 2 min ago; payee SIM registered 2 days ago; payee rang 74 numbers today"
- "Rule R1_REVERSAL fired → reject"
