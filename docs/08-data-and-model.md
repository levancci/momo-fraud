# 08. Data, replay evaluation and the model

## The data
Downloaded from the sandbox as CSVs into `data/raw/`. Expected tables (names and columns UNKNOWN until Gabby provides them): transactions, people, calls, sms, sims, complaints. ~100k transactions, ~4k wallets, ~22% fraudulent. Fully synthetic, so no privacy concerns in training, but keep the "never store SMS text" rule in the live store anyway.

## Step 1: schema discovery (`scripts/seed_from_csv.py --inspect`)
For each CSV print: row count, columns, dtypes, 3 example rows, null rates, and candidate columns for: timestamps, msisdns, amounts, fraud label, fraud/scam type, transaction type, channel. Then STOP and confirm the mapping with Gabby (or infer it confidently and write it to `config/csv_mapping.yaml`, then show him).

Key questions to answer from the data:
- Is the fraud label per transaction? Per incident? Is there a scam-type column? (determines binary vs multi-class model)
- Does the SMS table include text? (we can train `sms_parse` cues on it)
- Can calls/SMS be linked to transactions by msisdn + time?
- What's the per-transaction limit (for limit splitting)?

## Step 2: seeding (`make seed`)
Load history into the same SQLite tables with `source = 'seed'`: payments (status = seeded), calls, sms_flags (compute flags from text in the loader, then drop text), sims, menu events if derivable (PIN resets from complaints?). This makes first-time-recipient, account age and mule features work from minute one.

## Step 3: replay evaluation (`make replay`), THE most useful tool before the fraud console
Replay all historical events in timestamp order through the SAME code path the live API uses (adapters bypassed; build normalized events directly from CSV rows):
- start from an empty store (or seed only the first N days as history, replay the rest)
- for each event: write it, and for payments run features → rules → score → policy
- record (event, label, scam type label, decision)

Report:
- per scam type: % rejected, % delayed, % warned, % allowed (a warn counts as a partial stop)
- honest payments: % rejected, % delayed, % warned (false alarms; the delay rate is what costs honest users time)
- rule hit table: for each rule, hits on fraud vs honest (precision per rule). **Any reject rule with honest hits > 0.5% of its hits gets downgraded to delay** (print a warning)
- latency per event (p50/p95)

Use a time-based split: tune thresholds on the first 70% of time, report on the last 30%. Never tune on the reporting slice.

Caveat for the pitch: 22% fraud is far above real-world rates. Thresholds tuned here would be retuned on real traffic. Say this out loud.

## Step 4: the model (`make train`), optional, after rules work
- Features: exactly the `FeatureVector` fields, computed by the replay (guarantees no train/serve skew). Encode categoricals (channel, payment_type, glance level) as integers
- Model: `sklearn.ensemble.HistGradientBoostingClassifier` (handles NaN natively; set `class_weight="balanced"` or sample weights)
- Target: binary fraud label; if a scam-type label exists, train multi-class (none + types) instead
- Split: time-based 70/30
- Report: ROC-AUC, PR-AUC, per-type recall at the operating thresholds, honest-stop rate
- Save `models/payguard_gbt.joblib` with metadata: feature list, version, train date, metrics
- At startup: load if present, verify feature list matches, else log a warning and run rules-only
- Feature importances → print top 15 (good slide material)

## Optional: LLM-assisted labelling (offline only)
If scam types are missing, an LLM can label historical incidents offline from their event sequences (Gabby has Adaption Labs credits). Never in the request path. Validate a sample by hand.

## What NOT to do
- Don't tune on fraud console results directly by hardcoding attack signatures (judges will ask)
- Don't load the Glance seed file during evaluation
- Don't let the model override a hard-rule reject or a guardian stop
