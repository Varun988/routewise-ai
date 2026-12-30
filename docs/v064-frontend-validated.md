# RouteWise AI v0.6.4: Synthetic validated frontend

React now calls `/api/v1/search-validated`, displays eligible candidate routes, mock provider call counts, rejection reasons, and cheapest/fastest labels among returned candidates. It keeps exact terminal and leg details.

All data remains synthetic. No real fares, bookings, or AI chat. Frontend uses the same 2027-01-05 fixture date; other dates are rejected by SQLite snapshot validation. First/last mile remains excluded. This is not a global optimum.

## Verify
```bash
cd /workspaces/routewise-ai/frontend
npm run build
cd ../backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```

Check browser Network for `POST /api/v1/search-validated` with HTTP 200. Do not label results as real inventory.
