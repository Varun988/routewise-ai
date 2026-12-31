"""Opt-in validated AbhiBus adapter binding for existing RouteWise v2.

Converts explicitly registered query stop identities to city names
before curated quote lookup.

Validated quote previews are still resolved to exact registry stops.
No fuzzy matching, automatic seat selection, or booking.
"""

from dataclasses import replace

from .api.v2 import V2Config
from .bus_identity_bridge import (
    BusIdentityError,
    BusPointResolver,
    make_identity_aware_bus_search,
)


def _query_city_mapping(registry, point_mappings):
    """Build an explicit stop/code/city -> city lookup."""

    mapping = {}

    def register(identifier, city):
        if not isinstance(identifier, str) or not identifier.strip():
            raise BusIdentityError("Invalid bus query identifier")

        key = identifier.strip().casefold()

        existing = mapping.get(key)

        if existing is not None and existing != city:
            raise BusIdentityError(
                "Ambiguous bus query identifier"
            )

        mapping[key] = city

    for (city, point), stop_id in point_mappings.items():
        stop = registry.stop(stop_id)

        register(stop_id, stop.city)
        register(stop.provider_code, stop.city)
        register(stop.city, stop.city)

    return mapping


def with_validated_bus_search(config, search, point_mappings):
    """Bind a validated AbhiBus search to existing v2 routing."""

    if not isinstance(config, V2Config):
        raise ValueError("V2Config required")

    if config.bus_search is not None:
        raise ValueError("Refusing to replace existing bus adapter")

    if not callable(search):
        raise ValueError("Validated bus search callable required")

    resolver = BusPointResolver(
        config.registry,
        point_mappings,
    )

    query_cities = _query_city_mapping(
        config.registry,
        point_mappings,
    )

    def city_aware_search(*, origin, destination, journey_date):
        def resolve_city(identifier):
            if not isinstance(identifier, str):
                raise BusIdentityError(
                    "Invalid bus query identifier"
                )

            city = query_cities.get(
                identifier.strip().casefold()
            )

            if city is None:
                raise BusIdentityError(
                    "Unregistered bus query identifier"
                )

            return city

        return search(
            origin=resolve_city(origin),
            destination=resolve_city(destination),
            journey_date=journey_date,
        )

    identity_aware_search = make_identity_aware_bus_search(
        city_aware_search,
        resolver,
    )

    return replace(
        config,
        bus_search=identity_aware_search,
    )
