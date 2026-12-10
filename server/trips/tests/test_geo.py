from unittest import TestCase

from trips.domain.geo import backtrack_mi, cumulative_mi

MI_PER_DEG_LAT = 69.09


def north(miles: float, lon: float = -97.0, step: float = 1.0) -> list[tuple[float, float]]:
    """A straight road going north from (30, lon), a point every `step` miles."""
    count = int(miles / step)
    return [(30.0 + i * step / MI_PER_DEG_LAT, lon) for i in range(count + 1)]


class BacktrackTests(TestCase):
    def test_a_straight_road_goes_over_no_ground_twice(self):
        self.assertEqual(backtrack_mi(north(100)), 0.0)

    def test_driving_out_to_a_dead_end_and_back_counts_the_way_back(self):
        out = north(40)
        route = out + out[::-1][1:]

        self.assertAlmostEqual(backtrack_mi(route), 40, delta=2)
        self.assertAlmostEqual(cumulative_mi(route)[-1], 80, delta=1)

    def test_a_short_turn_around_is_not_an_excursion(self):
        # Two miles too far, back two miles, then on again: a missed exit, not a dead end.
        overshoot = north(32)
        route = overshoot + overshoot[::-1][1:3] + north(60)[31:]

        self.assertLess(backtrack_mi(route), 2)

    def test_a_parallel_road_is_not_the_same_ground(self):
        route = north(40, lon=-97.0) + north(40, lon=-96.9)[::-1]  # a mile or more apart

        self.assertEqual(backtrack_mi(route), 0.0)

    def test_crossing_your_own_road_once_is_not_an_excursion(self):
        east = [(30.3, -97.1 + i * 0.01) for i in range(21)]
        route = north(40) + [(30.0 + 40 / MI_PER_DEG_LAT, -96.9)] + east[::-1]  # ends crossing the road at mile ~21

        self.assertLess(backtrack_mi(route), 2)

    def test_too_few_points(self):
        self.assertEqual(backtrack_mi([]), 0.0)
        self.assertEqual(backtrack_mi([(30.0, -97.0)]), 0.0)
