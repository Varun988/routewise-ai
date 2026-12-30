# v0.6.1: Offline journey-level rail quote validation

Adds `routewise.providers.journey_validation` as an **optional post-search** layer.
It does not alter FastAPI, React, SQLite, or the existing graph search.

- Maps each train `service_id` to an explicit `RailQuery` (train number, boarding and destination station, date, class, quota).
- Fetches mock normalized quotes through the v0.6 cache and request budget.
- Rejects an entire journey if any railway leg is WL, UNKNOWN, missing a fare, unmapped, or fails a provider call. RAC requires opt-in.
- Reprices eligible rail legs with mock quote fares, preserving estimated costs of nonrail legs and counting unverified nonrail intercity legs.
- Sorts eligible candidates by mixed mock/synthetic fare. This is **not** a live price, booking guarantee, or global cheapest-route proof.

## Verify
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Next engineering work
The current SQLite fixture has synthetic service IDs rather than real train numbers/classes/quotas. Do not infer them. Build an explicit provider-to-service mapping, then validate exact station codes and boarding dates before wiring this into the API. Real provider ingestion must follow licensing, freshness, and error-handling checks. Nonrail fares remain synthetic, so no result from this module should be labeled fully verified.
