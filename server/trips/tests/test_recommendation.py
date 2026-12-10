from datetime import UTC, datetime
from unittest import TestCase

from trips.domain.checkpoints import Checkpoint
from trips.domain.recommendation import (
    AssessedCheckpoint,
    Criterion,
    recommend,
    summarize_route,
)
from trips.domain.risk import RiskAssessment, RiskLevel

L, M, H, S, NT = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
ETA = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)


def route(levels: list[RiskLevel | None], step_mi: float = 10) -> list[AssessedCheckpoint]:
    """Checkpoints every `step_mi` miles with the given levels (None = no forecast)."""
    checkpoints = []
    for index, level in enumerate(levels):
        risk = None if level is None else RiskAssessment(level, level, L, L, False)
        checkpoints.append(
            AssessedCheckpoint(
                checkpoint=Checkpoint(index, index * step_mi, 0.0, 0.0, ETA),
                weather=None,
                risk=risk,
            )
        )
    return checkpoints


def summary(route_id: str, levels: list[RiskLevel | None], duration_s: float = 3600):
    return summarize_route(route_id, route(levels), duration_s)


class SummarizeRouteTests(TestCase):
    def test_each_stretch_takes_the_worse_end(self):
        result = summary("A", [L, S, L, L])
        # Stretches: L-S -> S, S-L -> S, L-L -> L.
        self.assertEqual(result.severe_mi, 20)
        self.assertEqual(result.miles_by_level[L], 10)
        self.assertEqual(result.distance_mi, 30)

    def test_average_risk_is_weighted_by_miles(self):
        result = summary("A", [L, H, H, L, L])
        # Stretches: H, H, H, L -> (2 * 30 + 0 * 10) / 40.
        self.assertAlmostEqual(result.average_risk, 1.5)

    def test_unknown_forecast_is_counted_apart(self):
        result = summary("A", [M, None, None, M])
        self.assertEqual(result.unknown_mi, 10)
        self.assertEqual(result.miles_by_level[M], 20)
        self.assertEqual(result.average_risk, 1.0)

    def test_no_forecast_at_all(self):
        result = summary("A", [None, None])
        self.assertIsNone(result.average_risk)
        self.assertIsNone(result.max_level)

    def test_no_travel_is_flagged(self):
        self.assertTrue(summary("A", [L, NT, L]).has_no_travel)
        self.assertFalse(summary("A", [L, S, L]).has_no_travel)


class RecommendTests(TestCase):
    def test_fewest_severe_miles_wins_first(self):
        result = recommend([
            summary("A", [S, L, L], duration_s=1000),
            summary("B", [H, H, H], duration_s=9000),
        ])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.criterion, Criterion.SEVERE_MILES)
        self.assertIn("0.0 vs 10.0", result.reason)

    def test_fewest_high_miles_breaks_severe_tie(self):
        result = recommend([
            summary("A", [H, H, L]),
            summary("B", [H, L, L, L]),
        ])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.criterion, Criterion.HIGH_MILES)

    def test_lowest_average_risk_breaks_high_tie(self):
        result = recommend([
            summary("A", [M, M, M]),
            summary("B", [L, L, L]),
        ])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.criterion, Criterion.AVERAGE_RISK)

    def test_shortest_time_breaks_risk_tie(self):
        result = recommend([
            summary("A", [L, L], duration_s=7200),
            summary("B", [L, L], duration_s=5400),
        ])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.criterion, Criterion.DURATION)
        self.assertIn("1 h 30 min vs 2 h 00 min", result.reason)

    def test_no_travel_routes_are_excluded(self):
        result = recommend([
            summary("A", [L, NT, L], duration_s=100),
            summary("B", [S, S, S], duration_s=9000),
            summary("C", [S, S, S, S], duration_s=9000),
        ])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.excluded, ["A"])
        self.assertEqual(result.ranking, ["B", "C"])

    def test_only_safe_route(self):
        result = recommend([summary("A", [NT, L]), summary("B", [S, S])])
        self.assertEqual(result.route_id, "B")
        self.assertEqual(result.criterion, Criterion.ONLY_SAFE_ROUTE)

    def test_no_safe_route_means_do_not_travel(self):
        result = recommend([summary("A", [NT, L]), summary("B", [L, NT])])
        self.assertIsNone(result.route_id)
        self.assertEqual(result.criterion, Criterion.NO_SAFE_ROUTE)
        self.assertEqual(result.excluded, ["A", "B"])
        self.assertIn("Do not travel", result.reason)

    def test_single_route(self):
        result = recommend([summary("A", [L, L])])
        self.assertEqual(result.route_id, "A")
        self.assertEqual(result.criterion, Criterion.ONLY_ROUTE)

    def test_full_tie_keeps_provider_order(self):
        result = recommend([summary("A", [L, L]), summary("B", [L, L])])
        self.assertEqual(result.route_id, "A")
        self.assertEqual(result.criterion, Criterion.TIE)

    def test_float_noise_does_not_decide(self):
        a = summarize_route("A", route([S, L], step_mi=10.00001), 9000)
        b = summarize_route("B", route([S, L], step_mi=10.0), 1000)
        self.assertEqual(recommend([a, b]).criterion, Criterion.DURATION)


