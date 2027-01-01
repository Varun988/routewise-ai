# RouteWise AI

> **Status:** India-focused multimodal journey-discovery backend MVP under active development. **Checkpoint: 1 January 2027.** Booking, payment, ticket issuance, and guaranteed availability are **out of scope**.
>
> **Evidence convention:** **Verified current** = terminal output/source supplied during this checkpoint; **Reported earlier** = older milestone output, not rerun here; **Implemented / unverified** = code exists but live end-to-end behavior is unproven; **Planned** = not complete. This is a synthesis of supplied source and outputs, not an independent full-repository audit.

## 1. Product and operating principles

RouteWise AI discovers and compares Indian journeys using trains, buses, flights, and combinations of modes. Users can select cheapest or fastest, journey date, permitted modes, fare/duration ceilings, transfer count, RAC, and unknown-availability policy. The goal is **feasible and transparent** travel alternatives, not an unsupported claim to have searched every operator.

- Use a **reviewed transportation graph** to shortlist city paths and avoid exponential provider queries.
- Resolve exact airport, railway station, and bus boarding/dropping IDs before trusting a leg.
- Convert provider fares to **integer paise** and preserve timezone-aware departures, arrivals, and `observed_at`.
- Build routes using deterministic schedule/transfer checks and preference-aware ranking.
- Distinguish `UNCONFIRMED`, waitlist, RAC, conditional self-managed connections, and verified evidence.
- Never invent unpriced local transfers, first/last-mile fares, or confirmed bookings.
- Keep model/agent interpretation separate from deterministic planning, validation, and ranking.

**Out of scope:** booking/payment, local transport APIs, guaranteed door-to-door cost, and exhaustive nationwide coverage. A 200 API response is not a ticket guarantee.

## 2. Architecture and exact V2 flow

Modular monolith, **not microservices**:

```text
React 18 + TypeScript + Vite frontend
  -> FastAPI routewise.api.main:app
      -> POST /api/v1/search-v2
          -> api/v2.py: validate request + unique search_scope UUID
          -> api/system_a_integration.py: reviewed path shortlist
          -> provider_topology_discovery.py: optional edge source
          -> candidate_discovery.py: bounded graph candidates
          -> located_multimodal_pipeline.py: plan + exact stop resolution
          -> multimodal_provider_coordinator.py: dedup + execution budget
          -> provider_guard.py: rate/cache/circuit + ledger reservation
          -> existing Kiwi / AbhiBus / rail adapters
          -> canonicalize OptionPreview inventory
          -> inventory_route_integration.py: routes, conditional options
          -> API: warnings, coverage, route legs and verification flags
      -> POST /api/v1/agent/chat: intent, clarification and refinement
      -> research endpoints (see current OpenAPI)
  -> SQLite provider credit ledger; optional inventory/session caches
```

**Source-reviewed call chain:** `api/v2.py` wraps `search_with_system_a` in `config.guard.search_scope('v2-' + uuid4().hex)`. System A delegates to `search_with_topology_source`, which delegates to `search_discovered_located_network`, which calls `search_located_network`. The located pipeline sends `max_queries` to `plan_provider_queries` and `max_executions` to `execute_multimodal_plan`. The coordinator executes through the guard and validates normalized `OptionPreview` objects. The 1 January 2027 **flight-only** live test exercised this path successfully.

**Transportation graph vs. LangGraph:** transportation graph is the route/query-planning data structure. LangGraph would be an agent workflow framework. A `ROUTEWISE_LANGGRAPH_ENABLED` setting alone does not prove an installed LangGraph workflow. Similarly, Groq/session settings exist, but their current runtime behavior requires separate audit; avoid repeating older categorical claims that no LLM or durable session code exists.

### Key files

```text
backend/src/routewise/
  core/config.py
  api/main.py
  api/v2.py
  api/v2_config.py
  api/live_startup.py
  api/system_a_integration.py
  live_v2_binding.py            # NOT under api/
  provider_topology_discovery.py
  candidate_discovery.py
  located_multimodal_pipeline.py
  multimodal_provider_coordinator.py
  provider_guard.py
  provider_query_planner.py
  location_pipeline_bridge.py
  inventory_route_integration.py
  inventory_cache_store.py
  live_quote_adapters.py
  bus_v2_binding.py
  providers/kiwi_mcp.py
  providers/guarded_kiwi.py
  providers/abhibus_mcp.py
  providers/rail_http.py
  providers/persistent_budget.py
  providers/live_budget_policy.py
backend/tests/
backend/routewise_v2_kiwi_flight_candidate.py  # top-level test helper
backend/data/provider_ledger.sqlite           # local SQLite, not source code
frontend/src/components/JourneyResults.tsx
```

## 3. Centralized configuration: `.env` and overrides

### 3.1 How settings actually load

`backend/src/routewise/core/config.py` defines `RouteWiseSettings(BaseSettings)` using `SettingsConfigDict(env_file=str(BACKEND / '.env'), extra='ignore')`. `BACKEND` resolves to the backend directory. **Process environment overrides `backend/.env`.** `get_settings()` deliberately creates a fresh settings instance per call to support monkeypatched tests. Pydantic validates numeric bounds and boolean values; API keys are `SecretStr`.

