import io,unittest
from urllib.error import HTTPError,URLError
from routewise.providers.rail_http import RailHttpClient,RailTransportError,RailOperation,RailOperationProvider
from routewise.providers.request_planner import RequestPlanner,Lookup
from routewise.providers.cost_control import CreditLedger
class Response:
    status=200
    def __init__(self,raw=b'{}'):self.raw=raw
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,n):return self.raw
class DiagnosticTests(unittest.TestCase):
    def client(self,opener):return RailHttpClient(enabled=True,api_key='fake',opener=opener)
    def test_http_codes(self):
        for code,category in [(400,'HTTP_400'),(401,'HTTP_401'),(403,'HTTP_403'),(429,'HTTP_429'),(503,'HTTP_5XX')]:
            with self.subTest(code=code):
                def fail(req,timeout):raise HTTPError(req.full_url,code,'private',{},io.BytesIO(b'private'))
                with self.assertRaises(RailTransportError) as cm:self.client(fail).schedule('22691')
                self.assertEqual(cm.exception.category,category)
                self.assertNotIn('private',str(cm.exception))
    def test_network_timeout(self):
        for exc,category in [(TimeoutError('private'),'TIMEOUT'),(URLError('private'),'NETWORK')]:
            def fail(req,timeout):raise exc
            with self.assertRaises(RailTransportError) as cm:self.client(fail).schedule('22691')
            self.assertEqual(cm.exception.category,category)
    def test_json_errors(self):
        for body,category in [(b'invalid','BAD_JSON'),(b'{"success":false}','BAD_RESPONSE')]:
            with self.assertRaises(RailTransportError) as cm:self.client(lambda req,timeout:Response(body)).schedule('22691')
            self.assertEqual(cm.exception.category,category)
    def test_planner_safe_error(self):
        def fail(req,timeout):raise HTTPError(req.full_url,403,'private',{},None)
        ledger=CreditLedger(max_calls_per_search=1,max_credits_per_search=1,max_calls_total=1,max_credits_total=1)
        provider=RailOperationProvider(self.client(fail))
        item=Lookup('train',RailOperation('schedule',('22691',)))
        result=RequestPlanner({'train':provider},ledger).execute('s',[item])
        self.assertEqual(result.errors[item],'HTTP_403')
        self.assertEqual(ledger.snapshot('s')[0].calls,1)
