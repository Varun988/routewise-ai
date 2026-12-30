import unittest
from datetime import datetime,timezone
from test_rail_compare_v079 import FakeRail,setup
from routewise.providers.rail_compare import compare_rail
NOW=datetime(2026,11,21,12,30,tzinfo=timezone.utc)
def snapshot(rows=None,**changes):
    data={'success':True,'dateISO':'2026-11-21','syncedAt':'2026-11-21T12:25:00Z','isArchivedFallback':False,'trains':rows or []}
    data.update(changes)
    return data
def compare(payload):
    return compare_rail(setup(FakeRail()),'s',origin='NKE',destination='ANVT',travel_date='2026-11-21',require_cancellation=True,cancellation_snapshot=payload,cancellation_now=NOW)
class CompareCancellationTests(unittest.TestCase):
    def test_fresh_no_cancellation(self):
        result=compare(snapshot())
        self.assertEqual(len(result.journeys),1)
        self.assertFalse(result.live_verified)
    def test_full_cancel(self):
        row={'trainNumber':'12557','startDate':'21-11-2026','isPartial':False,'cancellationType':'FULLY_CANCELLED'}
        result=compare(snapshot([row]))
        self.assertFalse(result.journeys)
    def test_archived_fails_closed(self):
        self.assertFalse(compare(snapshot(isArchivedFallback=True)).journeys)
    def test_missing_snapshot_fails_closed(self):
        self.assertFalse(compare(None).journeys)
    def test_stale_fails_closed(self):
        self.assertFalse(compare(snapshot(syncedAt='2026-11-21T10:00:00Z')).journeys)
