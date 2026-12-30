import tempfile,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from routewise.providers.persistent_budget import PersistentCreditLedger
from routewise.providers.budget import BudgetExceeded
class PersistentBudgetTests(unittest.TestCase):
    def test_restart_and_per_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'ledger.db'
            PersistentCreditLedger(path,max_calls_daily=1).reserve('a',provider='train')
            other=PersistentCreditLedger(path,max_calls_daily=1)
            with self.assertRaises(BudgetExceeded):other.reserve('b',provider='train')
            other.reserve('b',provider='bus')
    def test_atomic_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'ledger.db';PersistentCreditLedger(path,max_calls_daily=3)
            def reserve(i):
                try:PersistentCreditLedger(path,max_calls_daily=3).reserve(str(i),provider='train');return 1
                except BudgetExceeded:return 0
            with ThreadPoolExecutor(max_workers=8) as pool:self.assertEqual(sum(pool.map(reserve,range(20))),3)
    def test_planned_client_caches(self):
        from routewise.providers.planned_client import PlannedClient
        from routewise.providers.request_planner import RequestPlanner
        from routewise.providers.cost_control import CreditLedger
        class Mock:
            calls=0
            def quote(self,q):self.calls+=1;return q
        mock=Mock();client=PlannedClient('train',RequestPlanner({'train':mock},CreditLedger()),'s')
        self.assertEqual(client.quote('x').quote, 'x')
        self.assertEqual(client.quote('x').quote, 'x')
        self.assertEqual(mock.calls,1)
