import unittest
from datetime import datetime,timezone
from test_rail_compare_v079 import FakeRail,setup
from routewise.providers.rail_compare import compare_rail

NOW=datetime(2026,11,21,12,0,tzinfo=timezone.utc)

def snapshot(*,archived=False,cancelled=False):
    rows=[{'trainNumber':'12557','startDate':'21-11-2026','isPartial':False,
           'cancellationType':'FULLY_CANCELLED'}] if cancelled else []
    return {'success':True,'dateISO':'2026-11-21','syncedAt':'2026-11-21T11:59:00Z',
            'isArchivedFallback':archived,'total':len(rows),
            'fullyCancelledCount':len(rows),'partiallyCancelledCount':0,'trains':rows}

class RailWithCancellation(FakeRail):
    def __init__(self,data):super().__init__();self.data=data
    def cancellation(self):self.calls.append('cancellation');return self.data

class CompareLookupTests(unittest.TestCase):
    def run_case(self,data):
        provider=RailWithCancellation(data)
        planner=setup(provider)
        result=compare_rail(planner,'v083',origin='NKE',destination='ANVT',
                            travel_date='2026-11-21',fetch_cancellation=True,cancellation_now=NOW)
        return provider,result
    def test_fresh_empty(self):
        provider,result=self.run_case(snapshot())
        self.assertEqual(len(result.journeys),1)
        self.assertEqual(provider.calls.count('cancellation'),1)
    def test_fully_cancelled(self):
        provider,result=self.run_case(snapshot(cancelled=True))
        self.assertEqual(len(result.journeys),0)
    def test_archived(self):
        provider,result=self.run_case(snapshot(archived=True))
        self.assertEqual(len(result.journeys),0)
    def test_incomplete(self):
        data=snapshot();data['total']=3
        provider,result=self.run_case(data)
        self.assertEqual(len(result.journeys),0)
    def test_default_unchanged(self):
        provider=RailWithCancellation(snapshot(cancelled=True))
        planner=setup(provider)
        result=compare_rail(planner,'v083',origin='NKE',destination='ANVT',travel_date='2026-11-21')
        self.assertEqual(len(result.journeys),1)
        self.assertNotIn('cancellation',provider.calls)
