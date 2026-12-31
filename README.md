# RouteWise AI

> **Project status:** Backend MVP under active development. Last documented checkpoint: **31 December 2026**. India-focused journey discovery and comparison, **not a booking or payment platform**.
>
> **Evidence convention:** **Verified** means a user-reported test or supplied output demonstrates the behavior. **Implemented / partially verified** means code or a component exists but its full production behavior has not been demonstrated. **Planned** means it is not complete. The repository itself was not independently audited when this README was assembled; reconcile module paths and environment variables with the current checkout.

## 1. What RouteWise AI is

RouteWise AI helps travelers discover and compare practical journeys between Indian locations using **trains, buses, flights, and combinations of modes**. The aim is to find low-cost feasible alternatives without making users manually search every operator and intermediate city.

Example request:

> Find the cheapest journey from Bengaluru to Delhi on 5 January 2027, using trains, buses, or flights. Avoid waitlisted tickets and keep travel under 48 hours.

The desired product:

1. Interprets origin, destination, date, priorities, budgets, modes, and availability preferences.
2. Finds promising direct and connecting paths using a transportation graph rather than exhaustively querying every city combination.
3. Retrieves provider inventory under call budgets, caching, rate limits, and circuit breakers.
4. Normalizes fares (integer **paise**), dates (timezone-aware), service identifiers, and exact terminal IDs.
5. Builds and ranks route candidates, checks schedules and availability, and distinguishes **verified**, **unverified**, and **conditional self-managed** connections.
6. Explains limitations and lets the traveler refine the search conversationally.

**Explicit scope:** India only for now. Booking, payments, ticket issuance, and local transport APIs are out of scope. Local station/bus-stop/airport changes must not be silently treated as verified connections.

## 2. Architecture

A **modular monolithic backend**, not microservices:

```text
React + TypeScript UI                         [planned integration]
          |
          v
FastAPI HTTP API
  |-- /api/v1/search-v2                    [tested live]
  |-- /api/v1/agent/chat                   [tested offline]
  |-- other search/research APIs           [exist; contract varies]
          |
          +--> Conversational agent layer
          |      intent -> clarification -> search delegation
          |      -> evidence-only explanation -> session refinement
          |      [currently deterministic, not LangGraph/LLM]
          |
          +--> V2 route-search pipeline
                 location registry / exact stop IDs
                 transportation graph and bounded query planner
                 multimodal provider coordinator
                 guarded provider adapters
                    |-- AbhiBus MCP (bus)
                    |-- Kiwi MCP (flight)
                    |-- railway HTTP/community integration
                 inventory preview normalization
                 route and conditional-connection construction
                 preference-aware ranking / API serialization
          |
          +--> guard state / persistent credit ledger / caching

Future: PostgreSQL for durable sessions and inventory, optional Redis
for shared caching and coordination; LangGraph for stateful orchestration.
```

**Authority boundary:** LLMs or agents may interpret requests, select existing tools, and explain returned evidence. **Deterministic graph planning, provider responses, schedule validation, availability classification, and ranking remain authoritative.** An LLM must never invent a fare, train, seat, terminal, or booking guarantee.

### 2.1 Transportation graph vs. LangGraph

These are different:

- **Transportation graph:** Implemented path-discovery/query-planning mechanism for cities and transport modes. Used to constrain provider calls.
- **LangGraph:** An agent workflow/state-machine framework. **Not implemented as of this checkpoint.** The initial agent module uses ordinary Python and FastAPI.

### 2.2 Typical V2 request lifecycle

1. `POST /api/v1/search-v2` accepts a validated travel request.
2. System A integration and topology/located pipeline select candidate paths and planned provider queries.
3. Multimodal coordinator executes authorized, bounded queries via guarded adapters.
4. Provider output is canonicalized into `OptionPreview`-style inventory with stop IDs, times, fares, availability, provider, and observation time.
5. Route builder constructs direct/feasible options and separately labels conditional self-managed connections.
6. The API returns routes, conditional routes, coverage counters, warnings, and verification flags.

