"""Versioned, explicit stop identities for planning, not a geographic database.

No city-to-stop guessing, no implicit local transfers, no live inventory.
All records must be curated from a trusted configuration source.
"""
from dataclasses import dataclass
from .provider_query_planner import ProviderQuery
from .transfer_feasibility import LocalTransfer


class LocationResolutionError(ValueError):
    pass


def _key(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 120:
        raise LocationResolutionError('Invalid location identifier')
    return value.strip().casefold()


@dataclass(frozen=True)
class Stop:
    stop_id: str
    city: str
    mode: str
    provider_code: str
    label: str

    def __post_init__(self):
        for value in (self.stop_id, self.city, self.provider_code, self.label):
            _key(value)
        if self.mode not in ('TRAIN', 'FLIGHT', 'BUS'):
            raise LocationResolutionError('Unsupported stop mode')
        if self.mode == 'FLIGHT' and (len(self.provider_code) != 3 or
                                      not self.provider_code.isascii() or
                                      not self.provider_code.isalpha() or
                                      self.provider_code != self.provider_code.upper()):
            raise LocationResolutionError('Flight provider code must be uppercase IATA')
        if self.mode == 'TRAIN' and (not self.provider_code.isascii() or
                                     not self.provider_code.isalnum() or
                                     self.provider_code != self.provider_code.upper() or
                                     len(self.provider_code) > 8):
            raise LocationResolutionError('Invalid rail station code')


class LocationRegistry:
    def __init__(self, version, stops, *, aliases=None, transfers=()):
        self.version = _key(version)
        records = tuple(stops)
        if not records or len(records) > 10000 or any(not isinstance(s, Stop) for s in records):
            raise LocationResolutionError('Nonempty bounded Stop collection required')
        ids = [_key(s.stop_id) for s in records]
        if len(set(ids)) != len(ids):
            raise LocationResolutionError('Duplicate stop identity')
        codes = [(s.mode, _key(s.provider_code)) for s in records]
        if len(set(codes)) != len(codes):
            raise LocationResolutionError('Duplicate mode/provider code')
        self.stops = tuple(records)
        self._by_id = dict(zip(ids, records))
        self._cities = {_key(s.city) for s in records}
        self._aliases = {}
        for alias, city in (aliases or {}).items():
            alias_key, city_key = _key(alias), _key(city)
            if city_key not in self._cities or (alias_key in self._cities and alias_key != city_key):
                raise LocationResolutionError('Unknown city or conflicting alias')
            if alias_key in self._aliases and self._aliases[alias_key] != city_key:
                raise LocationResolutionError('Conflicting alias')
            self._aliases[alias_key] = city_key
        self.transfers = tuple(transfers)
        if len(self.transfers) > 1000:
            raise LocationResolutionError('Too many local transfers')
        for t in self.transfers:
            if not isinstance(t, LocalTransfer):
                raise LocationResolutionError('Invalid local transfer')
            a, b = self.stop(t.origin_stop), self.stop(t.destination_stop)
            if _key(a.city) != _key(b.city):
                raise LocationResolutionError('Cross-city local transfer prohibited')

    def stop(self, stop_id):
        try:
            return self._by_id[_key(stop_id)]
        except KeyError as exc:
            raise LocationResolutionError('Unknown exact stop') from exc

    def city(self, name):
        key = _key(name)
        key = self._aliases.get(key, key)
        if key not in self._cities:
            raise LocationResolutionError('Unknown city; no inferred location')
        return key

    def candidates(self, name, mode):
        if mode not in ('TRAIN', 'FLIGHT', 'BUS'):
            raise LocationResolutionError('Unsupported mode')
        key = _key(name)
        if key in self._by_id:
            stop = self._by_id[key]
            if stop.mode != mode:
                raise LocationResolutionError('Stop incompatible with requested mode')
            return (stop,)
        city = self.city(name)
        result = tuple(s for s in self.stops if _key(s.city) == city and s.mode == mode)
        if not result:
            raise LocationResolutionError('No configured stops for mode and city')
        return result

    def resolve_unique(self, name, mode):
        result = self.candidates(name, mode)
        if len(result) != 1:
            raise LocationResolutionError('Ambiguous city: choose an exact stop')
        return result[0]

    def provider_query(self, query):
        """Resolve only unambiguous endpoints; never invent a stop or expand calls."""
        if not isinstance(query, ProviderQuery):
            raise LocationResolutionError('ProviderQuery required')
        mode = query.mode.strip().upper()
        origin = self.resolve_unique(query.origin, mode)
        destination = self.resolve_unique(query.destination, mode)
        if _key(origin.stop_id) == _key(destination.stop_id):
            raise LocationResolutionError('Same stop')
        return ProviderQuery(mode, origin.provider_code, destination.provider_code,
                             query.journey_date, query.tentative_date)

    def transfer(self, origin_stop, destination_stop):
        """Returns only an explicitly configured directed transfer, if unique."""
        self.stop(origin_stop)
        self.stop(destination_stop)
        matches = tuple(t for t in self.transfers if
                        _key(t.origin_stop) == _key(origin_stop) and
                        _key(t.destination_stop) == _key(destination_stop))
        if len(matches) > 1:
            raise LocationResolutionError('Ambiguous transfer estimate')
        return matches[0] if matches else None
