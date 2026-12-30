# RouteWise v0.7.4 rail transport foundation
This is an opt-in generic HTTP client, NOT yet a live validated-search integration.
No network calls are made by installation, automated tests, or the existing API.
Four raw operations: search, schedule, fare, availability.
Credentials: ROUTEWISE_RAIL_API_KEY, never hard-code or print them.
The HTTP client does not itself reserve credits. Invoke RailOperationProvider
only through RequestPlanner with a configured CreditLedger or PersistentCreditLedger.
The provider host is fixed to https://api.irctc.dev. Timeouts are bounded; no retries.
Raw responses MUST NOT be treated as confirmed availability or fares. A separate
fail-closed response normalizer must be validated against authorized samples.
Keep mock mode for the current frontend and validated search endpoint.
Provider terms may restrict redistribution, derivative services and deployment.
