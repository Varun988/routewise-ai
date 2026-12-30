import os
import unittest
from datetime import date
from unittest.mock import patch
from routewise.provider_guard import ProviderGuard, GuardPolicy, GuardError
from routewise.provider_query_planner import ProviderQuery
from routewise.providers.guarded_kiwi import guarded_flight_search, resolve_airport, AirportResolutionError


class GuardedKiwiTests(unittest.TestCase):
    def setUp(self):
        self.guard = ProviderGuard({'kiwi': GuardPolicy(max_calls_per_session=2)}, enabled=True)
        self.q = ProviderQuery('FLIGHT','Bangalore','Delhi',date(2027,1,5),False)

    def test_city_mapping(self):
        self.assertEqual(resolve_airport('Bangalore'), 'BLR')
        self.assertEqual(resolve_airport('Delhi'), 'DEL')

    def test_iata_passthrough(self):
        self.assertEqual(resolve_airport('blr'), 'BLR')

    def test_ambiguous_goa(self):
        with self.assertRaises(AirportResolutionError):
            resolve_airport('Goa')

    def test_unknown_city(self):
        with self.assertRaises(AirportResolutionError):
            resolve_airport('A')

    def test_no_live_default(self):
        with self.assertRaises(GuardError):
            guarded_flight_search(self.q, self.guard)

    def test_injected_search(self):
        calls = []
        def fake(**kw):
            calls.append(kw)
            return ['offer']
        result = guarded_flight_search(self.q, self.guard, flight_search=fake)
        self.assertEqual(result.value, ('offer',))
        self.assertEqual(calls[0]['origin'], 'BLR')
        self.assertEqual(calls[0]['destination'], 'DEL')

    def test_alias_cache(self):
        calls = []
        def fake(**kw):
            calls.append(kw)
            return []
        guarded_flight_search(self.q, self.guard, flight_search=fake)
        alias = ProviderQuery('FLIGHT','BLR','DEL',date(2027,1,5),False)
        result = guarded_flight_search(alias, self.guard, flight_search=fake)
        self.assertTrue(result.from_cache)
        self.assertEqual(len(calls), 1)

    def test_nonflight_rejected(self):
        with self.assertRaises(ValueError):
            guarded_flight_search(ProviderQuery('BUS','BLR','DEL',date(2027,1,5),False), self.guard, flight_search=lambda **k: [])

    def test_guard_disabled(self):
        guard = ProviderGuard({'kiwi': GuardPolicy()})
        with self.assertRaises(GuardError):
            guarded_flight_search(self.q, guard, flight_search=lambda **k: [])

    def test_environment_alone_not_enough(self):
        with patch.dict(os.environ, {'ROUTEWISE_LIVE_FLIGHT_ENABLED':'1'}):
            with self.assertRaises(GuardError):
                guarded_flight_search(self.q, self.guard)

    def test_live_flag_alone_not_enough(self):
        with patch.dict(os.environ, {'ROUTEWISE_LIVE_FLIGHT_ENABLED':'0'}):
            with self.assertRaises(GuardError):
                guarded_flight_search(self.q, self.guard, allow_live=True)

    def test_invalid_search(self):
        with self.assertRaises(ValueError):
            guarded_flight_search(self.q, self.guard, flight_search=3)


if __name__ == '__main__':
    unittest.main()
