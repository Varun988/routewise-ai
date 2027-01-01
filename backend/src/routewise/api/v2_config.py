"""Explicit, opt-in, offline v2 network configuration. No inferred connections.

Only trusted local JSON files may supply topology and stop metadata. No live
adapters, booking or provider access are configured here.
"""
from routewise.core.config import get_settings
import json
import os
from pathlib import Path
from routewise.graph_discovery import NetworkEdge
from routewise.location_registry import LocationRegistry, Stop
from routewise.transfer_feasibility import LocalTransfer
from routewise.provider_guard import ProviderGuard, GuardPolicy
from routewise.api.v2 import V2Config


class V2ConfigurationError(ValueError):
    pass


def _records(data, key, limit):
    rows = data.get(key)
    if not isinstance(rows, list) or len(rows) > limit:
        raise V2ConfigurationError('Invalid ' + key)
    if any(not isinstance(row, dict) for row in rows):
        raise V2ConfigurationError('Invalid ' + key + ' record')
    return rows


def load_v2_config(path):
    file = Path(path)
    if not file.is_file() or file.stat().st_size > 1_000_000:
        raise V2ConfigurationError('Missing or oversized v2 configuration')
    try:
        data = json.loads(file.read_text(encoding='utf-8'))
        multi_terminal_enabled = get_settings().routewise_multi_terminal_enabled
        if not isinstance(data, dict) or (set(data) != {'version','stops','edges','transfers'} and not (multi_terminal_enabled and set(data) == {'version','stops','edges','transfers','aliases'})):
            raise V2ConfigurationError('Invalid v2 configuration fields')
        stops = tuple(Stop(**row) for row in _records(data,'stops',10000))
        edges = tuple(NetworkEdge(**row) for row in _records(data,'edges',10000))
        transfers = tuple(LocalTransfer(**row) for row in _records(data,'transfers',1000))
        registry = LocationRegistry(data['version'],stops,aliases=data.get('aliases'),transfers=transfers)
        cities = {s.city.strip().casefold() for s in stops}
        for edge in edges:
            if edge.origin.strip().casefold() not in cities or edge.destination.strip().casefold() not in cities:
                raise V2ConfigurationError('Edge references unknown city')
            if multi_terminal_enabled:
                registry.candidates(edge.origin,edge.mode.strip().upper())
                registry.candidates(edge.destination,edge.mode.strip().upper())
            else:
                registry.resolve_unique(edge.origin,edge.mode.strip().upper())
                registry.resolve_unique(edge.destination,edge.mode.strip().upper())
        guard = ProviderGuard({name:GuardPolicy() for name in ('kiwi','bus','rail')},enabled=False)
        return V2Config(edges,registry,guard)
    except (OSError,UnicodeError,json.JSONDecodeError,TypeError,KeyError,ValueError) as exc:
        raise V2ConfigurationError('Invalid v2 network configuration: ' + str(exc)) from exc


def configure_v2_from_env(app):
    """No-op unless explicitly configured; never turns on live providers."""
    value = get_settings().routewise_v2_config_path
    if not value:
        return False
    app.state.routewise_v2 = load_v2_config(value)
    return True
