# v0.6.5: Bounded candidate oversampling

The validated pipeline now asks bounded graph search for up to `min(50, max_candidate_pool, max_results * candidate_multiplier)` candidate journeys (default multiplier 3) before mock inventory validation. It returns only the requested number of eligible journeys. This can replace rejected candidates with other discovered alternatives, without extra paid calls (providers remain mock-only).

`candidate_count` counts discovered candidates, `validated_count` counts all eligible candidates in the pool, `returned_count` counts displayed journeys, and `candidate_pool_limit` is the requested discovery cap. Provider calls are still bounded separately per mode.

This does **not** guarantee finding the cheapest route. Search expansion limits and the candidate cap still apply. Synthetic data and no live API calls; frontend unchanged.

## Verify
```bash
cd /workspaces/routewise-ai/backend
PYTHONPATH="$PWD/src" python -m unittest discover -s tests -v
```
