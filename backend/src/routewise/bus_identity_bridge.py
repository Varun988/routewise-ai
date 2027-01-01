"""Explicit, offline AbhiBus point identity bridge for validated OptionPreview records.

The caller must curate exact (city, provider point label) to registry stop IDs.
No fuzzy matching, inferred coordinates, MCP calls, or booking assertions.
"""
from dataclasses import replace
from .location_registry import LocationRegistry, LocationResolutionError
from .option_previews import OptionPreview
from .multimodal import Mode


class BusIdentityError(LocationResolutionError):
    pass


def _key(value):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > 256:
        raise BusIdentityError('Invalid bus point identity')
    return value.strip().casefold()


class BusPointResolver:
    def __init__(self, registry, mappings):
        if not isinstance(registry, LocationRegistry):
            raise BusIdentityError('LocationRegistry required')
        if not isinstance(mappings, dict) or len(mappings) > 1000:
            raise BusIdentityError('Bounded mapping dictionary required')
        self.registry = registry
        self._codes = {}
        for key, stop_id in mappings.items():
            if not isinstance(key, tuple) or len(key) != 2:
                raise BusIdentityError('Mapping key must be (city, boarding point)')
            city, point = map(_key, key)
            stop = registry.stop(stop_id)
            if stop.mode != 'BUS' or _key(stop.city) != city:
                raise BusIdentityError('Mapping must reference BUS stop in same city')
            pair = (city, point)
            if pair in self._codes:
                raise BusIdentityError('Duplicate normalized bus point')
            self._codes[pair] = stop.provider_code

    def resolve(self, city, point):
        try:
            return self._codes[(_key(city), _key(point))]
        except KeyError as exc:
            raise BusIdentityError('Unregistered AbhiBus boarding/dropping point') from exc

    def normalize(self, preview):
        """Translate a validated bus preview's City::Point labels to provider codes.

        Call this BEFORE existing canonicalize_previews(); that function then
        converts provider codes to exact registry stop IDs.
        """
        if not isinstance(preview, OptionPreview) or preview.mode != Mode.BUS or preview.provider != 'ABHIBUS_MCP':
            raise BusIdentityError('Validated AbhiBus OptionPreview required')
        def endpoint(value):
            if not isinstance(value, str) or value.count('::') != 1:
                raise BusIdentityError('Expected City::Point bus endpoint')
            city, point = value.split('::', 1)
            return self.resolve(city, point)
        origin = endpoint(preview.origin_stop)
        destination = endpoint(preview.destination_stop)
        if origin.casefold() == destination.casefold():
            raise BusIdentityError('Identical bus endpoints')
        return replace(preview, origin_stop=origin, destination_stop=destination)


def make_identity_aware_bus_search(search, resolver):
    """Wrap an existing validated bus adapter; never invokes MCP itself."""
    if not callable(search) or not isinstance(resolver, BusPointResolver):
        raise BusIdentityError('Validated search callable and resolver required')
    def wrapped(*, origin, destination, journey_date):
        records = tuple(search(origin=origin, destination=destination, journey_date=journey_date))
        return tuple(resolver.normalize(record) for record in records)
    return wrapped
