import unittest
from datetime import datetime, timezone, timedelta
from routewise.multimodal import Mode
from routewise.option_previews import OptionPreview, PreviewError, from_abhibus_quote, compare_previews, preview_connection

UTC = timezone.utc

def sample(**changes):
    base = dict(provider='ABHIBUS_MCP', data_mode='PROVIDER_QUOTE', currency='INR',
        live_verified=False, booking_guaranteed=False, eligible_for_multimodal_ranking=False,
        bus_ref='test/ref', boarding_point='Ameerpet', dropping_point='RTC Bus Stand',
        boarding_at='2027-01-05T06:15:00+05:30', dropping_at='2027-01-05T12:15:00+05:30',
        observed_at='2026-12-30T15:00:00+00:00', fare_paise=59745)
    base.update(changes)
    return base

class PreviewTests(unittest.TestCase):
    def test_exact_paise_and_stops(self):
        x = from_abhibus_quote(sample())
        self.assertEqual((x.fare_paise, x.origin_stop, x.destination_stop), (59745, 'Ameerpet', 'RTC Bus Stand'))
        self.assertFalse(x.verified)

    def test_refuse_verified_claim(self):
        with self.assertRaises(PreviewError):
            from_abhibus_quote(sample(live_verified=True))
        with self.assertRaises(PreviewError):
            from_abhibus_quote(sample(eligible_for_multimodal_ranking=True))

    def test_refuse_wrong_currency(self):
        with self.assertRaises(PreviewError):
            from_abhibus_quote(sample(currency='USD'))

    def test_refuse_fractional_paise(self):
        with self.assertRaises(PreviewError):
            from_abhibus_quote(sample(fare_paise=597.45))

    def test_refuse_naive_time(self):
        with self.assertRaises(PreviewError):
            from_abhibus_quote(sample(boarding_at='2027-01-05T06:15:00'))

    def test_sort_individual_previews(self):
        a = from_abhibus_quote(sample())
        b = from_abhibus_quote(sample(bus_ref='other', fare_paise=40000,
            dropping_at='2027-01-05T14:15:00+05:30'))
        self.assertEqual(compare_previews([a,b])[0], b)
        self.assertEqual(compare_previews([a,b], priority='FASTEST')[0], a)

    def test_connection_stop_mismatch(self):
        a = from_abhibus_quote(sample())
        b = from_abhibus_quote(sample(bus_ref='other', boarding_point='Vijayawada Airport',
            boarding_at='2027-01-05T14:00:00+05:30', dropping_at='2027-01-05T17:00:00+05:30'))
        self.assertFalse(preview_connection(a,b)['connection_plausible'])

    def test_connection_short_transfer(self):
        a = from_abhibus_quote(sample())
        b = from_abhibus_quote(sample(bus_ref='other', boarding_point='RTC Bus Stand',
            boarding_at='2027-01-05T12:30:00+05:30', dropping_at='2027-01-05T17:00:00+05:30'))
        self.assertFalse(preview_connection(a,b)['connection_plausible'])

    def test_connection_sufficient_but_unverified(self):
        a = from_abhibus_quote(sample())
        b = from_abhibus_quote(sample(bus_ref='other', boarding_point='RTC Bus Stand',
            boarding_at='2027-01-05T14:00:00+05:30', dropping_at='2027-01-05T17:00:00+05:30'))
        result = preview_connection(a,b)
        self.assertTrue(result['connection_plausible'])
        self.assertFalse(result['verified_itinerary'])

    def test_no_mutation_of_multimodal_contract(self):
        from routewise.multimodal import TravelLeg
        self.assertIn('fare_inr', TravelLeg.__dataclass_fields__)
        self.assertNotIn('fare_paise', TravelLeg.__dataclass_fields__)

if __name__ == '__main__':
    unittest.main()
