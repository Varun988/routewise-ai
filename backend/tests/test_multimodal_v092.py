import unittest
from datetime import datetime, timedelta, timezone
from routewise.multimodal import (Terminal, TravelLeg, Mode, Availability,
                                  JourneyError, build_journey, rank_journeys)

T = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 30, 10, tzinfo=T)
DEL = Terminal("NDLS", "New Delhi Railway Station", "Delhi")
AMD = Terminal("ADI", "Ahmedabad Junction", "Ahmedabad")
MUM = Terminal("MMCT", "Mumbai Central", "Mumbai")
OTHER = Terminal("AMD-BUS", "Ahmedabad Bus Terminal", "Ahmedabad")


def leg(mode=Mode.TRAIN, start=DEL, end=AMD, departure=None, hours=8,
        fare=1000, availability=Availability.CONFIRMED, verified=True,
        expiry=None):
    departure = departure or NOW + timedelta(days=1)
    return TravelLeg(mode, "SERVICE-1", start, end, departure,
                     departure + timedelta(hours=hours), fare, "offline-test",
                     availability, NOW, expiry or NOW + timedelta(hours=1), verified)


class MultimodalTests(unittest.TestCase):
    def test_direct(self):
        j = build_journey([leg()], at=NOW)
        self.assertEqual((j.total_fare_inr, j.transfers, j.duration_minutes), (1000, 0, 480))

    def test_train_bus(self):
        a = leg()
        b = leg(Mode.BUS, AMD, MUM, a.arrival + timedelta(hours=1), 9, 700)
        j = build_journey([a, b], at=NOW)
        self.assertEqual((j.total_fare_inr, j.transfers), (1700, 1))
        self.assertEqual(j.legs[1].origin.code, "ADI")

    def test_transfer_station_mismatch(self):
        a = leg()
        b = leg(Mode.BUS, OTHER, MUM, a.arrival + timedelta(hours=1))
        with self.assertRaisesRegex(JourneyError, "terminals"):
            build_journey([a, b], at=NOW)

    def test_short_transfer(self):
        a = leg()
        b = leg(Mode.BUS, AMD, MUM, a.arrival + timedelta(minutes=30))
        with self.assertRaisesRegex(JourneyError, "transfer"):
            build_journey([a, b], at=NOW)

    def test_waitlist_rejected(self):
        with self.assertRaisesRegex(JourneyError, "ineligible"):
            build_journey([leg(availability=Availability.WAITLIST)], at=NOW)

    def test_rac_opt_in(self):
        a = leg(availability=Availability.RAC)
        with self.assertRaises(JourneyError):
            build_journey([a], at=NOW)
        self.assertEqual(build_journey([a], at=NOW, allow_rac=True).transfers, 0)

    def test_stale_and_unverified(self):
        for a in (leg(verified=False), leg(expiry=NOW + timedelta(minutes=1))):
            at = NOW + timedelta(minutes=2)
            with self.assertRaises(JourneyError):
                build_journey([a], at=at)

    def test_ranking(self):
        cheap = build_journey([leg(fare=500, hours=10)], at=NOW)
        fast = build_journey([leg(Mode.FLIGHT, fare=2500, hours=2)], at=NOW)
        self.assertIs(rank_journeys([fast, cheap])[0], cheap)
        self.assertIs(rank_journeys([fast, cheap], priority="FASTEST")[0], fast)

    def test_timezone_required(self):
        with self.assertRaises(JourneyError):
            leg(departure=datetime(2026, 12, 31, 10))

    def test_invalid_fare(self):
        with self.assertRaises(JourneyError):
            leg(fare=True)


if __name__ == "__main__":
    unittest.main()
