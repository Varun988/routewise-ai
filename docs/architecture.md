# RouteWise AI MVP architecture

- models.py: service and itinerary types.
- fixtures.py: synthetic trains, buses and flights.
- planner.py: time-feasible search and ranking.
- inventory.py: mock fare/availability lookups and caching.
- cli.py: command-line interface.
- tests/: regression tests.

Next: terminal-aware transfers, authorized API adapters, data freshness and search benchmarks.
The current city-code abstraction is not sufficient for real multimodal connections.
