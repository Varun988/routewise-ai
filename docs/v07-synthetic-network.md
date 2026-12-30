# RouteWise AI v0.7: Expanded synthetic network benchmark

This is a standalone **synthetic** research module, not a real India-wide timetable.

- 24 real city labels, 72 invented terminals (rail/bus/air), 432 invented scheduled services over three days, 144 directed local transfers.
- Deterministic schedules, prices and availability; includes overnight travel, sold-out buses/flights, train waitlists, and terminal transfer estimates.
- Bounded time-dependent search with intercity-leg, duration, expansion and result limits.
- Search excludes unavailable synthetic services and never claims global optimality.
- Does **not** modify the existing nine-service SQLite snapshot, React, FastAPI, or provider integration.

## Benchmark
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m routewise.nationwide_synthetic
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Limitations
The network topology and travel times are arbitrary, not based on geographic distances or actual Indian transport schedules. It is a stress/behavior fixture, not a product dataset. The search state pruning is heuristic and can miss routes; it is not proof of completeness. Its departure clock starts at midnight of the snapshot date, so displayed duration includes waiting until the first service. Validate with authorized data before any real recommendation.

Next: define provider-ready station/operator identifiers and geographic terminal data, and measure search quality against exhaustive enumeration on small controlled networks. Keep live data behind explicit licensing and freshness gates.
