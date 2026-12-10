from datetime import UTC, datetime, timedelta
from unittest import TestCase

from trips.domain.checkpoints import place_rests, sample_checkpoints
from trips.domain.geo import cumulative_mi, haversine_mi, offset_midpoint, simplify
from trips.domain.rests import RestKind, required_rests

DEPARTURE = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)

# One degree of latitude is ~69.09 miles everywhere.
MI_PER_DEG_LAT = 69.09


def north(miles: float) -> tuple[float, float]:
    """A point `miles` north of (30, -97) along a meridian."""
    return (30 + miles / MI_PER_DEG_LAT, -97.0)


def minutes_after_departure(checkpoints) -> list[int]:
    """ETA offsets rounded to minutes: `north()` is accurate to ~0.01 mi, not exact."""
    return [round((c.eta - DEPARTURE).total_seconds() / 60) for c in checkpoints]


class GeoTests(TestCase):
    def test_haversine_known_distance(self):
        # Dallas to Denver city centres: ~663 miles great-circle.
        self.assertAlmostEqual(haversine_mi((32.7767, -96.7970), (39.7392, -104.9903)), 663, delta=3)

    def test_cumulative_distance(self):
        distances = cumulative_mi([north(0), north(10), north(30)])
        self.assertAlmostEqual(distances[1], 10, delta=0.05)
        self.assertAlmostEqual(distances[2], 30, delta=0.05)

    def test_simplify_matches_a_plain_implementation_on_a_jagged_line(self):
        def distance_sq(p, a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length_sq = dx * dx + dy * dy
            t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_sq))
            return (a[0] + t * dx - p[0]) ** 2 + (a[1] + t * dy - p[1]) ** 2

        def plain(points, tolerance):
            keep = {0, len(points) - 1}
            stack = [(0, len(points) - 1)]
            while stack:
                start, end = stack.pop()
                if end - start < 2:
                    continue
                far = max(range(start + 1, end), key=lambda i: distance_sq(points[i], points[start], points[end]))
                if distance_sq(points[far], points[start], points[end]) > tolerance**2:
                    keep.add(far)
                    stack += [(start, far), (far, end)]
            return [points[i] for i in sorted(keep)]

        line = [(30 + i * 0.01, -97 + 0.02 * ((i * 7919) % 13 - 6) / 6) for i in range(600)]
        line += [line[-1], line[-1]]  # repeated end points: a zero-length stretch
        for tolerance in (0.001, 0.01, 0.1):
            with self.subTest(tolerance=tolerance):
                self.assertEqual(simplify(line, tolerance), plain(line, tolerance))

    def test_a_given_cumulative_gives_the_same_checkpoints(self):
        points = [north(m) for m in range(0, 101, 5)]
        self.assertEqual(
            sample_checkpoints(points, 25, DEPARTURE, 7000, cumulative=cumulative_mi(points)),
            sample_checkpoints(points, 25, DEPARTURE, 7000),
        )

    def test_simplify(self):
        straight = [north(m) for m in range(101)]
        self.assertEqual(simplify(straight, 0.001), [straight[0], straight[-1]])

        corner = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0), (0.5, 1.0), (1.0, 1.0)]
        self.assertEqual(simplify(corner, 0.001), [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)])

        self.assertEqual(simplify([north(0)], 0.001), [north(0)])

    def test_offset_midpoint_shifts_to_each_side(self):
        points = [north(0), north(50), north(100)]
        left = offset_midpoint(points, 0.15)
        right = offset_midpoint(points, -0.15)
        # Heading north, left is west (lower longitude).
        self.assertLess(left[1], -97.0)
        self.assertGreater(right[1], -97.0)
        self.assertAlmostEqual(left[0], north(50)[0], places=2)
        self.assertAlmostEqual(haversine_mi(north(50), left), 15, delta=0.3)


