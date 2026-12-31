#!/usr/bin/env python3
"""One-shot live RouteWise V2 HTTP integration test. Real provider calls may incur charges.
Run from /workspaces/routewise-ai/backend with its virtualenv activated.
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path.cwd()
if not (ROOT / 'src' / 'routewise').is_dir():
    raise SystemExit('Run this from the backend directory.')
sys.path.insert(0, str(ROOT / 'src'))

GRAPH = ROOT / 'data/external/multimodal_research/v2_mixed_mode_candidate.json'
BUS = ROOT / 'data/external/multimodal_research/v2_reviewed_bus.json'
for path in (GRAPH, BUS):
    if not path.is_file():
        raise SystemExit(f'Missing required config: {path}')

os.environ['ROUTEWISE_V2_CONFIG_PATH'] = str(GRAPH)
os.environ['ROUTEWISE_REVIEWED_BUS_CONFIG'] = str(BUS)
os.environ['ROUTEWISE_LIVE_RAIL_ENABLED'] = '1'
os.environ['ROUTEWISE_LIVE_FLIGHT_ENABLED'] = '1'
os.environ['ROUTEWISE_ENABLE_KIWI'] = '1'
# Deliberately do not enable experimental multi-terminal transfers.
# Local terminal changes remain conditional/unverified.

from fastapi.testclient import TestClient
from routewise.api.main import app

config = app.state.routewise_v2
guard = config.guard
bindings = {
    'bus': config.bus_search is not None,
    'flight': config.flight_search is not None,
    'rail': config.rail_search is not None,
}
print('LIVE E2E PREFLIGHT')
print('Bindings:', bindings)
print('Guard enabled:', guard.enabled)
print('Ledger:', type(getattr(guard, 'persistent_ledger', None)).__name__)
print('Persistent providers:', sorted(getattr(guard, 'persistent_providers', ())))
print('Max planned queries:', config.max_queries)
print('Max executions:', config.max_executions)

if not all(bindings.values()):
    raise SystemExit('ABORT: all three providers must be bound.')
if not guard.enabled or getattr(guard, 'persistent_ledger', None) is None:
    raise SystemExit('ABORT: guard and persistent ledger required.')
if not {'kiwi', 'bus'}.issubset(set(getattr(guard, 'persistent_providers', ()))):
    raise SystemExit('ABORT: bus and Kiwi must be ledger-protected.')
if config.max_queries > 6 or config.max_executions > 6:
    raise SystemExit('ABORT: query/execution caps exceed six.')

payload = {
    'origin': 'Bengaluru',
    'destination': 'Delhi',
    'departure_date': '2027-01-05',
    'priority': 'CHEAPEST',
    'allowed_modes': ['BUS', 'FLIGHT', 'TRAIN'],
    'max_transfers': 2,
    'max_results': 10,
    'allow_rac': False,
    'allow_unknown_availability': True,
}
print('Request:', json.dumps(payload, indent=2))
print('WARNING: this will issue LIVE provider queries and may consume credits.')
if os.environ.get('ROUTEWISE_CONFIRM_LIVE_E2E') != 'YES':
    raise SystemExit('ABORT: set ROUTEWISE_CONFIRM_LIVE_E2E=YES to execute.')

with TestClient(app) as client:
    response = client.post('/api/v1/search-v2', json=payload, timeout=120)
print('HTTP status:', response.status_code)
try:
    result = response.json()
except ValueError:
    print('Non-JSON response (first 1000 chars):', response.text[:1000])
    raise SystemExit(1)

out = ROOT / 'routewise_v2_live_e2e_result.json'
out.write_text(json.dumps(result, indent=2, default=str), encoding='utf-8')
print('Result file:', out)
print('Coverage:', json.dumps(result.get('search_coverage', {}), indent=2))
print('Warnings:', result.get('warnings'))
print('Routes:', len(result.get('routes', [])))
print('Conditional routes:', len(result.get('conditional_routes', [])))
print('City candidates:', len(result.get('city_candidates', [])))
if response.status_code != 200:
    print('Response:', json.dumps(result, indent=2)[:3000])
    raise SystemExit(1)
print('Completed live HTTP invocation. Inspect coverage and route verification flags; HTTP 200 is not proof of usable inventory.')
