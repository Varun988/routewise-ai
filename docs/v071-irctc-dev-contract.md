# RouteWise AI v0.7.1: Offline irctc.dev contract

**No live API requests, credentials, real provider data, or new endpoints.** This module builds documented request specifications for search, schedule, fare and availability, and tests a deliberately simplified offline normalization contract.

- Search: `GET /api/v1/trains/search` with `YYYY-MM-DD` date.
- Schedule: `GET /api/v1/trains/{trainNo}`.
- Fare: `GET /api/v1/trains/{trainNo}/fare` with station codes, class and quota.
- Availability: `GET /api/v1/trains/{trainNo}/availability` with `DD-MM-YYYY` date.
- Real requests require `x-api-key`, but this module never reads or sends keys.
- Offline quote normalization expects explicit `fare_inr` and `status`; **this is not a verified live response schema**. Obtain an authorized, redacted sample before writing a production parser.

## Licensing gate
The provider's published terms (https://irctc.dev/terms) say it is independent of official IRCTC/Indian Railways, and restrict redistribution, derivative products, and competing railway-information services. Do not connect this to public RouteWise or store provider-derived databases without explicit written permission covering our use case. A successful API test is not a license to redistribute data.

## Verify
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

## Next
Request written permission describing RouteWise's public multimodal search, user-facing derived itineraries, caching, display, and monetization. In parallel, implement the TravelRequest schema and intent parser using synthetic results so the product's AI experience advances independently of licensing.
