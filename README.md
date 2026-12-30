# RouteWise AI

> **An availability-aware, multimodal travel research and route optimization engine for India.**
>
> Tell it where you want to go and what matters to you. It researches possible journeys across trains, buses, flights, and local transfers, then recommends the lowest-cost feasible itinerary it can verify.

**Status:** Concept / pre-development · **Scope:** India only · **Repository:** Personal project · **Booking:** Out of scope for MVP

> [!IMPORTANT]
> This repository currently documents a proposed product and architecture. No live transport integrations, optimization guarantees, or booking functionality have been implemented yet. All prices, schedules, and availability in examples are **fictional**.

## Contents

- [Why build this?](#why-build-this)
- [What makes it different?](#what-makes-it-different)
- [Example user experience](#example-user-experience)
- [Product principles](#product-principles)
- [MVP scope](#mvp-scope)
- [Functional requirements](#functional-requirements)
- [Architecture](#architecture)
- [Travel data model](#travel-data-model)
- [Routing and optimization](#routing-and-optimization)
- [Ticket availability and reliability](#ticket-availability-and-reliability)
- [AI and agent responsibilities](#ai-and-agent-responsibilities)
- [Indian travel API feasibility](#indian-travel-api-feasibility)
- [Suggested technology stack](#suggested-technology-stack)
- [Development roadmap](#development-roadmap)
- [Validation and success metrics](#validation-and-success-metrics)
- [Risks and open questions](#risks-and-open-questions)
- [Reference products and documentation](#reference-products-and-documentation)

## Why build this?

Conventional travel platforms generally make travellers search and compare individual services. A user planning Delhi → Mumbai may need to check direct trains, inspect CNF/RAC/WL availability, compare flights, search buses, guess useful intermediate cities, calculate transfers, and manually total costs.

**The problem is not a lack of ticket listings; it is the amount of research and decision-making left to the traveller.** A direct ticket may cost more than a valid combination through another city. The lowest advertised fare may be waitlisted, impossible to connect to, or more expensive after transfers and baggage.

**Goal:** Automate that research and return actionable, explained recommendations rather than a long list of disconnected tickets.

## What makes it different?

| Conventional search experience | RouteWise AI target experience |
|---|---|
| Search separately for train, bus, and flight | Research all allowed modes together |
| User manually inspects fares and waiting lists | Filter by actual availability and user policy |
| User guesses intermediate cities | Discover promising intermediate hubs automatically |
| City-to-city results omit terminal details | Show exact station, airport, bus pickup/drop, and transfers |
| User calculates combined cost and time | Compute end-to-end cost and elapsed duration |
| User decides whether a connection is possible | Validate transfer windows and service times |
| Static search forms and repeated filtering | Natural-language requests and conversational refinements |
| Hundreds of results to scroll | A short, ranked, explainable set of feasible journeys |

These capabilities are a **target**, not a claim that no other platform offers any of them. Products such as Rome2Rio, ConfirmTkt, and ixigo cover overlapping pieces; differentiation must be validated with real comparisons.

## Example user experience

**User:**

> I want to go from Delhi to Mumbai on 15 January. Find the cheapest route. I can take trains, buses, or flights, including connections. I have ₹2,500, can travel for at most 24 hours, and only want confirmed train seats.

**Illustrative result (synthetic data; not bookable):**

| Candidate | Mode sequence | Total estimated cost | Total elapsed time | Decision |
|---|---|---:|---:|---|
| Direct Delhi → Mumbai train | Train | ₹900 | 17 h | Excluded: waitlisted |
| Delhi → Ahmedabad → Mumbai | Train + local transfer + bus | **₹1,400** | **21 h** | Cheapest eligible in this sample |
| Direct Delhi → Mumbai bus | Bus | ₹1,800 | 22 h | Eligible alternative |
| Delhi → Jaipur → Mumbai | Bus + flight | ₹2,400 | 11 h | Faster eligible alternative |
| Direct Delhi → Mumbai flight | Flight | ₹4,500 | 4 h door-to-door | Over budget |

**Recommended itinerary, expanded:**

1. **Train:** New Delhi Railway Station (NDLS) → Ahmedabad Junction (ADI); sample fare ₹700; *sample CNF availability*.
2. **Local transfer:** Ahmedabad Junction → the bus operator's **specific** pickup point; sample cost ₹100; transfer time and buffer included in total duration.
3. **Bus:** Exact Ahmedabad pickup point → exact Mumbai drop-off point; sample fare ₹600; *sample available seat*.
4. **Total:** ₹1,400, 21 hours elapsed from first departure to final arrival, including transfer and waiting time.

A real result must additionally provide the actual train number and class, bus operator/service, dated departure and arrival times, station/terminal identifiers, provider links, fare breakdown, availability check timestamps, and explicit verification status. It must never invent these details.

**Conversational follow-ups:**

- “No buses. What is the cheapest option now?”
- “I can travel for 30 hours instead.”
- “I can pay ₹500 more to save six hours.”
- “What if I leave a day earlier?”
- “RAC is acceptable, but no waiting-list tickets.”
- “I need to arrive before 9 AM.”

The app retains the user's constraints, updates only what changed, and reruns the search.

## Product principles

1. **Feasibility before cheapness.** Never recommend an impossible or disallowed connection as the cheapest eligible route.
2. **Actual terminals, not just cities.** Every leg has precise boarding and arrival locations.
3. **Total cost, not headline fare.** Include tickets, local transfers, applicable fees, baggage, and any user-requested expenses where known.
4. **Elapsed time, not sum of in-vehicle times.** Include waiting, check-in, walking, and transfer buffers.
5. **Availability is time-sensitive.** Show whether data is sample, estimated, cached, provider-quoted, or revalidated.
6. **No invented inventory.** LLMs interpret and explain; verified providers supply fares, schedules, and seats.
7. **Honest optimization claims.** “Cheapest among searched, verified options” is not “globally cheapest in India.”
8. **Provider-independent core.** Replace integrations without rewriting the optimizer.
9. **Free search for end users initially.** API and infrastructure costs are separate business concerns.
10. **No automatic booking in the MVP.** Link to authorized providers for checkout.

## MVP scope

**In scope**

- Domestic journeys entirely within India.
- One-way, one adult passenger, INR pricing, IST-aware schedules.
- Train, intercity bus, domestic flight, and local transfer legs.
- Up to **two intercity transfers** initially (configurable).
- Cheapest, fastest, and cost/time trade-off recommendations.
- Date, budget, maximum duration, arrival deadline, allowed modes, and train status preferences.
- Automatic intermediate-hub discovery and detailed leg-by-leg itineraries.
- Deterministic optimization over synthetic fixtures first; authorized live APIs later.
- Deep links to booking providers where allowed.

**Out of scope for MVP**

- Payment processing, ticket issuance, cancellation, or refunds.
- International travel, multi-city holidays, group fares, and loyalty optimization.
- Guaranteeing waitlist confirmation or protecting separately booked connections.
- Exhaustive coverage of all Indian operators before integrations are licensed.

## Functional requirements

### User input

Parse a natural-language request into a validated schema, e.g.:

```json
{
  "origin": "Delhi",
  "destination": "Mumbai",
  "departure_date": "2027-01-15",
  "passengers": 1,
  "currency": "INR",
  "objective": "minimize_cost",
  "max_budget": 2500,
  "max_duration_hours": 24,
  "allowed_modes": ["train", "bus", "flight"],
  "train_policy": "confirmed_only",
  "max_intercity_transfers": 2
}
```

Relative dates such as “tomorrow” must be resolved in the user's timezone. Ask follow-up questions only when a missing constraint materially prevents searching.

### Results

Each recommended journey should expose:

- Overall origin/destination and a numbered sequence of legs.
- Exact boarding and drop-off points, service/operator, train class or flight number when supplied.
- Dated departure/arrival times, transfer directions, buffers, and total elapsed time.
- Price per leg, local transfer estimate, taxes/fees where available, and total.
- Seat/booking status for every relevant leg, source, freshness, and caveats.
- Why the route was selected, rejected alternatives, and booking links where authorized.
- Search coverage: which providers/modes were checked and which were unavailable.

## Architecture

```mermaid
flowchart TD
    U[User / Chat UI] --> API[FastAPI backend]
    API --> NLU[LLM: intent and constraint extraction]
    NLU --> V[Validated search request]
    V --> P[Deterministic search planner]
    P --> G[Static transport network and hub discovery]
    P --> A[Provider adapters]
    A --> F[Flight API]
    A --> R[Authorized rail data source]
    A --> B[Authorized bus data source]
    A --> L[Maps / local transfer estimates]
    G --> C[Candidate itinerary builder]
    A --> C
    C --> AV[Availability and connection validator]
    AV --> O[Time-aware, multi-criteria optimizer]
    O --> Q[Revalidation and coverage report]
    Q --> E[LLM: grounded explanation]
    E --> UI[Ranked itinerary cards + conversation]
    UI --> U
    API <--> DB[(PostgreSQL: reference data and searches)]
    API <--> CACHE[(Redis: permitted caching and quotas)]
```

**Boundaries:**

- **LLM:** extracts intent, maintains conversational context, calls approved tools, and explains verified results.
- **Search planner:** decides which route/date/hub/provider queries to issue within a budget.
- **Provider adapters:** normalize external responses; do not expose provider-specific formats to the optimizer.
- **Location/transfer engine:** maps cities to stations, airports, bus points, and first/last-mile connections.
- **Availability validator:** checks per-leg booking status, passenger count, class, quota, and freshness.
- **Optimizer:** calculates feasible minimum-cost journeys and non-dominated cost/time alternatives.
- **Revalidation:** rechecks selected offers before marking them currently available; booking success is never implied.

### Proposed code layout

```text
routewise-ai/
├── README.md
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── schemas/
│   │   ├── conversation/
│   │   ├── planning/
│   │   ├── providers/        # flight, rail, bus, transfer adapters
│   │   ├── locations/
│   │   ├── optimization/
│   │   └── validation/
│   └── tests/
│       ├── fixtures/
│       └── ...
├── frontend/                 # Next.js app (later)
├── docs/                     # ADRs, API research, design notes
└── .env.example              # Variable names only; never secrets
```

*Proposed structure only; these folders do not exist yet.*

## Travel data model

**Do not represent the graph only as Delhi → Ahmedabad → Mumbai.** A service connects specific terminals at specific times.

A normalized leg could look like:

```json
{
  "id": "example-train-1",
  "mode": "train",
  "provider": "sample_fixture",
  "service_id": "SAMPLE-TRAIN",
  "from": {"city": "Delhi", "terminal_code": "NDLS"},
  "to": {"city": "Ahmedabad", "terminal_code": "ADI"},
  "departure_at": "2027-01-15T06:00:00+05:30",
  "arrival_at": "2027-01-15T19:00:00+05:30",
  "fare": {"amount": 700, "currency": "INR", "kind": "synthetic"},
  "inventory": {
    "status": "CNF",
    "available_seats": 1,
    "checked_at": null,
    "verified": false
  }
}
```

For bus legs, include **operator-specific pickup/drop point IDs and coordinates**. For flights, include airport and terminal. For local transfers, include distance, travel-time estimate, mode, and price source. Preserve timezone-aware timestamps and provider provenance.

## Routing and optimization

A plain city-level Dijkstra search is insufficient: services depart at fixed times, seats may be unavailable, and multiple objectives matter.

**Primary objective:**

\[
\min_{P \in \mathcal{F}} \sum_{e \in P} \text{totalCost}(e)
\]

where \(\mathcal{F}\) contains only routes satisfying all constraints:

- Every leg is chronologically reachable.
- The transfer gap meets required walking, check-in, boarding, and safety buffers.
- All reserved legs meet the user's inventory policy and passenger count.
- Total elapsed time is within the maximum duration; cost is within budget if specified.
- Modes and number of intercity transfers are allowed.
- Terminals and local transfer legs are connected.

**Implementation strategy:**

1. Build a static network of stations, airports, bus points, known services, and geographic transfer edges.
2. Discover plausible intermediate hubs with bounded graph search (start with 0–2 intercity transfers).
3. Request live fares/inventory **only** for promising service/date combinations, within provider quotas.
4. Construct a **time-expanded graph** or use a time-dependent, resource-constrained label-setting algorithm.
5. Keep multiple non-dominated labels for cost, arrival time, and transfer count; do not discard a costlier early arrival that enables a cheaper onward service.
6. Rank feasible journeys by objective; also show a small **Pareto frontier** of price/time trade-offs.
7. Revalidate top offers, report coverage and unresolved availability, and avoid claiming global optimality when provider coverage or candidate pruning is incomplete.

**Important:** Pruning candidates to save API calls can miss the true cheapest route. Track searched coverage and benchmark against exhaustive searches on small synthetic graphs.

## Ticket availability and reliability

For **reserved Indian Railways travel**, the initial policies are:

| Status | Default handling |
|---|---|
| CNF / confirmed seat availability | Eligible if provider reports enough seats for all passengers; revalidate |
| RAC | Eligible only if user accepts RAC; travel permitted, full berth not guaranteed |
| WL / waitlisted | Exclude from confirmed-only results; optional separate speculative alternatives |
| Fully waitlisted e-ticket after chart preparation | Not eligible for boarding |
| Unknown / stale | Unverified; never present as confirmed |

**Important distinctions:** Search-time “AVAILABLE” is not an issued confirmed ticket; RAC is not the same as a confirmed berth; predicted WL confirmation is not guaranteed. Group/partially confirmed PNR cases need additional rules in a later phase.

**Inventory states in the app:** `SYNTHETIC`, `ESTIMATED`, `CACHED`, `LIVE_QUOTED`, `REVALIDATED`, `BOOKED` (only if booking is implemented later). Never label a route `BOOKED` because a search succeeded.

**Connection risk:** Even valid separately booked legs may be missed due to delays. Initially use conservative, configurable buffers and show a self-transfer warning. Later incorporate historical delay distributions and risk-aware ranking.

## AI and agent responsibilities

Avoid an uncontrolled swarm of autonomous agents. Start with one orchestrator and deterministic tools:

```text
User request
  → LLM parses and validates constraints
  → planner generates bounded research tasks
  → authorized APIs return actual offers
  → deterministic engine validates and optimizes
  → LLM explains results using returned evidence only
```

The LLM must **not** fabricate train numbers, fares, booking status, or schedules. Tool results should be structured, traceable, and auditable. LangGraph may be added if multi-step orchestration or persistent state becomes complex; it is not required for the first prototype.

## Indian travel API feasibility

**Research shortlist, not an approved integration list.** Commercial terms, quotas, licensing, coverage, and permissions must be checked before implementation.

| Area | Candidate | Useful capabilities | Access / concern | MVP decision |
|---|---|---|---|---|
| Flights | [Amadeus for Developers](https://developers.amadeus.com/) | Flight offers, pricing, airports | Free limited **test** data is cached; production access/quotas differ | First flight sandbox candidate |
| Flights | [Duffel](https://duffel.com/) | Search offers, ancillary prices, orders | Test access; production pricing and search-to-book economics | Compare India airline coverage |
| Rail | [IRCTC](https://www.irctc.co.in/) authorized B2C/partner channels | Rail ticketing and related inventory under agreements | Personal passenger login is **not** an open developer API | Investigate authorized access |
| Rail operations | [NTES](https://enquiry.indianrail.gov.in/) / CRIS | Operational schedules and train running information | Public website ≠ unrestricted API license; does not replace reservation inventory | Research permitted data use |
| Rail (independent) | [irctc.dev](https://irctc.dev/) | Advertises train schedules, fares, availability, PNR | **Not affiliated with or authorized by IRCTC** according to its terms; restrictions on reuse | Only evaluate if terms permit the exact use case |
| Buses | [redBus / SeatSeller](https://www.redbus.in/) | Routes, seats, pickup/drop points | Generally partner/business access | Explore authorized partnership |
| Local transfers | Maps/routing providers or permitted open data | Travel times, walking/driving routes, geocoding | Check API quotas, license, and pricing | Begin with controlled fixture data |

### Critical API questions

Before selecting any provider, document:

- Can an individual developer register, or is a business agreement required?
- Is there a sandbox? Does it use synthetic, cached, or live inventory?
- What is the per-call cost, free quota, rate limit, and search-to-book restriction?
- Are **Indian domestic** operators adequately covered?
- Can we legally display, store, cache, combine, and redistribute results in our app?
- Does the API return per-class/per-quota CNF/RAC/WL or only generic train information?
- Can we obtain bus boarding/drop point coordinates and exact pickup times?
- Can we deep-link to a specific itinerary and revalidate a quoted fare?
- How are stale quotes, outages, cancellation, and provider errors handled?

**Security:** Never request users' IRCTC, airline, or marketplace passwords for scraping or automated sign-in. Use authorized API keys and OAuth where supported; store secrets server-side in environment variables or a secret manager. Never commit credentials.

### Cost-control approach

- Cache static station/airport metadata and permitted timetable data.
- Deduplicate identical route/date/passenger searches.
- Discover candidate hubs before requesting expensive live offers.
- Apply rate limits, timeouts, circuit breakers, and a per-search query budget.
- Revalidate only shortlisted journeys; always label stale results.
- Measure API calls per completed search and coverage lost to pruning.

## Suggested technology stack

| Layer | Initial choice | Rationale |
|---|---|---|
| Core language | Python 3.12+ | Optimization, validation, and API integration |
| API server | FastAPI + Pydantic | Typed request/response contracts |
| Graph prototype | NetworkX | Rapid prototyping; custom label-setting when necessary |
| Storage | PostgreSQL | Reference data, provenance, search history |
| Cache | Redis (later) | Deduplication and permitted caching |
| Frontend | Next.js + TypeScript (later) | Chat and itinerary cards |
| AI | Pluggable LLM API | Natural-language parsing and explanations |
| Orchestration | Plain tool-calling first; LangGraph if needed | Keep MVP testable |
| Testing | pytest + property-based tests | Correctness on time and availability edge cases |
| Observability | Structured logs; OpenTelemetry later | Audit research and optimization decisions |

## Development roadmap

### Phase 0 — Repository and design

- [ ] Publish this README and agree on the MVP contract.
- [ ] Create API feasibility matrix with legal/access checks.
- [ ] Define normalized `Location`, `Leg`, `Availability`, `Itinerary`, and `SearchRequest` schemas.
- [ ] Document baseline competitor tests and expected differentiators.

### Phase 1 — Deterministic optimizer, no paid APIs

- [ ] Build synthetic India route fixtures (Delhi, Mumbai, Ahmedabad, Jaipur, Surat, etc.).
- [ ] Model dated departures, terminal transfers, prices, and availability.
- [ ] Implement cheapest-feasible and fastest-feasible search.
- [ ] Return top routes with per-leg details and rejection reasons.
- [ ] Test against exhaustive enumeration on small graphs.

### Phase 2 — Conversation

- [ ] Parse requests into Pydantic schemas with date/timezone handling.
- [ ] Support follow-ups that change constraints.
- [ ] Explain only evidence returned by tools.

### Phase 3 — Live provider pilot

- [ ] Integrate an approved flight sandbox (Amadeus first candidate).
- [ ] Obtain a permitted railway data source for fares and availability.
- [ ] Evaluate authorized bus inventory access.
- [ ] Add source freshness, quote validation, rate limits, and graceful fallbacks.

### Phase 4 — User interface

- [ ] Build chat UI, cheapest/fastest/trade-off cards, and detailed itinerary view.
- [ ] Show exact pickup points, transfer directions, confidence/verification labels.
- [ ] Add provider deep links where contractually allowed.

### Phase 5 — Quality and scale

- [ ] Benchmark discovery recall against exhaustive synthetic ground truth.
- [ ] Improve candidate-hub selection and API cost efficiency.
- [ ] Add flexible dates, nearby terminals, and delay-aware risk scoring.
- [ ] Expand providers and coverage only when data rights are secured.

## Validation and success metrics

**Correctness tests:**

- Missed connection despite both tickets being available.
- Overnight/multi-day travel and timezone-aware timestamps.
- WL on the last leg of an otherwise valid itinerary.
- RAC accepted vs rejected depending on preference.
- Availability for different origin/destination station pairs on the same train.
- Different bus pickup and train arrival terminals in the same city.
- Flight check-in and baggage fees changing the cheapest route.
- Early arrival vs cheap late arrival (multi-label dominance).
- API failure, stale inventory, fare changes, and zero feasible results.

**Metrics to track:**

- **Feasibility:** 0 invalid connections in deterministic test fixtures.
- **Optimality on fixtures:** 100% agreement with exhaustive enumeration for small graphs.
- **Discovery recall:** Fraction of known cheapest routes retained after candidate pruning.
- **Coverage:** Percentage of considered routes with verified provider data.
- **Latency:** p50/p95 end-to-end search time.
- **Cost:** API calls and estimated provider spend per search.
- **Value:** Savings versus cheapest eligible direct journey, where comparable.

**Competitor benchmark:** Test the same dates and constraints on Rome2Rio, ConfirmTkt, ixigo, and other relevant India services; compare actual user effort, alternative discovery, availability treatment, and end-to-end cost. Do not assume competitors lack a feature without testing it.

## Risks and open questions

1. **Railway availability licensing:** How can we legally access live CNF/RAC/WL and fare data at station-pair/class/quota level?
2. **Bus inventory rights:** Which partner offers seat maps, exact pickup/drop points, and reasonable API economics?
3. **Flight coverage:** Which API best covers Indian domestic carriers and revalidation?
4. **Optimality vs API budget:** How much route search can we afford without missing cheaper alternatives?
5. **Separate-ticket risk:** How conservative should buffers be for train → flight and bus → train transfers?
6. **Price comparability:** How should taxes, baggage, convenience fees, and cashback be treated?
7. **Data freshness:** When should a quote expire or be labeled unverified?
8. **User trust:** How should we show uncertainty and missing-provider coverage clearly?
9. **Future business model:** Search-only redirect, affiliate partnership, or optimization API?

## Reference products and documentation

**Products to study (feature overlap, not exact equivalence):**

- [Rome2Rio](https://www.rome2rio.com/) — global multimodal route discovery.
- [ConfirmTkt](https://www.confirmtkt.com/) — train alternates, PNR prediction, and some train/bus combinations.
- [ixigo](https://www.ixigo.com/) — Indian train availability and same-train alternatives.
- [Omio](https://www.omio.com/) — multimodal comparisons; verify India-specific coverage.
- [IndiRoute concept on AWS Builder Center](https://builder.aws.com/content/3CiNVi9YDgIC9QogLSclZbVDjwM/indiroute-smart-travel-with-cost-intelligence) — related India-focused cost/time planning concept.

**Official or provider documentation:**

- [IRCTC waitlisted e-ticket rules](https://contents.irctc.co.in/en/Waitlisted_E-Ticket.html)
- [Indian Railways advance reservation guidance (RAC and waitlist)](https://rb.indianrailways.gov.in/uploads/directorate/coaching/TAG_2022-23/Advance_Reservation.pdf)
- [IRCTC B2C PSP policy, 2025](https://contents.irctc.co.in/en/B2C_PSP_Policy_other_than_Startup_MSME.pdf)
- [Amadeus test vs production data](https://amadeus4dev.github.io/developer-guides/test-data/)
- [Duffel pricing](https://duffel.com/pricing)
- [Independent irctc.dev terms and non-affiliation disclosure](https://irctc.dev/terms/)

## Project status and contribution

This is an early-stage personal engineering project. The first deliverable is a **correct, reproducible optimizer with synthetic data**, followed by permitted live-data integrations. No production readiness or comprehensive live availability is claimed.

**Working name:** RouteWise AI (subject to change). License and contribution policy: to be decided before public reuse.
