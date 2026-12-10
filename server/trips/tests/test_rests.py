from unittest import TestCase

from trips.domain.rests import (
    BREAK_S,
    OFF_DUTY_S,
    Rest,
    RestKind,
    elapsed_with_rests,
    required_rests,
    total_rest_s,
)

H = 3600
BREAK, OFF = RestKind.BREAK, RestKind.OFF_DUTY


def schedule(driving_h: float) -> list[tuple[float, RestKind]]:
    return [(rest.driving_s / H, rest.kind) for rest in required_rests(driving_h * H)]


class RequiredRestsTests(TestCase):
    def test_a_short_trip_needs_none(self):
        self.assertEqual(required_rests(0), [])
        self.assertEqual(required_rests(7.9 * H), [])

    def test_exactly_eight_hours_needs_no_break(self):
        self.assertEqual(required_rests(8 * H), [])

    def test_a_break_after_eight_hours(self):
        self.assertEqual(schedule(8.01), [(8, BREAK)])
        self.assertEqual(required_rests(9 * H), [Rest(8 * H, BREAK_S, BREAK)])

    def test_exactly_eleven_hours_needs_the_break_but_not_the_rest(self):
        self.assertEqual(schedule(11), [(8, BREAK)])

    def test_ten_hours_off_after_eleven_hours(self):
        self.assertEqual(schedule(11.01), [(8, BREAK), (11, OFF)])
        self.assertEqual(required_rests(12 * H)[1], Rest(11 * H, OFF_DUTY_S, OFF))

    def test_a_rest_starts_a_new_shift(self):
        # Shift 2 runs from 11 h to 22 h of driving: break at 19 h, rest at 22 h.
        self.assertEqual(schedule(23), [(8, BREAK), (11, OFF), (19, BREAK), (22, OFF)])

    def test_a_cross_country_trip(self):
        rests = required_rests(41.5 * H)  # New York to Los Angeles, a little over 41 h
        self.assertEqual([kind for _, kind in schedule(41.5)], [BREAK, OFF, BREAK, OFF, BREAK, OFF, BREAK])
        self.assertEqual(total_rest_s(rests), 3 * OFF_DUTY_S + 4 * BREAK_S)
        # Exactly 41 h ends when the fourth break is due: it is not needed.
        self.assertEqual(total_rest_s(required_rests(41 * H)), 3 * OFF_DUTY_S + 3 * BREAK_S)

    def test_a_trip_that_ends_when_a_shift_ends_ends_with_no_rest(self):
        self.assertEqual(schedule(22), [(8, BREAK), (11, OFF), (19, BREAK)])


class ElapsedWithRestsTests(TestCase):
    rests = required_rests(12 * H)

    def test_before_the_first_rest_nothing_is_added(self):
        self.assertEqual(elapsed_with_rests(self.rests, 5 * H), 5 * H)

    def test_arriving_where_a_rest_starts_is_before_the_rest(self):
        self.assertEqual(elapsed_with_rests(self.rests, 8 * H), 8 * H)

    def test_each_rest_taken_is_added(self):
        self.assertEqual(elapsed_with_rests(self.rests, 9 * H), 9 * H + BREAK_S)
        self.assertEqual(elapsed_with_rests(self.rests, 12 * H), 12 * H + BREAK_S + OFF_DUTY_S)

    def test_without_rests_the_time_is_unchanged(self):
        self.assertEqual(elapsed_with_rests([], 3.5 * H), 3.5 * H)
