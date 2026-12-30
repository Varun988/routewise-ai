# RouteWise AI v0.6: offline provider foundation

This release is additive. No live APIs, credentials, bookings, graph ingestion, or frontend/API endpoint changes.

## Components
- `providers/base.py`: abstract railway provider and provider error.
- `providers/models.py`: exact train/station/date/class/quota query; normalized fare, status, provider and timestamp.
- `providers/availability.py`: conservative CNF/RAC/WL parser; unknown is not eligible; RAC opt-in only.
- `providers/mock_rail.py`: synthetic offline fixture adapter.
- `providers/cache.py`: process-local TTL cache; cache hits distinguishable from source mode.
- `providers/budget.py`: counts provider attempts, including failed calls.

## Verify
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Next integration gates
Verify authorized provider API rights, display/redistribution terms, caching permission, quotas, pricing and freshness. Obtain redacted real response samples, add provider-specific schema validation, timeouts, bounded retries, secret management, request logging and error handling. Integrate validated service schedules into the SQLite graph only after station codes and time zones are mapped. Availability quotes are not booking guarantees.

**Limitations:** In-memory cache is not shared across workers. No distributed rate limiting or real provider credit metering. Status formats vary by provider. `MOCK` quotes must never be displayed as live inventory.