**Milestone 4B, verified:** `providers/kiwi_mcp.py` and `providers/guarded_kiwi.py` now check centralized `get_settings().routewise_live_flight_enabled` rather than raw `os.getenv`, eliminating a mismatch where `.env` enabled startup but the adapter could still reject calls. The installer modified only these existing modules and an existing Kiwi test, backed up the files, and ran **30 passing focused offline tests**. A separate import-path correction enabled **2 additional passing tests**. No network calls occurred during installation.

### 3.2 Full observed settings reference

The defaults below come from the supplied `core/config.py`, not from assumptions about production activation.

| Environment variable | Default | Purpose / limitations |
|---|---|---|
| `ROUTEWISE_V2_CONFIG_PATH` | unset | Reviewed V2 network and registry JSON; required for meaningful V2 routes |
| `ROUTEWISE_MULTI_TERMINAL_ENABLED` | false | Optional multiple-terminal behavior |
| `ROUTEWISE_SYSTEM_A_DB` | unset | Optional reviewed System A DB; configured file must exist |
| `ROUTEWISE_RESEARCH_GRAPH_DB` | unset | Nationwide research evidence, not provider inventory |
| `ROUTEWISE_LIVE_RAIL_ENABLED` | false | Rail live opt-in; credential and ledger needed |
| `ROUTEWISE_COMMUNITY_RAIL_DATASET` | unset | Optional absolute JSON dataset path; startup checks path/size |
| `ROUTEWISE_LIVE_FLIGHT_ENABLED` | false | First Kiwi opt-in; checked by Kiwi adapter |
| `ROUTEWISE_ENABLE_KIWI` | false | Second Kiwi opt-in; both must be true at startup |
| `ROUTEWISE_REVIEWED_BUS_CONFIG` | unset | Curated bus selections and point mappings; nonempty value activates bus binding |
| `ROUTEWISE_RAIL_API_KEY` | secret/unset | Rail credential; never log or commit |
| `ROUTEWISE_PROVIDER_LEDGER_DB` | unset | Existing absolute SQLite path required for live providers |
| `ROUTEWISE_LIVE_MAX_QUERIES` | 6 (1–20) | Maximum planned queries **per search** |
| `ROUTEWISE_LIVE_MAX_EXECUTIONS` | 6 (1–20) | Maximum attempted provider executions **per search** |
| `ROUTEWISE_GUARD_CALLS_PER_WINDOW` | 3 (1–100) | Process-local provider rate window |
| `ROUTEWISE_GUARD_CALLS_PER_SESSION` | 6 (1–100) | Process-local guard-instance total |
| `ROUTEWISE_BUS_MAX_QUOTES` | 2 (1–10) | Curated bus quotation cap |
| `ROUTEWISE_RAIL_TIMEOUT_SECONDS` | 6 (1–60) | Rail HTTP timeout |
| `ROUTEWISE_INVENTORY_CACHE_DB` | empty | Optional absolute SQLite normalized-inventory cache, **not ledger** |
| `ROUTEWISE_INVENTORY_CACHE_TTL_SECONDS` | 60 (1–3600) | Inventory cache freshness seconds |
| `ROUTEWISE_RAIL_CACHE_TTL_SECONDS` | 30 (1–3600) | Rail cache TTL seconds |
| `ROUTEWISE_LEDGER_CALLS_PER_SEARCH` | 12 (1–100) | Persistent calls/search ceiling |
| `ROUTEWISE_LEDGER_CREDITS_PER_SEARCH` | 12 (1–100) | Persistent credits/search ceiling |
| `ROUTEWISE_LEDGER_CALLS_DAILY` | 60 (1–10000) | Persistent calls/day ceiling |
| `ROUTEWISE_LEDGER_CREDITS_DAILY` | 60 (1–10000) | Persistent credits/day ceiling |
| `ROUTEWISE_LEDGER_CALLS_MONTHLY` | 600 (1–100000) | Persistent calls/month ceiling |
| `ROUTEWISE_LEDGER_CREDITS_MONTHLY` | 600 (1–100000) | Persistent credits/month ceiling |
| `ROUTEWISE_LANGGRAPH_ENABLED` | false | Feature flag; does not prove workflow implementation |
| `ROUTEWISE_GROQ_ENABLED` | false | Opt-in model integration; verify actual runtime path |
| `GROQ_API_KEY` | secret/unset | Model credential; never print |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Configured model name; availability can change |
| `ROUTEWISE_GROQ_TIMEOUT_SECONDS` | 20 (1–120) | Model timeout seconds |
| `ROUTEWISE_GROQ_MAX_COMPLETION_TOKENS` | 300 (1–4096) | Completion cap, not full spending budget |
| `ROUTEWISE_AGENT_RESEARCH_GRAPH_ENABLED` | false | Agent research evidence opt-in |
| `ROUTEWISE_AGENT_SESSION_DB` | unset | Optional session database; current activation needs audit |
| `ROUTEWISE_AGENT_SESSION_TTL_SECONDS` | 604800 (60–2592000) | Session TTL, default seven days |

