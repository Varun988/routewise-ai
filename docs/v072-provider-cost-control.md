# RouteWise AI v0.7.2: Generic offline provider cost controls

Adds a provider-agnostic request planner and a thread-safe, **in-process** credit ledger. No HTTP client, live provider calls, credentials or changes to the working search endpoint.

- Deduplicate normalized queries across routes, including service/date/class/quota.
- Cache successful quotes for a configurable TTL.
- Reserve call and weighted-credit budget **before** invoking providers; failures still count.
- Prevent concurrent requests in one process from bypassing limits.
- Return `incomplete=true` with per-query errors on missing providers, failures or budget exhaustion.

## Test
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Critical limitations
This does **not** implement a global daily/monthly budget, cross-process concurrency, currency spending, real HTTP retries, cancellation or persistent caching. `max_calls_total` is per ledger instance, not per day. For a real API, implement durable atomic accounting (e.g. SQLite transactions or Redis), provider-specific credit costs, bounded concurrency and timeouts. Do not interpret mock calls as actual provider credits. Respect provider caching and data-use terms.

Next: connect this planner to the validated search pipeline behind an opt-in configuration, and add an authorized HTTP adapter after reviewing real response schemas and permitted use.
