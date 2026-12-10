from unittest import TestCase

from trips.domain.truck import STANDARD_TRUCK


class TruckTests(TestCase):
    def test_gross_weight_adds_the_empty_truck(self):
        self.assertEqual(STANDARD_TRUCK.gross_weight_lb(40_000), 75_000)

    def test_legal_limit_is_on_the_gross_weight(self):
        self.assertFalse(STANDARD_TRUCK.is_overweight(45_000))  # 80,000 lb gross: at the limit
        self.assertTrue(STANDARD_TRUCK.is_overweight(45_001))
        self.assertEqual(STANDARD_TRUCK.max_legal_load_lb, 45_000)

    def test_dimensions_in_metres(self):
        self.assertAlmostEqual(STANDARD_TRUCK.length_m, 21.34, places=2)
        self.assertAlmostEqual(STANDARD_TRUCK.height_m, 4.11, places=2)