A 200 response does **not** imply confirmed tickets, guaranteed cheapest fare, complete door-to-door cost, or a bookable itinerary.

## 3. Technology and repository layout

| Layer | Technology / state |
|---|---|
| Frontend | React + TypeScript planned; backend-first priority |
| API | Python, FastAPI, Pydantic |
| Routing | Python graph discovery, query planning, route construction |
| Providers | AbhiBus MCP, Kiwi MCP, railway API adapters |
| Agent prototype | Python intent parser, in-process sessions, FastAPI chat endpoint |
| Persistent provider budgets | `PersistentCreditLedger` attached in tested live startup |
| Database | SQLite/ledger components present; PostgreSQL/Redis future architecture |
| Tests | pytest, FastAPI TestClient, offline fixtures, saved-live-response audit |
| Development | GitHub Codespaces, Python virtual environment |

Important known paths (not an exhaustive source tree):

```text
routewise-ai/
  backend/
    src/routewise/
      api/
        main.py
        v2.py
        v2_config.py
        system_a_integration.py
        conversation_agents.py
      conversation_agents.py
      located_multimodal_pipeline.py
      multimodal_provider_coordinator.py
      option_previews.py
      providers/
        abhibus_mcp.py
        guarded_kiwi.py
        rail_http.py
    data/external/multimodal_research/
      v2_mixed_mode_candidate.json
      v2_reviewed_bus.json
    tests/
      test_conversation_agents_offline.py
      test_v2_fixture_e2e_offline.py
      ...
    routewise_v2_live_e2e.py
    routewise_v2_live_e2e_result.json   # locally generated, may be untracked
  routewise_v2_fixture_e2e.py
  routewise_v2_live_quality_gate.py
  routewise_all_agents_upgrade.py
```

Some paths above are based on installed scripts and reported tests. Inspect the checkout before treating this as a complete inventory.

## 4. Implemented functionality and verification

### 4.1 Routing and planning

| Capability | Status | Evidence / limitation |
|---|---|---|
| Transportation graph and candidate path discovery | **Implemented; offline tested** | Bounded candidate generation and query planning |
| Mixed-mode graph | **Verified config** | Four reviewed/test edges: Bengaluru→Hyderabad BUS, Bengaluru→Delhi FLIGHT, Hyderabad→Delhi FLIGHT, Delhi→Ahmedabad TRAIN |
| Query deduplication / caps | **Implemented; partially verified** | Live V2 startup: max 6 planned queries, max 6 executions; actual test planned and attempted 4 |
| Inventory normalization | **Verified in live V2 flow** | 28 previews from live-provider-enabled test |
| Direct route construction | **Verified in live V2 flow** | 10 direct flight routes returned |
| Bus + flight conditional construction | **Verified in live V2 flow** | 4 Bengaluru→Hyderabad→Delhi options returned |
| Terminal-aware connections | **Implemented; tested** | Exact bus and airport IDs retained; local transfer unknowns disclosed |
| Preference-aware ranking | **Implemented; structurally tested** | Saved-response quality gate checked ascending fare for CHEAPEST |
| Global optimality | **Not guaranteed** | Response explicitly reported `optimality_guaranteed=false` |
| Nationwide graph coverage | **Incomplete** | Four-edge test graph is not a complete Indian transport network |

### 4.2 Providers

| Provider | Current evidence | Outstanding |
|---|---|---|
| **AbhiBus MCP** | Adapter, reviewed stop mappings, live bus inventory and structured seat/fare quote observed; live bus leg appeared in conditional routes | Seat-specific quote vs. search fare, freshness, availability, budget behavior under repeated use |
| **Kiwi MCP** | Adapter and live flight inventory; 10 direct flights and Hyderabad→Delhi legs appeared | Fare-product distinction, duplicates, revalidation, availability/bookability |
| **Railway API** | Generic HTTP integration and live API responses; startup binding was `True` with rail enabled | No train leg in this Bengaluru→Delhi live output; train-bearing V2 journey remains unproven end-to-end |

