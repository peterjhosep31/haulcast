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
