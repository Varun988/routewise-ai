import unittest

from routewise.providers.rail_compare import RailComparison
from routewise.providers.preview_bridges import rail_comparison_to_previews


class RailInventoryClassificationTests(unittest.TestCase):

    def test_waitlisted_candidate_is_rejected(self):
        comparison = RailComparison(
            journeys=(),
            rejected=(("12474", "validation failed:LEG_COMPOSITION"),),
            incomplete=False,
            executed=4,
        )

        batch = rail_comparison_to_previews(comparison)

        self.assertEqual(batch.previews, ())
        self.assertEqual(len(batch.rejected), 1)

        # Existing fail-closed behavior.
        self.assertTrue(batch.incomplete)

        # The underlying provider comparison was complete.
        self.assertFalse(comparison.incomplete)


if __name__ == "__main__":
    unittest.main()