The tested four-edge graph contains a railway edge **Delhi→Ahmedabad**, not a railway path contributing to **Bengaluru→Delhi**. No train in the result does **not** prove that no train existed or that the railway API failed. Railway investigation is deferred by agreement.

### 4.3 Provider safeguards

- `ProviderGuard` was **enabled** in the live startup.
- `PersistentCreditLedger` was **attached**.
- Persistent provider set reported: `bus`, `kiwi`.
- Live startup limits: **6 planned queries**, **6 executions**.
- Audited `GuardPolicy` defaults included **3 calls/60 seconds**, **120-second cache TTL**, **3 failures before circuit break**, **60-second cooldown**, **20 calls/session**. These are defaults, not proof of effective limits on every provider.
- Live search: **4 planned, 4 attempted, 0 skipped, 0 failed**, no execution truncation.

**Still to verify:** remaining balances, ledger path and persistence across restarts, per-provider debit correctness, cache hits across sessions, concurrent callers, railway credit policy, and actual cost accounting. Do not interpret an attached ledger object as proof that all credit protections are production-safe.

### 4.4 Agent layer

The installed `routewise_all_agents_upgrade.py` created:

- `routewise/conversation_agents.py`: deterministic intent parser, evidence-only explanation helper, in-process `Sessions` store.
- `routewise/api/conversation_agents.py`: `POST /api/v1/agent/chat`; only delegates to V2 search when `execute_search=true`.
- `tests/test_conversation_agents_offline.py`: focused parser/memory tests.
- Backup of `api/main.py` at `api/main.py.pre_conversation_agents`.

**Verified via HTTP:**

1. `Bangalore to Delhi on 2027-01-05 cheapest no waitlist` produced `READY`, `searched=false`, Bengaluru/Delhi/date, `CHEAPEST`, and `allow_unknown_availability=false`.
2. Follow-up in the same session, `Make it fastest under 24 hours`, retained origin, destination, date, and no-waitlist preference, changed priority to `FASTEST`, and set `max_duration_minutes=1440`.
3. User reported all focused and full backend tests passed after installation; exact final test counts were not supplied.

**Not yet implemented or proven:** LangGraph, actual LLM inference, general natural-language understanding, persistent session storage, provider-call execution through the agent HTTP path, semantic search-result reuse, authentication/authorization, distributed concurrency, and durable checkpoints. The agent names describe **logical roles**, not four independent autonomous LLMs.

## 5. Live end-to-end evidence (5 January 2027 journey search)

Request: Bengaluru → Delhi, `CHEAPEST`, TRAIN/BUS/FLIGHT enabled, max 2 transfers, `allow_rac=false`, `allow_unknown_availability=true`.

```json
{
  "planned_queries": 4,
  "attempted_queries": 4,
  "skipped_queries": 0,
  "failed_queries": 0,
  "inventory_previews": 28,
  "execution_truncated": false,
  "optimality_guaranteed": false
}
```

Result: **HTTP 200, 10 standard routes, 4 conditional routes, 0 city candidates**. The standard routes shown were direct Kiwi flight offers. The conditional routes combined an AbhiBus leg from **bus:BLR:MADIWALA → bus:HYD:KPHB** and a Kiwi flight from **air:HYD → air:DEL**.

Representative live returned offers (quoted at test time; **not bookable guarantees**):

| Candidate | Reported fare | Duration | Status |
|---|---:|---:|---|
| Direct flight AI2758 BLR→DEL | ₹10,101 | 175 min | Schedule feasible; availability UNCONFIRMED; itinerary unverified |
| Direct flight AI9833 BLR→DEL | ₹10,562 | 180 min | Schedule feasible; availability UNCONFIRMED; itinerary unverified |
| Bus→flight via Hyderabad (AI2541) | ₹11,409 **known leg fares only** | 1,300 min | `CONDITIONAL_SELF_MANAGED`, schedule_feasible=false, unverified |
| Bus→flight via Hyderabad (QP1205) | ₹13,328 **known leg fares only** | 1,460 min | `CONDITIONAL_SELF_MANAGED`, schedule_feasible=false, unverified |

