import unittest
from routewise.providers.models import RailQuery
from routewise.providers.mock_rail import MockRailProvider
from routewise.providers.mock_multimodal import MockTransportProvider
from routewise.providers.unified_models import TransportQuery
from routewise.providers.budget import RequestBudget, BudgetExceeded
from routewise.providers.cache import CachedRailClient
from routewise.providers.multimodal_validator import validate_journey, validate_routes

T = RailQuery('10001', 'NDLS', 'JP', '2027-01-05', '3A')
B = TransportQuery('bus', 'BUS-1', 'JP-BUS', 'AMD-BUS', '2027-01-05')
F = TransportQuery('flight', 'FLIGHT-1', 'AMD-AIR', 'BOM-AIR', '2027-01-06')
M = {('train', 'TRAIN-1'): T, ('bus', 'BUS-1'): B, ('flight', 'FLIGHT-1'): F}
R = {'duration_minutes': 1200, 'legs': [
    {'kind': 'INTERCITY', 'mode': 'train', 'service_id': 'TRAIN-1', 'fare_inr': 999},
    {'kind': 'LOCAL_TRANSFER', 'mode': 'local', 'fare_inr': 80},
    {'kind': 'INTERCITY', 'mode': 'bus', 'service_id': 'BUS-1', 'fare_inr': 999},
    {'kind': 'LOCAL_TRANSFER', 'mode': 'local', 'fare_inr': 120},
    {'kind': 'INTERCITY', 'mode': 'flight', 'service_id': 'FLIGHT-1', 'fare_inr': 999}]}

def clients(train='CNF', bus='AVAILABLE', flight='AVAILABLE', budget=10):
    return {
        'train': CachedRailClient(MockRailProvider({T: {'status': train, 'fare_inr': 450}}), RequestBudget(budget)),
        'bus': CachedRailClient(MockTransportProvider('bus', {B: {'status': bus, 'fare_inr': 850}}), RequestBudget(budget)),
        'flight': CachedRailClient(MockTransportProvider('flight', {F: {'status': flight, 'fare_inr': 2200}}), RequestBudget(budget)),
    }

class MultimodalV062Tests(unittest.TestCase):
    def test_mixed_journey_repriced(self):
        a = validate_journey(R, M, clients())
        self.assertTrue(a.eligible)
        self.assertEqual(a.total_fare_inr, 3700)
        self.assertEqual(a.estimated_local_transfer_inr, 200)
        self.assertEqual(a.checked_by_mode, {'train': 1, 'bus': 1, 'flight': 1})

    def test_bus_sold_out_rejects_whole_journey(self):
        self.assertFalse(validate_journey(R, M, clients(bus='SOLD_OUT')).eligible)

    def test_flight_cancelled_rejects_whole_journey(self):
        self.assertFalse(validate_journey(R, M, clients(flight='CANCELLED')).eligible)

    def test_train_waitlist_rejects_whole_journey(self):
        self.assertFalse(validate_journey(R, M, clients(train='GNWL/5'), allow_rac=True).eligible)

    def test_rac_opt_in_only_for_train(self):
        self.assertFalse(validate_journey(R, M, clients(train='RAC/2')).eligible)
        self.assertTrue(validate_journey(R, M, clients(train='RAC/2'), allow_rac=True).eligible)

    def test_unknown_inventory_rejected(self):
        self.assertFalse(validate_journey(R, M, clients(flight='MAYBE')).eligible)

    def test_missing_mapping_rejected(self):
        self.assertFalse(validate_journey(R, {('train', 'TRAIN-1'): T}, clients()).eligible)

    def test_budget_failure_rejected(self):
        self.assertFalse(validate_journey(R, M, clients(budget=0)).eligible)

    def test_cache_shared_between_journeys(self):
        c = clients(budget=1)
        result = validate_routes([R, R], M, c)
        self.assertEqual(len(result['eligible']), 2)
        self.assertFalse(result['live_verified'])

    def test_invalid_local_transfer_fare(self):
        r = {'legs': R['legs'][:1] + [{'kind': 'LOCAL_TRANSFER', 'fare_inr': None}]}
        self.assertFalse(validate_journey(r, M, clients()).eligible)

    def test_query_date_validation(self):
        with self.assertRaises(ValueError):
            TransportQuery('bus', 'B', 'A', 'Z', '2027-02-30')

    def test_mode_mismatch(self):
        self.assertFalse(validate_journey(R, {**M, ('bus', 'BUS-1'): F}, clients()).eligible)

if __name__ == '__main__':
    unittest.main()
