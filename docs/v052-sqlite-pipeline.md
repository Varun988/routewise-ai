# v0.5.2 SQLite-backed search pipeline

Initialize once from synthetic fixtures:
`python -m routewise.sqlite_pipeline init`

Run backend tests and inspect the bounded search:
`python -m unittest discover -s tests -v`
`python -m routewise.sqlite_pipeline search`

FastAPI endpoint: `POST /api/v1/search-graph`, using city codes and a snapshot date.
React now uses this endpoint. The original `/api/v1/search` and `/api/v1/search-terminal` remain available.

## Limitations
- Snapshot is synthetic and only valid for its initialized date.
- The graph is loaded from SQLite into memory for each request; optimize caching later.
- Only the small set of existing terminals is supported.
- The result cap and expansion cap may miss the global cheapest route.
- No live availability API calls, user account data, booking, or first/last-mile estimates.