**Crucial:** the bus→flight totals exclude the unpriced Hyderabad KPHB→airport transfer; these must **not** be presented as complete comparable door-to-door fares or guaranteed feasible connections. `duration_minutes` reflects known intercity itinerary timing, not a verified local-transfer plan.

The saved result quality gate reported **0 structural errors, 5 warnings**, with no additional provider calls:

1. AI9833 has multiple quoted fares.
2. AI9547 has multiple quoted fares.
3. Global optimality is not guaranteed.
4. `CITY_ACCESS_EGRESS_NOT_PRICED`.
5. `UNVERIFIED_CITY_CONNECTION_CANDIDATES`.

Multiple fares under the same flight number may be distinct departures, offers, or fare products; inspect times and offer IDs before deduplicating.

## 6. Availability and connection semantics

- `schedule_feasible=true` is **not** proof of ticket availability or booking.
- `verified_itinerary=false` and `booking_guaranteed=false` must remain visible to consumers.
- `UNCONFIRMED` is not `CONFIRMED`.
- Waitlisted train inventory must not be offered as confirmed when the user rejects waitlist. RAC acceptance is a separate preference.
- A bus terminal to airport transfer is **conditional self-managed** unless real time/cost evidence exists. Since local transport APIs are out of scope, keep unknown time/cost explicit.
- Fare freshness should use `observed_at`; stale quotes require revalidation before any strong availability claim.
- Search coverage and truncated/budget-limited execution must be disclosed; the optimizer cannot promise the globally cheapest route.

## 7. Setup and developer commands

Prerequisites: existing Codespaces checkout, activated Python virtualenv, backend dependencies installed, provider secrets configured only in secure environment settings. Do not commit secrets or live response files containing sensitive data.

```bash
cd /workspaces/routewise-ai/backend
export PYTHONPATH="$PWD/src"

# Focused agent tests
pytest -q tests/test_conversation_agents_offline.py

# Full backend regression suite
pytest -q tests/
```

### 7.1 Offline agent HTTP smoke test (no provider calls)

```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python - <<'PY'
from fastapi.testclient import TestClient
from routewise.api.main import app
with TestClient(app) as client:
    response = client.post('/api/v1/agent/chat', json={
        'message': 'Bangalore to Delhi on 2027-01-05 cheapest no waitlist',
        'execute_search': False,
    })
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'READY'
    assert response.json()['searched'] is False
    print('PASS: agent HTTP intent extraction')
PY
```

**Note:** RouteWise's application may expose `_IncludedRouter` objects without `.path`; do not validate endpoint availability solely with `[r.path for r in app.routes]`. Actual HTTP smoke tests worked.

### 7.2 Saved live response quality gate (read-only)

```bash
cd /workspaces/routewise-ai
python routewise_v2_live_quality_gate.py backend/routewise_v2_live_e2e_result.json
```

### 7.3 Live provider configuration (opt-in; may incur charges)

The successful combined startup used these settings **in a one-shot process**:

```bash
cd /workspaces/routewise-ai/backend
export ROUTEWISE_V2_CONFIG_PATH="$PWD/data/external/multimodal_research/v2_mixed_mode_candidate.json"
export ROUTEWISE_REVIEWED_BUS_CONFIG="$PWD/data/external/multimodal_research/v2_reviewed_bus.json"
export ROUTEWISE_LIVE_RAIL_ENABLED=1
export ROUTEWISE_LIVE_FLIGHT_ENABLED=1
export ROUTEWISE_ENABLE_KIWI=1
```

Do **not** treat these exports as a recommendation to keep paid providers globally enabled. Confirm balances, guard policy, query caps, and provider terms first. The one-shot live runner required `ROUTEWISE_CONFIRM_LIVE_E2E=YES` and can consume credits; do not rerun casually. For agent HTTP requests, `execute_search=false` is the safe default. The test graph and reviewed bus mappings are required for meaningful mixed-mode execution.