`GuardPolicy` code defaults also include 60-second window, 120-second in-memory TTL, 3 failures to open a circuit, and 60-second cooldown. **Effective live calls/window and calls/session are passed from settings by `live_v2_binding.py`**, so do not mistake dataclass defaults for actual startup limits.

### 3.3 Safe `backend/.env.example` template

This is a **template**, not a statement that an `.env.example` file currently exists. Keep real `.env` out of Git. Change machine-specific paths as necessary.

```dotenv
# Reviewed local V2 graph (verify file exists)
ROUTEWISE_V2_CONFIG_PATH=/workspaces/routewise-ai/backend/data/external/multimodal_research/v2_mixed_mode_candidate.json
ROUTEWISE_MULTI_TERMINAL_ENABLED=false
ROUTEWISE_SYSTEM_A_DB=
ROUTEWISE_RESEARCH_GRAPH_DB=

# Safe opt-in defaults
ROUTEWISE_LIVE_FLIGHT_ENABLED=false
ROUTEWISE_ENABLE_KIWI=false
ROUTEWISE_LIVE_RAIL_ENABLED=false
ROUTEWISE_REVIEWED_BUS_CONFIG=
ROUTEWISE_COMMUNITY_RAIL_DATASET=
ROUTEWISE_RAIL_API_KEY=

# Persistent accounting (the SQLite file must exist for live startup)
ROUTEWISE_PROVIDER_LEDGER_DB=/workspaces/routewise-ai/backend/data/provider_ledger.sqlite
ROUTEWISE_LIVE_MAX_QUERIES=6
ROUTEWISE_LIVE_MAX_EXECUTIONS=6
ROUTEWISE_GUARD_CALLS_PER_WINDOW=3
ROUTEWISE_GUARD_CALLS_PER_SESSION=6
ROUTEWISE_BUS_MAX_QUOTES=2
ROUTEWISE_RAIL_TIMEOUT_SECONDS=6
ROUTEWISE_LEDGER_CALLS_PER_SEARCH=12
ROUTEWISE_LEDGER_CREDITS_PER_SEARCH=12
ROUTEWISE_LEDGER_CALLS_DAILY=60
ROUTEWISE_LEDGER_CREDITS_DAILY=60
ROUTEWISE_LEDGER_CALLS_MONTHLY=600
ROUTEWISE_LEDGER_CREDITS_MONTHLY=600

# Optional inventory cache, distinct from provider ledger
ROUTEWISE_INVENTORY_CACHE_DB=
ROUTEWISE_INVENTORY_CACHE_TTL_SECONDS=60
ROUTEWISE_RAIL_CACHE_TTL_SECONDS=30

# Agent/model options
ROUTEWISE_LANGGRAPH_ENABLED=false
ROUTEWISE_GROQ_ENABLED=false
ROUTEWISE_AGENT_RESEARCH_GRAPH_ENABLED=false
ROUTEWISE_AGENT_SESSION_DB=
ROUTEWISE_AGENT_SESSION_TTL_SECONDS=604800
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
ROUTEWISE_GROQ_TIMEOUT_SECONDS=20
ROUTEWISE_GROQ_MAX_COMPLETION_TOKENS=300
```

**Secret and file hygiene:** Prefer Codespaces secrets or secure environment injection. Do not share `cat backend/.env` or commit secrets, ledger DB, inventory/session DBs, raw provider responses, or backup copies. Keep `.env.example` sanitized. A configured API key/flag does not prove provider readiness.

### 3.4 Safe effective-config check

```bash
cd /workspaces/routewise-ai
backend/.venv/bin/python - <<'PY'
from pathlib import Path
from routewise.core.config import get_settings
s = get_settings()
for name in ('routewise_enable_kiwi','routewise_live_flight_enabled',
             'routewise_live_rail_enabled','routewise_live_max_queries',
             'routewise_live_max_executions'):
    print(name, getattr(s, name))
path = s.routewise_provider_ledger_db
print('ledger_configured', bool(path))
print('ledger_exists', bool(path and Path(path).is_file()))
print('bus_configured', bool(s.routewise_reviewed_bus_config))
PY
```

**Verified preflight, 1 January 2027:** Kiwi disabled, live flights disabled, rail disabled, bus unconfigured, max queries 6, max executions 6, ledger configured and existing. The subsequent Kiwi acceptance used **temporary process overrides**, not permanent `.env` changes.

## 4. Live startup, guard, and provider semantics

`api/live_startup.py` calls `configure_live_v2(app)` when a valid V2 config exists. No provider call occurs at startup. Kiwi activates only when **both** live-flight and Kiwi flags are true; live bus/flight require an existing **absolute** ledger path. The binding refuses to replace existing provider adapters. Rail additionally requires a credential and station mapping; bus requires reviewed `selections` and `point_mappings`. `live_v2_binding.py` creates a new `V2Config` with the existing guard, adapters, and configured caps.

