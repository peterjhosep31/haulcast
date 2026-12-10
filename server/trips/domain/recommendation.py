"""Route summaries and the choice of the safest route.

How miles are counted: each stretch between two consecutive checkpoints
takes the worse known level of its two ends, so a hazard is never diluted
by the calm checkpoint next to it. Stretches with no forecast at either end
are counted separately as unknown miles.

Preference order (from the assessment):
  1. fewest Severe miles
  2. fewest High miles
  3. lowest average risk
  4. shortest travel time
Routes that cross any No Travel checkpoint are excluded first.

Average risk only counts when routes differ by more than AVERAGE_RISK_TOLERANCE
(0.05 of the 0-4 scale, the same margin the client uses to compare routes):
below that the routes tie on risk and the faster one wins. Without a margin an
average of 0.09 against 0.10 would send the truck 3 hours out of its way.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from math import inf

from .checkpoints import Checkpoint
from .risk import RiskAssessment, RiskLevel, Weather


AVERAGE_RISK_TOLERANCE = 0.05
_EPSILON = 1e-9


@dataclass(frozen=True)
class AssessedCheckpoint:
    checkpoint: Checkpoint
    weather: Weather | None
    risk: RiskAssessment | None

    @property
    def level(self) -> RiskLevel | None:
        return self.risk.level if self.risk else None


@dataclass(frozen=True)
class RouteSummary:
    route_id: str
    distance_mi: float
    duration_s: float
    miles_by_level: dict[RiskLevel, float]
    unknown_mi: float
    average_risk: float | None
    max_level: RiskLevel | None
    has_no_travel: bool

    @property
    def severe_mi(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_mi(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]


class Criterion(StrEnum):
    SEVERE_MILES = "severe_miles"
    HIGH_MILES = "high_miles"
    AVERAGE_RISK = "average_risk"
    DURATION = "duration"
    TIE = "tie"
    ONLY_ROUTE = "only_route"
    ONLY_SAFE_ROUTE = "only_safe_route"
    NO_SAFE_ROUTE = "no_safe_route"


@dataclass(frozen=True)
class Recommendation:
    route_id: str | None
    criterion: Criterion
    reason: str
    ranking: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)


def summarize_route(
    route_id: str, checkpoints: list[AssessedCheckpoint], duration_s: float
) -> RouteSummary:
    if not checkpoints:
        raise ValueError("A route summary needs at least one checkpoint.")

    miles_by_level = {level: 0.0 for level in RiskLevel}
    unknown_mi = 0.0
    known_mi = 0.0
    weighted = 0.0

    for start, end in zip(checkpoints, checkpoints[1:]):
        length = end.checkpoint.distance_mi - start.checkpoint.distance_mi
        known = [level for level in (start.level, end.level) if level is not None]
        if not known:
            unknown_mi += length
            continue
        level = max(known)
        miles_by_level[level] += length
        known_mi += length
        weighted += level * length

    levels = [c.level for c in checkpoints if c.level is not None]
    if known_mi > 0:
        average_risk = weighted / known_mi
    elif levels:
        average_risk = float(max(levels))
    else:
        average_risk = None

    return RouteSummary(
        route_id=route_id,
        distance_mi=checkpoints[-1].checkpoint.distance_mi,
        duration_s=duration_s,
        miles_by_level=miles_by_level,
        unknown_mi=unknown_mi,
        average_risk=average_risk,
        max_level=max(levels) if levels else None,
        has_no_travel=RiskLevel.NO_TRAVEL in levels,
    )


def recommend(summaries: list[RouteSummary]) -> Recommendation:
    excluded = [s.route_id for s in summaries if s.has_no_travel]
    eligible = [s for s in summaries if not s.has_no_travel]
    ranking = _ranking(eligible)

    if not eligible:
        return Recommendation(
            route_id=None,
            criterion=Criterion.NO_SAFE_ROUTE,
            reason=(
                "Every route crosses No Travel conditions. "
                "Do not travel on this schedule; try a later departure."
            ),
            excluded=excluded,
        )

    by_id = {s.route_id: s for s in eligible}
    best = by_id[ranking[0]]
    if len(eligible) == 1:
        if excluded:
            criterion = Criterion.ONLY_SAFE_ROUTE
            reason = "The only route without No Travel conditions."
        else:
            criterion = Criterion.ONLY_ROUTE
            reason = "The only route available."
        return Recommendation(best.route_id, criterion, reason, ranking, excluded)

    criterion, reason = _explain(best, by_id[ranking[1]])
    cost = _cost_of_choosing(best, eligible)
    return Recommendation(best.route_id, criterion, f"{reason} {cost}" if cost else reason, ranking, excluded)


def _ranking(routes: list[RouteSummary]) -> list[str]:
    """Route ids, best first: the winner of the routes left, again and again."""
    left = list(routes)
    order = []
    while left:
        winner = _winner(left)
        order.append(winner.route_id)
        left.remove(winner)
    return order


def _winner(routes: list[RouteSummary]) -> RouteSummary:
    """
    Narrow the routes down one criterion at a time. Severe and High miles are
    compared exactly (rounded so float noise never decides); average risk only
    separates routes that differ by more than AVERAGE_RISK_TOLERANCE, so a
    hundredth of risk never costs hours of driving. The first of the routes
    that still tie wins, which keeps the provider's order.
    """
    left = _lowest(routes, lambda s: round(s.severe_mi, 1))
    left = _lowest(left, lambda s: round(s.high_mi, 1))
    lowest = min(_average(s) for s in left)
    left = [s for s in left if _average(s) <= lowest + AVERAGE_RISK_TOLERANCE + _EPSILON]
    return min(left, key=lambda s: round(s.duration_s))


def _lowest(routes: list[RouteSummary], key) -> list[RouteSummary]:
    lowest = min(key(s) for s in routes)
    return [s for s in routes if key(s) == lowest]


def _average(summary: RouteSummary) -> float:
    return inf if summary.average_risk is None else round(summary.average_risk, 2)


def _explain(best: RouteSummary, runner_up: RouteSummary) -> tuple[Criterion, str]:
    other = f"on route {runner_up.route_id}, the next best"
    b_severe, r_severe = round(best.severe_mi, 1), round(runner_up.severe_mi, 1)
    b_high, r_high = round(best.high_mi, 1), round(runner_up.high_mi, 1)
    b_avg, r_avg = _average(best), _average(runner_up)
    if b_severe != r_severe:
        return Criterion.SEVERE_MILES, f"Fewest Severe miles: {b_severe:.1f} vs {r_severe:.1f} {other}."
    if b_high != r_high:
        return Criterion.HIGH_MILES, (
            f"Same Severe miles, fewest High miles: {b_high:.1f} vs {r_high:.1f} {other}."
        )
    if abs(b_avg - r_avg) > AVERAGE_RISK_TOLERANCE + _EPSILON:
        return Criterion.AVERAGE_RISK, (
            f"Same Severe and High miles, lowest average risk: {b_avg:.2f} vs {r_avg:.2f} {other}."
        )
    if round(best.duration_s) != round(runner_up.duration_s):
        return Criterion.DURATION, (
            f"Similar weather risk (average risk within {AVERAGE_RISK_TOLERANCE}), shortest travel time: "
            f"{_format_duration(best.duration_s)} vs {_format_duration(runner_up.duration_s)} {other}."
        )
    return Criterion.TIE, "All routes tie on every criterion; this is the provider's first choice."


def _cost_of_choosing(best: RouteSummary, routes: list[RouteSummary]) -> str:
    """What the recommended route costs in time, when another route is faster."""
    fastest = min(routes, key=lambda s: s.duration_s)
    extra = best.duration_s - fastest.duration_s
    if extra < 60:
        return ""
    return f"It takes {_format_duration(extra)} longer than route {fastest.route_id}, the fastest."


def _format_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"
