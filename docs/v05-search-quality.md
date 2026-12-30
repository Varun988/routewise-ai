# v0.5 Search quality prototype

- `graph_store.py`: SQLite snapshot of **synthetic** terminal, service and transfer data.
- `search_quality.py`: compares exhaustive enumeration on the small synthetic graph with estimated-cost candidate selection under an inventory lookup budget.
- `python -m routewise.search_quality`: runs baseline and misleading-estimate experiments.

## Important limitations
The local graph is tiny. Exhaustive optimum is only within its synthetic fixtures.
`api_budget` counts distinct intercity legs, not actual provider credits. Local transfer legs
are not billed. Estimate bias is deliberate and exposes missed cheap routes.
The production planner still needs scalable graph traversal, date-aware provider caches,
quotas, terminal-level validation and quality benchmarks on much larger fixtures.