**Kiwi MCP:** Existing `providers/kiwi_mcp.py` performs one read-only `search-flight` request to `https://mcp.kiwi.com` using `curl` (30-second curl max, 35-second subprocess timeout, 2 MB response cap). It accepts structured MCP content, not untrusted text, validates Indian IATA codes and one-way nonstop segments, converts INR to integer paise, normalizes IST-aware timestamps, and labels offers `UNCONFIRMED`, `PROVIDER_QUOTE`, `verified=False`, `booking_guaranteed=False`. It does not book flights.

**Guard execution:** `ProviderGuard` has opt-in authorization, sliding-window rate checks, guard-instance call caps, circuit breaker, in-memory cache, optional SQLite inventory cache and duplicate-query leases, and persistent ledger reservation. It serializes execution per guard instance. **Rate/session state is process-local, not a distributed rate limiter**. When an uncached request is authorized, the ledger reserves before the external call; failures can still consume a credit. Cached results may avoid a new reservation. Multi-process and production load behavior need separate tests.

**Request isolation:** `api/v2.py` creates a new `v2-<uuid>` with `search_scope()` per HTTP search. The guard uses that context-specific ID for reservations, falling back to `v2-startup-fallback` only outside the request scope. Query/execution limits are **per request**, not a global one-call switch.

## 5. Persistent credit ledger: configuration, schema, limits, evidence

The existing `providers/persistent_budget.py` provides `PersistentCreditLedger`, a SQLite accounting mechanism with atomic reservations. This is **not** a billing system or a provider invoice. A reservation of `credits=1` is an internal budget unit, not a verified rupee charge. The ledger is **separate** from `SQLiteInventoryCache`; do not casually use the same database file for both.

**Verified ledger path:** `/workspaces/routewise-ai/backend/data/provider_ledger.sqlite`.

**Configured limits, previously initialized:** `(12, 12, 60, 60, 600, 600)` = calls/search, credits/search, calls/day, credits/day, calls/month, credits/month. Provider guard rate/window limits and V2 query/execution limits are additional layers, not replacements.

### 5.1 Actual schema, verified read-only

```text
reservations
  id INTEGER
  search_id TEXT
  provider TEXT
  credits INTEGER
  day TEXT
  month TEXT
```

### 5.2 Actual live Kiwi reservation, verified 1 January 2027

```text
id        1
search_id v2-77f4d85477b6453ca03a6a92a52007d3
provider  kiwi
credits   1
day       2027-01-01
month     2027-01
```

**This closes the single-call ledger acceptance:** the live Kiwi execution created one persisted reservation with its own request ID. It does not prove all daily/monthly budget exhaustion, cache hit, failed call, restart, or concurrency cases.

### 5.3 Read-only ledger audit command

```bash
cd /workspaces/routewise-ai
backend/.venv/bin/python - <<'PY'
import sqlite3
from routewise.core.config import get_settings
path = get_settings().routewise_provider_ledger_db
assert path, 'Ledger not configured'
con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
for row in con.execute('SELECT id, search_id, provider, credits, day, month FROM reservations ORDER BY id DESC LIMIT 10'):
    print(row)
print('Usage by provider/day:')
for row in con.execute('SELECT provider, day, COUNT(*), SUM(credits) FROM reservations GROUP BY provider, day ORDER BY day DESC, provider'):
    print(row)
con.close()
PY
```

Never delete or reset the ledger to recover credits. Provider failures may still be reserved. `attempted_queries` counts coordinator attempts, not guaranteed distinct billable HTTP connections.

## 6. Verification and provider status

### 6.1 Milestone 4B: centralized Kiwi configuration, **verified**

- Existing Kiwi adapter and guarded bridge aligned with `get_settings()`.
- Focused offline regression: **30 passed**.
- Separate Kiwi candidate tests after adding `backend` to `PYTHONPATH`: **2 passed**.
- Existing files backed up under `backend/milestone4b_kiwi_backup_*`.
- No live calls during installer.
- **32 tests across two runs** is not a claim that the full backend suite was rerun.

### 6.2 Milestone 4C: controlled live Kiwi V2, **verified**

**Request:** Bengaluru → Delhi, departure **20 January 2027**, `CHEAPEST`, `allowed_modes=["FLIGHT"]`, `max_transfers=0`, `max_results=5`, unknown availability allowed. Temporary localhost-only server on port 8001, live Kiwi flags on, rail/bus off, `max_queries=1`, `max_executions=1`, guard calls/session 1. Exactly **one deliberate** HTTP POST, with no automatic retry.

| Live API evidence | Value |
|---|---|
| HTTP status | 200 |
| Data mode | `UNVERIFIED_PROVIDER_PREVIEW` |
| `complete` | true (pipeline completeness, **not** market completeness) |
| Planned / attempted | 1 / 1 |
| Skipped / failed | 0 / 0 |
| Inventory previews | 11 |
| Successful / inventory mode | FLIGHT |
| Returned standard routes | 5 |
| Cached queries | 0 |
| Execution truncated | false |
| Optimality guaranteed | false |
| Warning | `CITY_ACCESS_EGRESS_NOT_PRICED` |
| Ledger | 1 `kiwi` credit reserved under unique V2 search ID |

