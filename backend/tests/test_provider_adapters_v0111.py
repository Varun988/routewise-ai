import unittest
from datetime import date
from unittest.mock import patch
from routewise.provider_adapters import (make_rail_search, make_bus_search,
    IncompleteRailInventory, InvalidProviderInventory)
from routewise.providers.rail_compare import RailComparison
from routewise.providers.preview_bridges import RailPreviewBatch

D=date(2027,1,20)

class ProviderAdapterTests(unittest.TestCase):
    def test_rail_empty_complete(self):
        search=make_rail_search(lambda **kw: RailComparison((),(),False,0))
        self.assertEqual(search(origin='NDLS',destination='ADI',journey_date=D),())

    def test_rail_incomplete_fails_closed(self):
        search=make_rail_search(lambda **kw: RailComparison((),(),True,1))
        with self.assertRaises(IncompleteRailInventory):
            search(origin='NDLS',destination='ADI',journey_date=D)

    def test_rail_rejected_preview_fails_closed(self):
        with patch('routewise.provider_adapters.rail_comparison_to_previews',return_value=RailPreviewBatch((),True,(),1)):
            search=make_rail_search(lambda **kw: RailComparison((),(),False,1))
            with self.assertRaises(IncompleteRailInventory):
                search(origin='NDLS',destination='ADI',journey_date=D)

    def test_rail_invalid_result(self):
        with self.assertRaises(InvalidProviderInventory):
            make_rail_search(lambda **kw: [])(origin='NDLS',destination='ADI',journey_date=D)

    def test_rail_rac_default_excluded(self):
        from types import SimpleNamespace
        p=SimpleNamespace(availability_status='RAC')
        ok=SimpleNamespace(availability_status='AVAILABLE')
        with patch('routewise.provider_adapters.rail_comparison_to_previews',return_value=RailPreviewBatch((p,ok),False,(),1)):
            cmp=lambda **kw: RailComparison((),(),False,1)
            self.assertEqual(make_rail_search(cmp)(origin='NDLS',destination='ADI',journey_date=D),(ok,))
            self.assertEqual(len(make_rail_search(cmp,allow_rac=True)(origin='NDLS',destination='ADI',journey_date=D)),2)

    def test_bus_empty_complete(self):
        self.assertEqual(make_bus_search(lambda **kw: [])(origin='Delhi',destination='Jaipur',journey_date=D),())

    def test_bus_rejects_raw_text(self):
        with self.assertRaises(InvalidProviderInventory):
            make_bus_search(lambda **kw: [{'text':'unverified'}])(origin='Delhi',destination='Jaipur',journey_date=D)

    def test_bus_missing_result(self):
        with self.assertRaises(InvalidProviderInventory):
            make_bus_search(lambda **kw: None)(origin='Delhi',destination='Jaipur',journey_date=D)

    def test_bad_query(self):
        with self.assertRaises(InvalidProviderInventory):
            make_bus_search(lambda **kw: [])(origin='Delhi',destination='Delhi',journey_date=D)

    def test_no_lookup(self):
        with self.assertRaises(ValueError): make_bus_search(None)

if __name__=='__main__': unittest.main()
