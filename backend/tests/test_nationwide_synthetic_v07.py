import unittest
from datetime import date
from routewise.nationwide_synthetic import generate,search_network,benchmark

class NationwideSyntheticV07Tests(unittest.TestCase):
    def test_counts(self):
        n=generate(city_count=24,days=3)
        self.assertEqual(len(n.terminals),72)
        self.assertEqual(len(n.services),432)
        self.assertEqual(len(n.transfers),144)

    def test_reproducible(self):
        self.assertEqual(generate(city_count=6),generate(city_count=6))

    def test_invalid(self):
        with self.assertRaises(ValueError):generate(city_count=2)
        with self.assertRaises(ValueError):generate(days=8)

    def test_overnight(self):
        n=generate(city_count=6)
        self.assertTrue(any(s.arrival.date()>s.departure.date() for s in n.services))

    def test_search_bounded(self):
        n=generate(city_count=12)
        r=search_network(n,'Delhi','Mumbai',max_expansions=100)
        self.assertLessEqual(r['expanded_states'],100)
        self.assertFalse(r['optimality_guaranteed'])

    def test_no_waitlist_or_soldout(self):
        n=generate(city_count=12)
        r=search_network(n,'Delhi','Bengaluru')
        for route in r['routes']:
            for leg in route['legs']:
                if leg['kind']=='INTERCITY':self.assertEqual(leg['status'],'AVAILABLE')

    def test_benchmark(self):
        r=benchmark()
        self.assertEqual([x['cities'] for x in r],[6,12,24])
        self.assertTrue(all(x['synthetic_only'] for x in r))

if __name__=='__main__':unittest.main()
