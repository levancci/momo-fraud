# CLAUDE.md: PayGuard (InnoFemme Mobile Money Fraud Hackathon)

You are building **PayGuard**: a real-time fraud intervention API that plugs into a simulated Ghanaian mobile money sandbox. It watches SMS, calls, menu actions and payments, and answers each one with allow / warn / delay / reject in under 2 seconds.

Read these before writing code, in this order:
1. `docs/01-context.md`: the problem, the users, the hackathon, the constraints
2. `docs/02-architecture.md`: components, data flow, directory layout
3. `docs/03-sandbox-integration.md`: how the sandbox calls us (DISCOVERY FIRST)
4. `docs/04-api-spec.md`: every endpoint, internal models, response mapping
5. `docs/05-detection-engine.md`: features, hard rules, scoring, action policy
6. `docs/06-guardian-and-messaging.md`: delay + guardian flow, SMS, USSD app
7. `docs/07-glance.md`: scam-number reputation client (mock first)
8. `docs/08-data-and-model.md`: seeding from CSVs, replay evaluation, the model
9. `docs/09-build-plan.md`: milestones, order, definition of done
10. `docs/10-demo-and-deploy.md`: tunnel, demo scenarios, dashboard

## Non-negotiables
- **Never exceed the latency budget.** Sandbox timeout is 2 s. Our internal budget is 1.5 s, target p95 < 300 ms. On any internal timeout or exception, return "allow" (carry on). Our bugs must never block an honest user.
- **Discovery first.** We do NOT yet know the exact JSON the sandbox sends or expects. Never hardcode guesses into business logic. All sandbox-specific field names live in ONE module: `app/adapters/sandbox.py`. Business logic only sees normalized models from `app/models.py`.
- **Never store SMS text.** Process it in memory, store only derived flags (docs/05). Deliberate privacy-by-design choice we present to judges.
- **No LLM calls in the request path.** Rules + a gradient-boosted model only.
- **Every decision is explainable.** Log action, score, scam type and the fired signals/rules for every decision. Judges will ask "why was this blocked?"
- **Reject only on near-proof.** See docs/05 "Action policy". Unsure → delay. Less sure → warn.
- **Rules-only mode must work.** The model is optional. With no model file, the engine runs on hard rules + heuristic score.
- **Config over constants.** Thresholds in `config/thresholds.yaml`, user-facing text in `config/messages.yaml`, network prefixes in `config/prefixes.yaml`.
- **Do not machine-translate Twi.** Leave `[TWI]` placeholders. A native speaker fills them in.

## Human-in-the-loop moments (stop and ask)
You cannot see the sandbox UI. When you reach one of these, stop and ask Gabby for exactly what you need:
1. The public tunnel URL (after he starts ngrok/cloudflared)
2. Captured raw payloads for each decision point (or confirmation that capture mode is receiving them)
3. The sandbox's required RESPONSE format for each decision point
4. Network SMS API base URL + client ID + API key per network (each network console's "API partners" tab)
5. The sandbox CSV files (placed in `data/raw/`)
6. Fraud console baseline and after-numbers (he runs the console and pastes results)
7. The USSD short code assigned to our USSD app and its request/response format

## Stack
- Python 3.11+, FastAPI, uvicorn, pydantic v2
- SQLite (stdlib `sqlite3`, WAL mode) for the event store. One process, no ORM
- httpx (async) for outbound calls (SMS API, Glance)
- scikit-learn `HistGradientBoostingClassifier`, pandas, joblib
- PyYAML for config
- pytest + pytest-asyncio
- Plain HTML + vanilla JS for the demo dashboard (served by FastAPI)

## Commands (create these in a Makefile)
- `make dev`: uvicorn with reload on port 8000
- `make test`: pytest
- `make seed`: load CSVs from `data/raw/` into the event store history
- `make replay`: offline replay evaluation over CSV history
- `make train`: train the model, write `models/payguard_gbt.joblib`
- `make capture-report`: summarize captured payloads in `captures/`

## Working style
- Small commits per milestone. Tests for every hard rule using synthetic event sequences.
- Boring, readable code. 1-day hackathon build: no abstractions beyond the adapter boundary and the Glance / SMS / Ledger interfaces.
- When a doc and reality disagree (e.g. a captured payload has different fields), reality wins: update the adapter AND the doc section.
- Deadline: submission Saturday 12:00 noon. Follow milestone priorities in docs/09. If time runs short, cut from the bottom, never the top.