class SampleCheckpointsTests(TestCase):
    def test_samples_every_interval_and_destination(self):
        points = [north(0), north(60), north(110)]
        checkpoints = sample_checkpoints(points, 25, DEPARTURE, duration_s=110 * 60)

        distances = [round(c.distance_mi) for c in checkpoints]
        self.assertEqual(distances, [0, 25, 50, 75, 100, 110])
        self.assertEqual([c.index for c in checkpoints], list(range(6)))
        self.assertEqual((checkpoints[0].lat, checkpoints[0].lon), points[0])
        self.assertEqual((checkpoints[-1].lat, checkpoints[-1].lon), points[-1])

    def test_checkpoint_position_is_interpolated(self):
        checkpoints = sample_checkpoints([north(0), north(100)], 50, DEPARTURE, duration_s=6000)
        self.assertAlmostEqual(checkpoints[1].lat, north(50)[0], places=3)

    def test_destination_not_duplicated_when_on_interval(self):
        checkpoints = sample_checkpoints([north(0), north(50)], 25, DEPARTURE, duration_s=3000)
        self.assertEqual([round(c.distance_mi) for c in checkpoints], [0, 25, 50])

    def test_route_shorter_than_interval_has_origin_and_destination(self):
        checkpoints = sample_checkpoints([north(0), north(8)], 10, DEPARTURE, duration_s=600)
        self.assertEqual(len(checkpoints), 2)

    def test_eta_is_even_without_provider_times(self):
        checkpoints = sample_checkpoints([north(0), north(100)], 50, DEPARTURE, duration_s=7200)
        self.assertEqual(minutes_after_departure(checkpoints), [0, 60, 120])
        self.assertEqual(checkpoints[0].eta, DEPARTURE)
        self.assertEqual(checkpoints[-1].eta, DEPARTURE + timedelta(hours=2))

    def test_eta_follows_provider_times(self):
        # First 50 miles take 2 h (slow), the last 50 take 1 h (fast).
        points = [north(0), north(50), north(100)]
        checkpoints = sample_checkpoints(
            points, 25, DEPARTURE, duration_s=3 * 3600, point_times=[(1, 2 * 3600)]
        )
        self.assertEqual(minutes_after_departure(checkpoints), [0, 60, 120, 150, 180])

    def test_inconsistent_provider_times_are_ignored(self):
        checkpoints = sample_checkpoints(
            [north(0), north(50), north(100)],
            50,
            DEPARTURE,
            duration_s=3600,
            point_times=[(1, 99_999), (7, 10)],
        )
        self.assertEqual(minutes_after_departure(checkpoints), [0, 30, 60])

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            sample_checkpoints([north(0)], 10, DEPARTURE, duration_s=60)
        with self.assertRaises(ValueError):
            sample_checkpoints([north(0), north(5)], 0, DEPARTURE, duration_s=60)


HOUR = 3600
LONG_ROUTE = [north(0), north(300), north(600)]  # 600 miles in 12 h of driving: 50 mph


class RestsOnTheRouteTests(TestCase):
    def setUp(self):
        self.rests = required_rests(12 * HOUR)  # a break at 8 h, 10 h off at 11 h

    def checkpoints(self, **kwargs):
        return sample_checkpoints(LONG_ROUTE, 100, DEPARTURE, duration_s=12 * HOUR, **kwargs)

    def hours(self, checkpoints):
        return [round((c.eta - DEPARTURE).total_seconds() / HOUR, 2) for c in checkpoints]

    def test_without_rests_the_trip_is_driven_straight_through(self):
        self.assertEqual(self.hours(self.checkpoints()), [0, 2, 4, 6, 8, 10, 12])

    def test_checkpoints_after_a_rest_arrive_later(self):
        # Mile 400 is at 8 h: it is reached before the break. Mile 500 (10 h) and the end (12 h)
        # come after the 30-minute break; the end also after the 10 h rest at 11 h.
        self.assertEqual(self.hours(self.checkpoints(rests=self.rests)), [0, 2, 4, 6, 8, 10.5, 22.5])

    def test_rests_are_placed_where_the_truck_is_when_they_start(self):
        stops = place_rests(LONG_ROUTE, DEPARTURE, 12 * HOUR, self.rests)

        self.assertEqual([stop.kind for stop in stops], [RestKind.BREAK, RestKind.OFF_DUTY])
        self.assertEqual([round(stop.distance_mi) for stop in stops], [400, 550])
        self.assertAlmostEqual(stops[0].lat, north(400)[0], places=2)

    def test_rests_start_and_end_on_the_clock_of_the_trip(self):
        break_stop, rest_stop = place_rests(LONG_ROUTE, DEPARTURE, 12 * HOUR, self.rests)

        self.assertEqual(break_stop.start, DEPARTURE + timedelta(hours=8))
        self.assertEqual(break_stop.end, DEPARTURE + timedelta(hours=8.5))
        self.assertEqual(rest_stop.start, DEPARTURE + timedelta(hours=11.5))  # after the break
        self.assertEqual(rest_stop.end, DEPARTURE + timedelta(hours=21.5))

    def test_a_rest_follows_the_speed_of_the_road(self):
        # The first 300 miles take 8 h (slow), the last 300 take 4 h: the break at 8 h is at mile 300.
        stops = place_rests(
            LONG_ROUTE, DEPARTURE, 12 * HOUR, self.rests[:1], point_times=[(1, 8 * HOUR)]
        )
        self.assertAlmostEqual(stops[0].distance_mi, 300, delta=0.5)

    def test_no_rests_no_stops(self):
        self.assertEqual(place_rests(LONG_ROUTE, DEPARTURE, 12 * HOUR, []), [])
