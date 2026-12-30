# RouteWise AI architecture v0.3

## Agreed architecture
- React + TypeScript + Vite frontend: search and itinerary UI, later conversational chat.
- Python + FastAPI backend: request validation, routing endpoints, orchestration and API budgets.
- Deterministic planner: local time-dependent candidate discovery, inventory checks, ranking.
- Future LLM responsibilities: intent extraction and explanation, never invent travel data.
- Future provider adapters: authorized train, bus, flight and local transfer data.
- SQLite first; PostgreSQL later if necessary; cache availability briefly and revalidate.

## Flow
User -> React -> FastAPI -> (future intent parser) -> local candidate search ->
budgeted provider tools -> validation -> ranker -> (future explanation) -> UI.

## Guardrails
Confirmed-only by default, RAC opt-in, WL excluded; explicit station/airport/bus terminal IDs
and transfer costs required before real recommendations. No live provider calls until
licensing and pricing are confirmed. Never claim global cheapest with bounded coverage.

## Current scope
Synthetic demo only. Frontend form is not natural language yet. No LLM, bookings or live APIs.
Existing root-level prototype remains intact until migration is verified.
