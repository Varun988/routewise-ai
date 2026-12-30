# RouteWise AI v0.6.2: Offline multimodal validation

Adds a separate post-search validator covering **train, bus and flight** legs.

- Uses existing `RailQuery` and `MockRailProvider` for trains, including CNF/RAC/WL.
- Adds `TransportQuery`, `TransportQuote` and `MockTransportProvider` for buses and flights.
- Uses the existing `CachedRailClient` and `RequestBudget` for all modes (the cache class name is historical).
- Rejects an entire journey when any intercity leg is missing, unknown, sold out, cancelled, waitlisted or unpriced, or when the request budget is exhausted.
- Reprices all intercity legs using mock quotes; local transfers retain estimated fares.
- Requires explicit `(mode, service_id)` to provider query mapping. No guessed train numbers or flight IDs.
- Returns `live_verified=False`, `optimality_guaranteed=False`; no bookings or live APIs.

**Not integrated into FastAPI or SQLite ingestion yet.** Existing `/api/v1/search-graph` remains synthetic and unchanged. The next milestone is explicit fixture service mapping and optional integration behind a separate endpoint or flag.

## Test
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Before live use
Require authorized APIs and provider-specific parsing, price/tax/baggage semantics for flights, boarding-point and seat details for buses, rail class/quota and status semantics, fresh quotes, timezone-aware connection validation, retry policies, and provider credit limits. No result is a booking guarantee.