Returned direct flight quotes at test time, **not bookable guarantees**:

| Flight | Quoted fare | Duration | Exact stop IDs |
|---|---:|---:|---|
| AI2758 | ₹10,075 | 175 min | `air:BLR` → `air:DEL` |
| QP1381 | ₹10,982 | 180 min | `air:BLR` → `air:DEL` |
| QP1816 | ₹11,022 | 160 min | `air:BLR` → `air:DEL` |
| QP1811 | ₹11,022 | 170 min | `air:BLR` → `air:DEL` |
| QP1301 | ₹11,022 | 175 min | `air:BLR` → `air:DEL` |

The API reports fares in paise, e.g. `1007500` = ₹10,075. **Verified chain:** Kiwi communication → normalized flight previews → existing V2 route construction → API response → persisted ledger reservation. This is stronger than synthetic/offline tests, but does not establish confirmed seats, global cheapest fare, all providers, or production reliability.

**Interpretation note:** `provider_calls_made_by_audit=0` in `query_plan_safety` describes the *static audit* itself, not the live execution; the execution report shows one attempted provider query.

### 6.3 AbhiBus, **earlier reported; current acceptance pending**

Existing AbhiBus MCP, `live_quote_adapters.py`, `bus_v2_binding.py`, and reviewed bus selections/point mappings exist. Earlier user outputs reported real bus search, structured seat/fare quotation, and conditional Bengaluru → Hyderabad bus plus Hyderabad → Delhi flight results. **These were not rerun in the 1 January flight-only test**; the latest config preflight showed bus unconfigured. Search-level fare may differ from seat-specific quote. Verify exact boarding/dropping IDs, availability freshness, provider credits, and a single bus-only V2 acceptance before declaring the bus path complete.

### 6.4 Railway, **partially verified; train-bearing V2 pending**

Existing rail HTTP/request planner/ledger policy and optional community dataset exist. Earlier live responses included an NDLS→ADI `DESTINATION_NOT_IN_ROUTE` discrepancy while NDLS→SBIB returned availability. Root cause remains unproven; investigate when rail is prioritized. A four-edge reviewed graph previously contained Delhi→Ahmedabad TRAIN, not a useful Bengaluru→Delhi train path. Lack of train output in that scenario is not proof of provider outage.

### 6.5 Earlier combined and synthetic results, **historical only**

The prior README reported a combined 5 January 2027 search with 4 planned/attempted queries, 28 previews, 10 standard routes, and 4 conditional bus→flight options. This is **reported earlier**, not part of the new Kiwi-only acceptance. The bus-to-airport transfer at Hyderabad was unpriced, so conditional totals were only known leg fares. Synthetic train→bus→flight frontend demonstrations are useful UI evidence, **not live inventory**.

## 7. Availability, connections, and completeness semantics

- `schedule_feasible=true` is not `verified_itinerary=true` or `booking_guaranteed=true`.
- `UNCONFIRMED` is not confirmed; waitlist and RAC are separate preferences.
- Stop changes must use explicit transfer records or remain conditional self-managed.
- First/last-mile and unpriced local transfer costs must not silently become zero.
- Provider quote age comes from `observed_at`; stale offers need revalidation.
- `CHEAPEST`/`FASTEST` rank returned candidates, not all services in India.
- Deduplication should preserve distinct departure, fare product, and offer identity, not collapse all offers with the same flight number.
- `complete=true` is internal pipeline status; `optimality_guaranteed=false` is honest coverage disclosure.

## 8. Agent and frontend status

**Agent:** `POST /api/v1/agent/chat` and intent/refinement were reported working earlier. Current settings expose Groq, session DB, and LangGraph flags; prior development also reportedly added agent/session/model-related modules. **Audit the actual current agent route, model client, session persistence, and startup flags before asserting either that these features are absent or that they are production-ready.** An LLM may interpret and explain but must not bypass V2's guard, deterministic validation, or credit budget. `execute_search=false` is the safe default for no-provider-call intent tests.

**Frontend:** React/TypeScript/Vite UI exists, was previously built successfully, and displays V2 journey/agent components. Production authentication, live activation, accessibility, and current runtime behavior were **not revalidated** by the Kiwi-only terminal acceptance. Backend reliability remains the priority. Do not use old screenshots as evidence of current behavior without a fresh upload and explicit review.

## 9. API contracts

### `POST /api/v1/search-v2`

Reviewed `V2Request` fields:

| Field | Constraint |
|---|---|
| `origin`, `destination` | Required 1–120-character strings |
| `departure_date` | Required ISO date |
| `priority` | `CHEAPEST` or `FASTEST` |
| `allowed_modes` | Optional nonempty list of `TRAIN`, `BUS`, `FLIGHT` |
| `max_transfers` | 0–3; default 2 |
| `max_results` | 1–10; default 10 |
| `allow_rac` | Boolean, default false |
| `allow_unknown_availability` | Boolean, default true |
| `max_fare_paise` | Optional nonnegative integer |
| `max_duration_minutes` | Optional positive integer |
| `arrive_by` | Optional timezone-aware datetime |

