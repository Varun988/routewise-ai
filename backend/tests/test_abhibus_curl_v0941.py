import json
import subprocess
import unittest
from unittest.mock import patch
from routewise.providers.abhibus_mcp import search_buses, AbhiBusError, _call

SAMPLE = ('event: message\ndata: ' + json.dumps({
    'jsonrpc':'2.0','id':1,'result':{'content':[{'type':'text','text':'Bus preview'}]}
}) + '\n\n').encode()

class CurlTransportTests(unittest.TestCase):
    @patch('routewise.providers.abhibus_mcp.subprocess.run')
    def test_default_transport(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, SAMPLE, b'')
        result = search_buses('Hyderabad','Vijayawada','2027-01-05')
        self.assertEqual(result['text'], 'Bus preview')
        args, kwargs = run.call_args
        self.assertEqual(args[0][0], 'curl')
        self.assertNotIn('shell', kwargs)
        self.assertIn(b'"name": "search_buses"', kwargs['input'])

    @patch('routewise.providers.abhibus_mcp.subprocess.run')
    def test_http_error(self, run):
        run.return_value = subprocess.CompletedProcess([], 22, b'Forbidden', b'')
        with self.assertRaises(AbhiBusError):
            search_buses('Hyderabad','Vijayawada','2027-01-05')

    @patch('routewise.providers.abhibus_mcp.subprocess.run')
    def test_timeout(self, run):
        run.side_effect = subprocess.TimeoutExpired(['curl'],20)
        with self.assertRaises(AbhiBusError):
            search_buses('Hyderabad','Vijayawada','2027-01-05')

    @patch('routewise.providers.abhibus_mcp.subprocess.run')
    def test_booking_never_reaches_transport(self, run):
        with self.assertRaises(AbhiBusError):
            _call('create_booking',{})
        run.assert_not_called()

if __name__ == '__main__':
    unittest.main()
