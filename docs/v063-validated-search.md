# v0.6.3: SQLite -> mock multimodal validation -> FastAPI

Adds `POST /api/v1/search-validated` without modifying existing endpoints or frontend.
It runs bounded search against the SQLite snapshot, creates **synthetic mock provider** queries from each snapshot service, validates complete candidate journeys and ranks eligible results.

The `MOCK-` train identifiers and `MOCK_CLASS` are **invented test identifiers**, not real train numbers/classes. Quote fares and statuses are copied from the synthetic SQLite snapshot, not fetched from providers. This integration tests wiring, not real-world inventory or improved pricing.

Response includes `data_mode=SYNTHETIC`, `validation_mode=MOCK`, `live_verified=false`, `optimality_guaranteed=false`, provider call counts, eligible routes, and rejected-route reasons. First/last mile remains excluded. Provider budget is per mode per request; local transfer fares remain estimates.

## Verify
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Next
Before live use, replace mock identifiers with explicit authorized provider mappings and confirm service/date/station/class consistency. Improve fare status parsing, price freshness, and bounded candidate expansion; a cheap candidate missed by search cannot be recovered by post-validation. The existing frontend still calls `/api/v1/search-graph` until explicitly updated.