Response includes `routes`, `conditional_routes`, `search_coverage`, `provider_coverage`, warnings, city candidates/comparisons, and explicit `booking_guaranteed=false`, `live_verified=false`, `optimality_guaranteed=false`, `first_last_mile_included=false`. A 200 means processed, not booked.

### `POST /api/v1/agent/chat`

```json
{"message":"Bangalore to Delhi on 2027-01-20 cheapest no waitlist","execute_search":false}
```

Follow-up/session fields and current runtime semantics should be checked against installed OpenAPI and agent route source. `execute_search=true` may trigger guarded live V2 calls when providers are enabled.

## 10. Developer commands and test procedure

Start the ordinary backend:

```bash
cd /workspaces/routewise-ai
backend/.venv/bin/python -m uvicorn routewise.api.main:app \
  --app-dir backend/src --host 0.0.0.0 --port 8000
```

For private local testing prefer `--host 127.0.0.1`. The previously inspected Vite proxy forwarded `/api` to `127.0.0.1:8000`. Confirm current frontend config before relying on it.

Run focused offline tests with corrected helper path and live flags forced off:

```bash
cd /workspaces/routewise-ai
PYTHONPATH=backend:backend/src:backend/tests \
ROUTEWISE_LIVE_FLIGHT_ENABLED=0 ROUTEWISE_ENABLE_KIWI=0 \
ROUTEWISE_LIVE_RAIL_ENABLED=0 \
backend/.venv/bin/python -m pytest -q \
  backend/tests/test_kiwi_mcp_v099.py \
  backend/tests/test_guarded_kiwi_v0105.py \
  backend/tests/test_live_startup_optin.py \
  backend/tests/test_live_v2_binding_v0130.py \
  backend/tests/test_routewise_v2_kiwi_flight_candidate.py
```

**Why `backend` on `PYTHONPATH`?** `test_routewise_v2_kiwi_flight_candidate.py` imports the top-level helper `backend/routewise_v2_kiwi_flight_candidate.py`. An earlier installer omitted this path, causing a pytest collection error and automatic rollback. After correction, those two tests passed.

Full backend suite (not rerun in this checkpoint):

```bash
cd /workspaces/routewise-ai
PYTHONPATH=backend:backend/src:backend/tests \
ROUTEWISE_LIVE_FLIGHT_ENABLED=0 ROUTEWISE_ENABLE_KIWI=0 \
ROUTEWISE_LIVE_RAIL_ENABLED=0 \
backend/.venv/bin/python -m pytest -q backend/tests
```

### Historical controlled live Kiwi test, **do not rerun casually**

A temporary **localhost-only** FastAPI server was launched with process overrides, leaving `.env` unchanged:

```bash
cd /workspaces/routewise-ai
env ROUTEWISE_ENABLE_KIWI=true ROUTEWISE_LIVE_FLIGHT_ENABLED=true \
  ROUTEWISE_LIVE_RAIL_ENABLED=false ROUTEWISE_REVIEWED_BUS_CONFIG= \
  ROUTEWISE_LIVE_MAX_QUERIES=1 ROUTEWISE_LIVE_MAX_EXECUTIONS=1 \
  ROUTEWISE_GUARD_CALLS_PER_SESSION=1 \
  backend/.venv/bin/python -m uvicorn routewise.api.main:app \
  --app-dir backend/src --host 127.0.0.1 --port 8001
```

One `POST http://127.0.0.1:8001/api/v1/search-v2` used:

```json
{"origin":"Bengaluru","destination":"Delhi","departure_date":"2027-01-20","priority":"CHEAPEST","allowed_modes":["FLIGHT"],"max_transfers":0,"max_results":5,"allow_unknown_availability":true}
```

The request used `curl --retry 0 --max-time 50` and the result was saved locally as `/tmp/routewise_kiwi_live_result.json`. Stop temporary server with Ctrl+C. **One query per request is not one query across all requests**; do not automatically retry after timeout, since a reservation may already have occurred. This acceptance has already succeeded and needs no repeat.

## 11. Known gaps and recommended order

