import unittest
from datetime import datetime,timezone,timedelta
from routewise.providers.rail_cancellation import check_cancellation
NOW=datetime(2026,10,23,12,30,tzinfo=timezone.utc)
STOPS=('NDLS','CNB','LKO','GKP')

def snapshot(rows=None,**changes):
    data={'success':True,'dateISO':'2026-10-23','syncedAt':'2026-10-23T12:25:00Z','isArchivedFallback':False,'trains':rows or []}
    data.update(changes);return data

def partial(start='LKO',end='GKP'):
    return {'trainNumber':'12557','startDate':'23-10-2026','isPartial':True,'cancellationType':'PARTIALLY_CANCELLED','cancelledFromStation':start,'cancelledToStation':end}

def check(payload,boarding='NDLS',destination='CNB'):
    return check_cancellation(payload,train_number='12557',service_date='2026-10-23',boarding=boarding,destination=destination,station_codes=STOPS,now=NOW)

class CancellationTests(unittest.TestCase):
    def test_no_cancellation(self):self.assertTrue(check(snapshot()).permitted)
    def test_partial_unaffected(self):self.assertTrue(check(snapshot([partial()])).permitted)
    def test_partial_affected(self):self.assertFalse(check(snapshot([partial()]),'CNB','GKP').permitted)
    def test_full(self):
        row={'trainNumber':'12557','startDate':'23-10-2026','isPartial':False,'cancellationType':'FULLY_CANCELLED'}
        self.assertFalse(check(snapshot([row])).permitted)
    def test_archived(self):self.assertFalse(check(snapshot(isArchivedFallback=True)).permitted)
    def test_stale(self):self.assertFalse(check(snapshot(syncedAt='2026-10-23T10:00:00Z')).permitted)
    def test_unknown_partial_station(self):self.assertFalse(check(snapshot([partial('XYZ','GKP')])).permitted)
    def test_wrong_date(self):self.assertFalse(check(snapshot(dateISO='2026-10-22')).permitted)
    def test_boundary_conservative(self):self.assertFalse(check(snapshot([partial()]),'CNB','LKO').permitted)
    def test_missing_list(self):self.assertFalse(check(snapshot(trains=None)).permitted)
