import unittest
from unittest.mock import patch
from routewise.bus_quote_service import preview_bus_quote, BusLiveDisabled

REF='3/Hyderabad/5/Vijayawada/2027-01-05/5204427657'
TEXT="""**Fresh Bus Electric** · AC Electric Seater/Sleeper (2+1)
Tue, 5 Jan 2027 · 7:00 AM → 12:15 PM
| Seat 19 | **₹597.45** · seat |
| Boarding | **6:15 AM** · Ameerpet |
| Dropping | **12:15 PM** · RTC Bus Stand |
| **Total** | **₹597.45** · taxes included |
- busRef: 3/Hyderabad/5/Vijayawada/2027-01-05/5204427657
"""
def fake(*args):
    return {'source':'ABHIBUS_MCP','data_mode':'PROVIDER_TEXT_UNVERIFIED','text':TEXT}

def call(**kwargs):
    return preview_bus_quote(bus_ref=REF,seat='19',boarding_point='Ameerpet',
                             dropping_point='RTC Bus Stand',**kwargs)

class BusPreviewTests(unittest.TestCase):
    @patch.dict('os.environ',{},clear=True)
    def test_live_disabled(self):
        with self.assertRaises(BusLiveDisabled):call()

    def test_offline_preview(self):
        result=call(quote_func=fake)
        self.assertEqual(result['fare_inr'],'597.45')
        self.assertEqual(result['fare_paise'],59745)
        self.assertEqual(result['boarding_at'],'2027-01-05T06:15:00+05:30')
        self.assertFalse(result['eligible_for_multimodal_ranking'])
        self.assertFalse(result['booking_guaranteed'])

    def test_reject_wrong_stop(self):
        def wrong(*args):
            return {'source':'ABHIBUS_MCP','data_mode':'PROVIDER_TEXT_UNVERIFIED',
                    'text':TEXT.replace('Ameerpet','KPHB')}
        with self.assertRaises(ValueError):call(quote_func=wrong)

    def test_bad_seat(self):
        with self.assertRaises(ValueError):preview_bus_quote(
            bus_ref=REF,seat='',boarding_point='Ameerpet',dropping_point='RTC Bus Stand',quote_func=fake)

if __name__=='__main__':unittest.main()
