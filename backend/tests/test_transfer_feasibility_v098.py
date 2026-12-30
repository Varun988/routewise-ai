import unittest
from datetime import datetime, timedelta, timezone
from routewise.multimodal import Mode
from routewise.option_previews import OptionPreview
from routewise.transfer_feasibility import (
    LocalTransfer, TransferPolicy, TransferError, evaluate_connection, evaluate_itinerary)

IST = timezone(timedelta(hours=5, minutes=30))
T = datetime(2027, 1, 5, 10, tzinfo=IST)

def leg(mode, origin, destination, depart, arrive, fare=10000):
    return OptionPreview(mode, 'TEST', 'sample', origin, destination, depart,
                         arrive, fare, T - timedelta(days=1))

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.train = leg(Mode.TRAIN, 'Bengaluru City', 'Mumbai Central', T-timedelta(hours=24), T)

    def flight(self, at, origin='Mumbai Airport'):
        return leg(Mode.FLIGHT, origin, 'Delhi Airport', at, at+timedelta(hours=2), 250000)

    def test_train_to_flight_one_hour_rejected(self):
        r = evaluate_connection(self.train, self.flight(T+timedelta(hours=1)),
                                local_transfer=LocalTransfer('Mumbai Central','Mumbai Airport',75,15000))
        self.assertFalse(r['schedule_feasible'])
        self.assertIn('INSUFFICIENT_CONNECTION_TIME',r['reasons'])
        self.assertEqual(r['required_connection_minutes'],240)

    def test_train_to_flight_five_hours_passes_schedule(self):
        r = evaluate_connection(self.train, self.flight(T+timedelta(hours=5)),
                                local_transfer=LocalTransfer('Mumbai Central','Mumbai Airport',75,15000))
        self.assertTrue(r['schedule_feasible'])
        self.assertFalse(r['verified_itinerary'])

    def test_different_stops_require_explicit_transfer(self):
        r = evaluate_connection(self.train, self.flight(T+timedelta(hours=5)))
        self.assertIn('EXPLICIT_LOCAL_TRANSFER_REQUIRED',r['reasons'])

    def test_mismatched_transfer_rejected(self):
        with self.assertRaises(TransferError):
            evaluate_connection(self.train, self.flight(T+timedelta(hours=5)),
                                local_transfer=LocalTransfer('Wrong Station','Mumbai Airport',45,10000))

    def test_same_station_train_transfer(self):
        second = leg(Mode.TRAIN, 'Mumbai Central','Delhi Station', T+timedelta(hours=2),T+timedelta(hours=24))
        self.assertTrue(evaluate_connection(self.train, second)['schedule_feasible'])

    def test_overnight_transfer(self):
        first = leg(Mode.BUS, 'A','B', T+timedelta(hours=10),T+timedelta(hours=13))
        second = leg(Mode.TRAIN, 'B','C', T+timedelta(hours=15),T+timedelta(hours=24))
        self.assertTrue(evaluate_connection(first,second)['schedule_feasible'])

    def test_max_wait_rejected(self):
        second = leg(Mode.TRAIN, 'Mumbai Central','Delhi Station', T+timedelta(hours=14),T+timedelta(hours=35))
        self.assertIn('WAIT_EXCEEDS_POLICY',evaluate_connection(self.train,second)['reasons'])

    def test_full_fare_includes_transfer(self):
        r = evaluate_itinerary([self.train,self.flight(T+timedelta(hours=5))],
            transfers=[LocalTransfer('Mumbai Central','Mumbai Airport',75,15000)])
        self.assertTrue(r['schedule_feasible'])
        self.assertEqual(r['total_fare_paise'],275000)
        self.assertFalse(r['booking_guaranteed'])

    def test_missing_transfer_fails_full_itinerary(self):
        r = evaluate_itinerary([self.train,self.flight(T+timedelta(hours=5))])
        self.assertFalse(r['schedule_feasible'])

    def test_negative_fare_rejected(self):
        with self.assertRaises(TransferError):
            LocalTransfer('A','B',30,-1)

    def test_policy_rejects_invalid_max_wait(self):
        with self.assertRaises(TransferError):
            TransferPolicy(maximum_wait_minutes=0)

    def test_transfer_count_must_match(self):
        with self.assertRaises(TransferError):
            evaluate_itinerary([self.train,self.flight(T+timedelta(hours=5))], transfers=[])

    def test_reject_departure_before_arrival(self):
        second = leg(Mode.TRAIN,'Mumbai Central','Delhi Station',T-timedelta(minutes=1),T+timedelta(hours=10))
        self.assertIn('NEXT_DEPARTURE_BEFORE_ARRIVAL',evaluate_connection(self.train,second)['reasons'])

    def test_single_leg_preview(self):
        r = evaluate_itinerary([self.train])
        self.assertTrue(r['schedule_feasible'])
        self.assertEqual(r['total_fare_paise'],10000)
        self.assertFalse(r['verified_itinerary'])

if __name__ == '__main__':
    unittest.main()
