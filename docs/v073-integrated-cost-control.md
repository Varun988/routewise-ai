# RouteWise v0.7.3
Mock-only validation now uses RequestPlanner. No network calls or credentials.
Set ROUTEWISE_PROVIDER_LEDGER_DB to a writable local SQLite path to enable persistent budgets.
Optional per-provider UTC limits: ROUTEWISE_PROVIDER_DAILY_CALLS=300,
ROUTEWISE_PROVIDER_DAILY_CREDITS=300, ROUTEWISE_PROVIDER_MONTHLY_CALLS=3000,
ROUTEWISE_PROVIDER_MONTHLY_CREDITS=3000. Defaults are development examples.
Provider calls are charged on reservation even if a subsequent provider lookup fails.
The default without the environment variable remains an in-memory budget.
The shared in-process per-search budget is 3 times provider_budget rather than separate mode caps.
No real currency accounting or globally optimal real-world route guarantee.
The planner still serializes unrelated lookups; do not enable live HTTP without further work.
