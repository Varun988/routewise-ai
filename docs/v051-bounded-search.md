# v0.5.1 Bounded graph search

`scalable_search.py` uses a heap-based, time-aware best-first expansion over an in-memory graph.
It stops at a configurable maximum expanded-state budget, avoiding full route enumeration.
`python -m routewise.scalable_search` benchmarks deterministic synthetic graphs of 100,
1,000 and 10,000 requested services. No provider API calls.

## Limitations
- Fare priority uses the synthetic known fare; real fares may be unknown or stale.
- This is not A* with an admissible heuristic, nor a proven global optimum.
- Graph is in-memory, not yet loaded from SQLite; that integration remains outstanding.
- City/terminal and service models are demonstration-only; first/last mile excluded.
- Benchmarks measure expansion time and states, not production search accuracy.
- No actual inventory credits or cache freshness are modeled.
