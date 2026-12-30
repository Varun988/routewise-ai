import unittest
from routewise.graph_discovery import NetworkEdge, discover_paths, GraphDiscoveryError


def e(a, b, mode, fare, mins):
    return NetworkEdge(a, b, mode, fare, mins)


class GraphDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.edges = [e('A','D','FLIGHT',8000,90), e('A','B','BUS',1000,120),
                      e('B','D','TRAIN',1500,180), e('A','C','TRAIN',3000,100),
                      e('C','D','BUS',500,100), e('B','A','BUS',50,50)]

    def test_cheapest(self):
        result = discover_paths(self.edges, 'A','D')
        self.assertEqual(tuple(x.casefold() for x in result.paths[0].cities), ('a','b','d'))
        self.assertEqual(result.paths[0].estimated_fare_paise, 2500)

    def test_fastest(self):
        result = discover_paths(self.edges, 'A','D', optimize='FASTEST')
        self.assertEqual(len(result.paths[0].edges), 1)

    def test_direct_only(self):
        result = discover_paths(self.edges, 'A','D', max_legs=1)
        self.assertEqual(len(result.paths), 1)

    def test_mode_filter(self):
        result = discover_paths(self.edges, 'A','D', allowed_modes=('BUS','TRAIN'))
        self.assertTrue(all(edge.mode != 'FLIGHT' for p in result.paths for edge in p.edges))

    def test_budget(self):
        result = discover_paths(self.edges, 'A','D', max_fare_paise=2600)
        self.assertEqual(len(result.paths), 1)

    def test_duration(self):
        result = discover_paths(self.edges, 'A','D', max_duration_minutes=150)
        self.assertEqual(len(result.paths), 1)

    def test_cycle_rejected(self):
        result = discover_paths(self.edges, 'A','D')
        self.assertTrue(all(len(set(c.casefold() for c in p.cities)) == len(p.cities) for p in result.paths))

    def test_expansion_limit(self):
        result = discover_paths(self.edges, 'A','D', max_expansions=1)
        self.assertEqual(result.expansions, 1)
        self.assertTrue(result.truncated)

    def test_result_limit(self):
        result = discover_paths(self.edges, 'A','D', max_results=1)
        self.assertEqual(len(result.paths), 1)
        self.assertTrue(result.truncated)

    def test_unreachable(self):
        self.assertEqual(discover_paths(self.edges, 'Z','D').paths, ())

    def test_bad_edge(self):
        with self.assertRaises(GraphDiscoveryError):
            e('A','B','BOAT',100,20)

    def test_bad_limits(self):
        with self.assertRaises(GraphDiscoveryError):
            discover_paths(self.edges, 'A','D', max_expansions=0)

    def test_no_invented_edges(self):
        result = discover_paths([e('A','B','BUS',100,20)], 'A','D')
        self.assertEqual(result.paths, ())


if __name__ == '__main__':
    unittest.main()