## 8. API contracts

### `POST /api/v1/search-v2`

Known request fields: `origin`, `destination`, `departure_date`, `priority`, `allow_rac`, `max_transfers`, `max_results`, `max_fare_paise`, `max_duration_minutes`, `allowed_modes`, `allow_unknown_availability`, `arrive_by`. Use the installed Pydantic model as the final source of truth.

```json
{
  "origin": "Bengaluru",
  "destination": "Delhi",
  "departure_date": "2027-01-05",
  "priority": "CHEAPEST",
  "allowed_modes": ["TRAIN", "BUS", "FLIGHT"],
  "max_transfers": 2,
  "max_results": 10,
  "allow_rac": false,
  "allow_unknown_availability": false
}
```

Responses may include `routes`, `conditional_routes`, `city_candidates`, `search_coverage`, and `warnings`.

### `POST /api/v1/agent/chat`

```json
{
  "message": "Bangalore to Delhi on 2027-01-05 cheapest no waitlist",
  "execute_search": false
}
```

Returns `session_id`, `status` (`NEEDS_INPUT`, `READY`, or `RESULTS`/`SEARCH_FAILED` if execution requested), structured `intent`, and `searched`. Follow-ups pass the `session_id`. Sessions are **process-local and lost on restart**. Current parser supports only limited city names and phrases. `execute_search=true` may trigger live provider calls through V2 and should not be exposed to unauthenticated public clients without further controls.

## 9. Known issues and deferred work

| ID | Severity | Status | Issue / impact | Planned resolution |
|---|---|---|---|---|
| RAIL-DATA-001 | Medium | **Deferred by decision** | Train 12958 NDLS→ADI availability query returned `DESTINATION_NOT_IN_ROUTE` (HTTP 400), while NDLS→SBIB returned HTTP 200 with WAITLIST statuses. Provider discrepancy; root cause unproven. | Preserve evidence; revisit only when rail work is prioritized. |
| ROUTE-001 | High | Open | Live results are schedule-feasible/unverified, not confirmed bookable itineraries. | Provider-level revalidation and explicit confidence/freshness contracts. |
| ROUTE-002 | Medium | Open | Kiwi AI9833 and AI9547 appeared with different fares. | Compare timestamps, offer/fare product IDs before deduplication. |
| ROUTE-003 | High | Open | Terminal access/egress and self-managed transfers have unknown time/cost. | Preserve conditional classification; no invented transfer estimates. |
| ROUTE-004 | High | Open | Persistent ledger attachment verified, remaining balance/debit persistence/concurrency not fully audited. | Read-only ledger audit and multi-process safeguard tests. |
| GRAPH-001 | High | Open | Current reviewed mixed-mode graph contains only four edges, limiting nationwide and rail coverage. | Expand with validated services/stops and bounded candidate search. |
| AGENT-001 | High | Open | No LangGraph or real LLM integration. | Add configurable LLM structured output and LangGraph state machine. |
| AGENT-002 | High | Open | Agent memory is in-process; no durable checkpoint/session storage. | SQLite/PostgreSQL session persistence, TTL, cleanup, privacy controls. |
| AGENT-003 | High | Open | Agent-triggered live V2 execution not verified end to end. | Offline stub/ASGI test, then strictly budgeted opt-in live test. |
| AGENT-004 | High | Open | Current parser has limited grammar, cities, dates, modes, and preference extraction. | Structured schema validation, clarifications, LLM fallback, adversarial tests. |
| COST-001 | High | Open | Refinements preserve intent but do not prove reuse of cached search inventory; repeat calls could cost money. | Session-to-search result references, freshness-aware reuse, budget assertions. |
| API-001 | Medium | Open | Long-running async search progress, durable job/session endpoints, revalidation contracts not fully demonstrated. | Implement/verify async job lifecycle, polling, cancellation, and revalidation. |
| OPS-001 | Medium | Open | Starlette TestClient/httpx deprecation warnings. | Update compatible dependencies after regression verification; not a current blocker. |
| SECURITY-001 | High | Open | Agent endpoint lacks demonstrated production authentication, quotas, and durable abuse protection. | Add auth, per-user budgets, request limits, audit logging, secret hygiene. |
| FRONTEND-001 | Medium | Planned | React UI not yet integrated with production backend. | Start only after backend reliability milestones. |

