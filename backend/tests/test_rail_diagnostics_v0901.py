import unittest
from unittest.mock import patch
from test_rail_compare_v079 import FakeRail,setup
from routewise.providers.rail_compare import compare_rail
from routewise.providers.rail_ticket import TicketDataError

class DiagnosticTests(unittest.TestCase):
    def test_fare_stage(self):
        with patch('routewise.providers.rail_compare.normalize_fare',side_effect=TicketDataError('private data')):
            result=compare_rail(setup(FakeRail()),'s',origin='NKE',destination='ANVT',
                                travel_date='2026-11-21',diagnostic_categories=True)
        self.assertEqual(result.rejected[0][1],'validation failed:FARE')
        self.assertNotIn('private',str(result.rejected))
    def test_legacy_reason_unchanged(self):
        with patch('routewise.providers.rail_compare.normalize_fare',side_effect=TicketDataError('private data')):
            result=compare_rail(setup(FakeRail()),'s',origin='NKE',destination='ANVT',travel_date='2026-11-21')
        self.assertEqual(result.rejected[0][1],'validation failed')
    def test_schedule_stage(self):
        with patch('routewise.providers.rail_compare.normalize_schedule',side_effect=ValueError('private')):
            result=compare_rail(setup(FakeRail()),'s',origin='NKE',destination='ANVT',
                                travel_date='2026-11-21',diagnostic_categories=True)
        self.assertEqual(result.rejected[0][1],'validation failed:SCHEDULE')
