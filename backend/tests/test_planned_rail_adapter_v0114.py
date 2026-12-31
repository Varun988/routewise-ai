import unittest
from datetime import date
from unittest.mock import patch
from routewise.planned_rail_adapter import (make_planned_rail_search,
    RailAdapterConfigurationError)
from routewise.providers.rail_compare import RailComparison
from routewise.provider_adapters import IncompleteRailInventory

D=date(2027,1,20)

class Planner:
    def execute(self, *args): raise AssertionError('No provider calls in these tests')

class PlannedRailAdapterTests(unittest.TestCase):
    def test_calls_existing_comparison_with_station_codes(self):
        with patch('routewise.planned_rail_adapter.compare_rail',return_value=RailComparison((),(),False,0)) as call:
            search=make_planned_rail_search(Planner(),lambda:'search-001',allowed_stations={'NDLS','ADI'})
            self.assertEqual(search(origin='NDLS',destination='ADI',journey_date=D),())
            self.assertEqual(call.call_args.kwargs['origin'],'NDLS')
            self.assertEqual(call.call_args.kwargs['destination'],'ADI')
            self.assertEqual(call.call_args.kwargs['travel_date'],D)
            self.assertEqual(call.call_args.args[1],'search-001')

    def test_incomplete_comparison_withheld(self):
        with patch('routewise.planned_rail_adapter.compare_rail',return_value=RailComparison((),(),True,1)):
            search=make_planned_rail_search(Planner(),lambda:'search-002',allowed_stations={'NDLS','ADI'})
            with self.assertRaises(IncompleteRailInventory):
                search(origin='NDLS',destination='ADI',journey_date=D)

    def test_city_name_rejected_without_mapping(self):
        search=make_planned_rail_search(Planner(),lambda:'search-003',allowed_stations={'NDLS','ADI'})
        with self.assertRaises(ValueError):
            search(origin='delhi',destination='ahmedabad',journey_date=D)

    def test_no_search_id(self):
        search=make_planned_rail_search(Planner(),lambda:'',allowed_stations={'NDLS','ADI'})
        with self.assertRaises(RailAdapterConfigurationError):
            search(origin='NDLS',destination='ADI',journey_date=D)

    def test_no_planner(self):
        with self.assertRaises(RailAdapterConfigurationError):
            make_planned_rail_search(None,lambda:'search-004',allowed_stations={'NDLS','ADI'})

    def test_no_implicit_cancellation_fetch(self):
        with patch('routewise.planned_rail_adapter.compare_rail',return_value=RailComparison((),(),False,0)) as call:
            make_planned_rail_search(Planner(),lambda:'search-005',allowed_stations={'NDLS','ADI'},require_cancellation=True,
                cancellation_snapshot={})(origin='NDLS',destination='ADI',journey_date=D)
            self.assertTrue(call.call_args.kwargs['require_cancellation'])
            self.assertFalse(call.call_args.kwargs['fetch_cancellation'])

if __name__=='__main__': unittest.main()
