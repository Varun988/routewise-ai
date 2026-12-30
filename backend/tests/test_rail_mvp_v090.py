import os
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
from routewise.api.main import app
from routewise.rail_mvp import run_rail_mvp,RailLiveDisabled
from test_rail_compare_v079 import FakeRail,setup

NOW=datetime(2026,11,21,12,26,tzinfo=timezone.utc)
class FakeRailCancellation(FakeRail):
    def cancellation(self):
        self.calls.append('cancellation')
        return {'success':True,'dateISO':'2026-11-21','syncedAt':'2026-11-21T12:25:00Z',
                'isArchivedFallback':False,'total':0,'fullyCancelledCount':0,
                'partiallyCancelledCount':0,'trains':[]}
class RailMvpTests(unittest.TestCase):
    def test_offline_complete_direct(self):
        fake=FakeRailCancellation()
        result=run_rail_mvp(origin='NKE',destination='ANVT',travel_date='2026-11-21',
                            planner=setup(fake),cancellation_now=NOW)
        self.assertEqual(len(result['routes']),1)
        self.assertEqual(result['routes'][0]['total_fare_inr'],1300)
        self.assertEqual(fake.calls.count('cancellation'),1)
        self.assertFalse(result['live_verified'])
    def test_waitlist(self):
        fake=FakeRailCancellation(status='GNWL50',kind='WAITLIST')
        result=run_rail_mvp(origin='NKE',destination='ANVT',travel_date='2026-11-21',
                            planner=setup(fake),cancellation_now=NOW)
        self.assertEqual(result['routes'],[])
    def test_disabled(self):
        with patch.dict(os.environ,{'ROUTEWISE_LIVE_RAIL_ENABLED':'0'}):
            with self.assertRaises(RailLiveDisabled):
                run_rail_mvp(origin='NKE',destination='ANVT',travel_date='2026-11-21')
    def test_http_disabled(self):
        with patch.dict(os.environ,{'ROUTEWISE_LIVE_RAIL_ENABLED':'0'}):
            response=TestClient(app).post('/api/v1/search-rail',json={
                'origin_station':'NKE','destination_station':'ANVT','departure_date':'2026-11-21'})
        self.assertEqual(response.status_code,503)
    def test_input_validation(self):
        with self.assertRaises(ValueError):
            run_rail_mvp(origin='NKE',destination='ANVT',travel_date='2026-11-21',
                         max_candidates=99,planner=setup(FakeRailCancellation()))