class AverageRiskToleranceTests(TestCase):
    def test_a_hundredth_of_risk_does_not_beat_hours_of_driving(self):
        # Seattle -> Missoula: 0.09 vs 0.10 average risk, 7.3 h vs 10.6 h.
        fast = summarize_route("A", route([L] * 90 + [M] * 10, step_mi=5), 7.3 * 3600)
        slow = summarize_route("C", route([L] * 91 + [M] * 9, step_mi=5), 10.6 * 3600)
        self.assertLess(slow.average_risk, fast.average_risk)
        result = recommend([slow, fast])
        self.assertEqual(result.route_id, "A")
        self.assertEqual(result.criterion, Criterion.DURATION)
        self.assertEqual(result.ranking, ["A", "C"])

    def test_a_difference_over_the_margin_still_decides(self):
        careful = summary("A", [L, L, L, L], duration_s=36000)
        risky = summary("B", [M, M, M, L], duration_s=3600)  # average 0.67
        result = recommend([risky, careful])
        self.assertEqual(result.route_id, "A")
        self.assertEqual(result.criterion, Criterion.AVERAGE_RISK)

    def test_the_margin_is_inclusive(self):
        a = summarize_route("A", route([L] * 20 + [M], step_mi=1), 7200)  # 0.05
        b = summarize_route("B", route([L] * 21, step_mi=1), 3600)
        self.assertAlmostEqual(a.average_risk, 0.05)
        self.assertEqual(recommend([a, b]).route_id, "B")

    def test_severe_and_high_miles_ignore_the_margin(self):
        careful = summary("A", [L, L, L, L], duration_s=36000)
        high = summary("B", [L, H, L, L], duration_s=3600)  # a little High, much faster
        self.assertEqual(recommend([high, careful]).route_id, "A")
        self.assertEqual(recommend([high, careful]).criterion, Criterion.HIGH_MILES)

    def test_a_route_without_forecast_loses_to_one_with_it(self):
        unknown = summary("A", [None, None], duration_s=3600)
        known = summary("B", [L, L], duration_s=9000)
        self.assertEqual(recommend([unknown, known]).route_id, "B")

    def test_ranking_follows_the_same_rules(self):
        a = summary("A", [L, S, L], duration_s=100)
        b = summary("B", [L, L, L], duration_s=9000)
        c = summary("C", [L, L, L], duration_s=5000)
        self.assertEqual(recommend([a, b, c]).ranking, ["C", "B", "A"])


class ReasonTests(TestCase):
    def test_it_names_the_route_it_beat(self):
        result = recommend([summary("A", [S, L]), summary("B", [L, L])])
        self.assertIn("on route A, the next best", result.reason)

    def test_it_says_what_the_safer_route_costs(self):
        fast = summary("A", [L, H, L], duration_s=7200)
        safe = summary("B", [L, L, L], duration_s=14400)
        result = recommend([fast, safe])
        self.assertEqual(result.route_id, "B")
        self.assertTrue(result.reason.endswith("It takes 2 h 00 min longer than route A, the fastest."))

    def test_it_says_nothing_about_cost_when_the_route_is_the_fastest(self):
        result = recommend([summary("A", [L, L], duration_s=3600), summary("B", [L, L], duration_s=7200)])
        self.assertNotIn("longer", result.reason)

    def test_a_cost_under_a_minute_is_not_mentioned(self):
        result = recommend([summary("A", [L, H], duration_s=3600), summary("B", [L, L], duration_s=3630)])
        self.assertNotIn("longer", result.reason)