| ID | Priority | Current evidence | Next action |
|---|---|---|---|
| FLIGHT-001 | Closed for controlled V2 path | 1 live query, 11 previews, 5 routes, 1 persisted credit | Keep disabled by default; later test freshness/offer identity |
| BUS-001 | P0 | Existing adapter and earlier live evidence; current bus-only V2 not rerun | Inspect `live_quote_adapters.py`, `bus_v2_binding.py`, reviewed JSON; single guarded bus test |
| RAIL-001 | P1 | Existing rail API and policy; train-bearing V2 unproven | Controlled train route test, then revisit deferred provider discrepancy |
| GRAPH-001 | P0 | Narrow reviewed graph, not nationwide | Expand curated edges and terminal registry with bounded planning |
| ROUTE-001 | P0 | Unpriced self-managed transfers and first/last mile | Preserve conditional classification; add evidence-backed transfer handling |
| ROUTE-002 | P1 | Unconfirmed fares and duplicate fare products | Revalidation, freshness and full offer identity |
| LEDGER-001 | P1 | Single live reservation verified; concurrency not load-tested | Offline budget exhaustion, restart, multi-process and failure tests |
| CACHE-001 | P1 | Optional inventory SQLite cache and leases exist | TTL/namespace/stale/cache-hit/concurrent-call tests |
| CONFIG-001 | P1 | Kiwi `.env` mismatch fixed | Maintain sanitized `.env.example`, verify startup failure paths |
| AGENT-001 | P1 | Agent implementation evolved; current Groq/LangGraph/session status unreviewed | Trace agent entrypoint and actual runtime modules; avoid duplicate agents |
| AGENT-002 | P1 | Refinement and paid-query reuse not fully proven | Evidence/session reuse with TTL and budget tests |
| SECURITY-001 | P0 before public access | Auth, per-user quotas, public abuse controls unproven | Auth, per-user budgets, logging, secret hygiene |
| OPS-001 | P1 | Process-local rate limiter; persistent reservations | Multi-worker coordination, monitoring, cancellation, backups |
| FRONTEND-001 | P2 | UI exists, earlier build succeeded | Complete backend acceptance, then production UI validation |

### Roadmap

1. **Next: AbhiBus V2 acceptance** using existing curated adapter, exact stop mappings, guard and ledger. Verify search-level vs. seat-specific fare and one authorized request.
2. **Then: railway V2 acceptance** with at least one real train-bearing route and correct availability classification.
3. **Then: mixed-mode live acceptance** with real legs, feasible transfers, explicit unpriced portions, and bounded credits.
4. **Then: agent/runtime audit and completion**, including actual Groq, durable sessions, LangGraph status, and cache-aware refinements. Keep deterministic V2 authoritative.
5. **Then: security/operations, graph coverage, frontend and deployment readiness.**

## 12. Documentation and evidence log

| Checkpoint | Verified or reported | Limitation |
|---|---|---|
| 31 Dec 2026 and earlier | Backend, provider and agent milestones; mixed-mode and synthetic tests | Earlier reported, not all rerun |
| 1 Jan 2027, Milestone 4B | Central Kiwi config alignment; 30 offline tests + 2 helper-path tests passed | Focused only, no provider calls |
| 1 Jan 2027, Milestone 4C | HTTP 200; 1 planned/attempted; 0 failed; 11 previews; 5 real flight routes | One BLR→DEL flight-only quote; unconfirmed availability |
| 1 Jan 2027, ledger audit | SQLite `reservations` row for `kiwi`, 1 credit, unique V2 search ID | One reservation, not full concurrency/cost audit |

Update this README after every milestone with **files changed, tests and counts, synthetic/offline/live evidence, provider-call and credit impact, limitations, and rollback instructions**. Do not commit secrets or local databases. **A live HTTP 200 is not production readiness, and a configured feature flag is not proof of a completed integration.**
---

## 13. V2 provider-aware planning and curated AbhiBus coverage checkpoint (1 January 2027)

<!-- ROUTEWISE_V2_COVERAGE_CHECKPOINT_2027_01_01 -->

**Evidence:** The developer reported the focused and full backend tests passing after installing the provider-aware planning, curated coverage, and coverage-closure upgrades. Exact latest test counts were not supplied. These are **user-reported offline regression results**, not an independently rerun full-repository audit or live multimodal acceptance.

### 13.1 Implemented changes and boundaries

| Area | Existing implementation | Evidence / limitation |
|---|---|---|
| Whole-path provider-aware selection | `multi_terminal_resolution.py:select_bounded_terminal_paths()` rejects paths whose required modes have no configured adapter | Offline tests reported passing; no partial path should be sent for execution |
| Terminal fanout and budgets | Existing `expand_reviewed_terminal_queries()` resolves reviewed provider codes, deduplicates, and fails closed on overflow | Offline tests reported passing; does not invent terminals |
| Curated AbhiBus coverage | `path_has_curated_bus_coverage()` and `select_bounded_terminal_paths()` use exact `(origin city, destination city, ISO date)` reviewed selection keys | Offline tests reported passing; selection is eligibility to query, not a guaranteed bus seat |
| Onward-leg dates | Unsupported curated BUS date queries are filtered before terminal expansion and provider execution | Offline regression reported passing; other modes retain existing query-planning behavior |
| Configuration independence | `located_multimodal_pipeline.py` invokes whole-path curated preflight even when `ROUTEWISE_MULTI_TERMINAL_ENABLED=false` | Offline regression reported passing; curated safety is not bypassed by disabling multi-terminal mode |
| Mixed-mode path safety | A path containing an unsupported onward BUS leg is excluded as a whole | Offline regression reported passing |
| Persistent credit safety | Excluded curated queries result in no adapter invocation and no SQLite ledger credit reservation | Offline regression reported passing against a temporary test ledger; production ledger was not modified by the installer |
| Dynamic AbhiBus separation | Dynamic discovery remains distinct from fixed curated route/date coverage | Existing dynamic tests plus a new offline compatibility regression reported passing |