### What is intentionally *not* an issue to “fix” now

- Booking and payment: explicitly out of scope.
- Local transport API integration: explicitly out of scope; unknown transfers remain conditional.
- No train returned for Bengaluru→Delhi in the four-edge graph: **not proof of railway outage**.
- `optimality_guaranteed=false`: an honest coverage limitation, not necessarily a failed algorithm.

## 10. Prioritized roadmap

### P0: Protect working backend and complete agent foundation

1. Preserve passing full-suite tests and fixture-backed V2 regression.
2. Add offline agent-to-V2 delegation test with mocked provider execution; ensure `execute_search=false` never calls providers.
3. Audit persistent provider credits, caching, rate limits, and per-session budgets, including concurrent requests.
4. Strengthen input schemas, error handling, access controls, and freshness/availability labels.
5. Implement persistent conversation/search sessions and cache-aware refinement reuse.

### P1: LangGraph + real LLM orchestration

1. Choose a configurable model adapter (e.g., Azure OpenAI/OpenAI-compatible), with structured Pydantic output and explicit cost ceilings.
2. Build LangGraph nodes for **intent → clarification → plan → guarded search → deterministic validation → explanation**.
3. Add checkpoints, session IDs, retries, cancellation, timeouts, and human-in-the-loop confirmation for expensive research.
4. Keep provider API calls behind the existing guard and V2 engine; never allow unrestricted LLM-driven tool loops.
5. Test with offline model stubs and synthetic inventory before any paid provider/LLM call.

### P2: Product reliability and coverage

1. Expand reviewed India transport graph and terminal registry; include train-bearing paths.
2. Revalidate fares/availability and prevent incomplete conditional costs from outranking complete fares without disclosure.
3. Implement async search progress, cancellation, result storage, and revalidation APIs.
4. Add observability: provider failures, call/credit spend, cache hit rates, search latency, truncation, route quality.
5. Test edge cases: overnight arrivals, timezone offsets, missed connections, RAC/waitlist, stale fares, duplicate offers, unavailable services.

### P3: Frontend and deployment

1. Connect React + TypeScript chat, journey cards, route details, filters, and warnings.
2. Display exact stops, individual legs, quote freshness, conditional transfers, and incomplete fare labels.
3. Add authenticated sessions, privacy/retention policies, deployment configuration, monitoring, and backups.
4. Production-readiness gate: measured costs, provider contracts, security, integration tests, and reliability targets.

## 11. Acceptance criteria for a usable MVP

A search should be considered successful only when it can:

- Interpret a supported travel request and ask for missing fields.
- Plan bounded, nonredundant queries across allowed modes.
- Return provider-sourced legs with exact stop IDs, timestamps, paise fares, and observation time.
- Reject or clearly mark unavailable/unconfirmed and self-managed transfer options.
- Compute complete fare/duration only where supported by evidence.
- Rank according to the requested preference without claiming unproven global optimality.
- Explain trade-offs and limitations, preserve preferences on refinement, and avoid unnecessary repeat provider calls.
- Stay within persistent API/LLM budgets and recover safely from provider failure.
- Pass offline regression, controlled live smoke, and security/operations checks.

## 12. Documentation maintenance

This README records **reported implementation and observed outputs**, not an exhaustive code audit. Update it whenever a milestone is installed and tested. For each milestone, record: files changed, test commands and counts, live vs. offline evidence, API cost impact, remaining limitations, and rollback instructions. Keep credentials, access tokens, personal identifiers, and provider response secrets out of version control.

**Next agreed direction:** finish the backend and add LangGraph plus real LLM orchestration without replacing the deterministic graph/routing engine or reopening the deferred railway discrepancy unnecessarily.
