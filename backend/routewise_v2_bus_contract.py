"""Read-only audit of the existing V2 bus contract. Never calls providers."""
import ast
import json
import os
from pathlib import Path


def _source(root, relative):
    path = Path(root) / relative
    if not path.is_file():
        raise FileNotFoundError(str(path))
    return path.read_text(encoding='utf-8')


def _functions(text):
    tree = ast.parse(text)
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            found[node.name] = {
                'positional': [a.arg for a in args.posonlyargs + args.args],
                'keyword_only': [a.arg for a in args.kwonlyargs],
            }
    return found


def audit(root, environ=None):
    root = Path(root)
    env = os.environ if environ is None else environ
    base = root / 'src/routewise'
    startup = _source(base, 'api/live_startup.py')
    adapters = _source(base, 'provider_adapters.py')
    curated_path = base / 'providers/curated_bus.py'
    curated = curated_path.read_text(encoding='utf-8') if curated_path.is_file() else ''
    config_path = env.get('ROUTEWISE_REVIEWED_BUS_CONFIG', '')
    ledger_path = env.get('ROUTEWISE_PROVIDER_LEDGER_DB', '')
    v2_path = env.get('ROUTEWISE_V2_CONFIG_PATH', '')
    config = None
    config_error = None
    if v2_path:
        try:
            data = json.loads(Path(v2_path).read_text(encoding='utf-8'))
            config = {
                'bus_stops': sum(row.get('mode') == 'BUS' for row in data.get('stops', [])),
                'bus_edges': sum(row.get('mode') == 'BUS' for row in data.get('edges', [])),
            }
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            config_error = type(exc).__name__
    funcs = _functions(adapters)
    startup_funcs = _functions(startup)
    return {
        'network_requests': 0,
        'provider_activation': False,
        'existing_bus_adapter': 'make_bus_search' in funcs,
        'bus_adapter_parameters': funcs.get('make_bus_search'),
        'startup_configure_live_v2': 'configure_live_v2' in startup_funcs,
        'startup_mentions_reviewed_bus_config': 'ROUTEWISE_REVIEWED_BUS_CONFIG' in startup,
        'curated_bus_module_present': curated_path.is_file(),
        'curated_bus_functions': sorted(_functions(curated)) if curated else [],
        'reviewed_bus_config_set': bool(config_path),
        'reviewed_bus_config_exists': bool(config_path) and Path(config_path).is_file(),
        'persistent_ledger_set': bool(ledger_path),
        'persistent_ledger_exists': bool(ledger_path) and Path(ledger_path).is_file(),
        'v2_network': config,
        'v2_network_read_error': config_error,
        'bus_inventory_verified': False,
        'next_gate': 'Inspect existing curated bus schema and supply reviewed structured seat quotes before enabling bus',
    }


def main():
    print(json.dumps(audit(Path(__file__).resolve().parent), indent=2))

if __name__ == '__main__':
    main()