**Startup:** `api/live_startup.py` loads reviewed bus selections and point mappings. In curated mode it binds `curated_bus_coverage=frozenset(selections)` to `V2Config`; in dynamic mode it does not apply this fixed coverage snapshot. Dynamic mode still requires its explicit opt-in, reviewed mappings, and persistent ledger.

**No duplicated production engine:** The upgrades extended `multi_terminal_resolution.py` and `located_multimodal_pipeline.py` and existing tests. They did not add another provider coordinator, routing engine, ledger, or AbhiBus adapter. The user reported all tests passing after installation. No new live provider acceptance was performed as part of these upgrades.

### 13.2 Remaining V2 execution reporting defect (not fixed yet)

Both `provider_coordinator.py` and `multimodal_provider_coordinator.py` currently compute `ExecutionReport.truncated` using `plan.truncated or any(outcome.status == 'BUDGET_SKIPPED' ...)`. Thus an excluded path can make `search_coverage.execution_truncated` true even if the execution budget was **not** exhausted. `located_multimodal_pipeline.py` also emits `QUERY_PLAN_TRUNCATED` when `raw_plan.truncated`, although that flag can represent provider or curated-coverage exclusions rather than query-budget exhaustion.

Do **not** interpret `execution_truncated=true` as evidence of exhausted execution credits until reporting is corrected. `attempted_queries` counts coordinator attempts, not guaranteed billable network calls. An `OK` outcome with zero previews is not automatically a provider failure. `NO_FEASIBLE_ROUTES` describes route construction, not provider transport failure.

**Next Phase A (planned):** In both existing coordinators, separate execution-budget exhaustion from planning incompleteness while retaining the API's existing `execution_truncated` field. Add offline regressions for provider-unavailable, empty inventory, budget-skipped, and plan-truncated-only cases. Preserve guard and ledger behavior.

**Next Phase B (planned):** Track explicit path-exclusion reasons in the existing selector/result contracts and expose accurate planning coverage through the existing V2 API. Do not infer reasons from aggregate `skipped_paths` alone.

### 13.3 Next provider acceptance sequence

1. **Curated AbhiBus V2:** Controlled, explicitly authorized bus-only acceptance with exact reviewed boarding/dropping identities, seat-specific fare, persistent ledger audit, and no automatic retries.
2. **Railway V2:** Controlled train-bearing route and availability acceptance; revisit the earlier NDLS-to-ADI route discrepancy without assuming its cause.
3. **Mixed-mode V2:** Real-provider legs through deterministic route construction, feasible transfers, conditional/unpriced transfer disclosure, and bounded provider credits.
4. **Agent/runtime:** Audit current Groq, LangGraph, session persistence, and refinement behavior before declaring readiness or creating replacement modules.

The earlier **Kiwi live flight-only acceptance** remains a distinct, previously verified event: one planned/attempted query, 11 unconfirmed flight previews, five returned direct routes, and one persisted `kiwi` credit. It does **not** verify AbhiBus, railway, or live mixed-mode journeys. Keep live integrations opt-in.

### 13.4 Changed files, tests, and rollback

| Upgrade | Files touched | Reported verification |
|---|---|---|
| Provider-aware selection | Existing V2 path selection/pipeline and regression tests | Tests passed; exact count not supplied |
| Curated coverage preflight | `api/v2.py`, `api/live_startup.py`, `located_multimodal_pipeline.py`, `multi_terminal_resolution.py`, plus `test_v2_curated_bus_coverage.py` | Tests passed; exact count not supplied |
| Coverage closure | `multi_terminal_resolution.py`, `located_multimodal_pipeline.py`, `test_v2_curated_bus_coverage.py`, `test_dynamic_bus_v2_offline_acceptance.py` | Tests passed; exact count not supplied |

The coverage-closure installer created `.coverage-closure-before.bak` backups beside changed files. **Review diffs and the current working tree before restoring any backup**, because later edits may depend on these changes. Do not blindly overwrite newer code. Example read-only review:

```bash
cd /workspaces/routewise-ai
git status --short
git diff -- backend/src/routewise/multi_terminal_resolution.py backend/src/routewise/located_multimodal_pipeline.py
```

Recommended offline regression command (no live provider activation):

```bash
cd /workspaces/routewise-ai
PYTHONPATH=backend:backend/src:backend/tests \
ROUTEWISE_LIVE_FLIGHT_ENABLED=0 ROUTEWISE_ENABLE_KIWI=0 \
ROUTEWISE_LIVE_RAIL_ENABLED=0 \
backend/.venv/bin/python -m pytest -q backend/tests
```

**Documentation discipline:** Update the evidence log after each milestone with modified files, exact test counts when available, whether tests were synthetic/offline/live, provider-call and ledger impact, limitations, and rollback instructions. Never commit `.env`, credentials, local SQLite databases, or raw provider responses.
