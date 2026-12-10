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
"""

from dataclasses import dataclass, field
from enum import StrEnum
from math import inf

from .checkpoints import Checkpoint
from .risk import RiskAssessment, RiskLevel, Weather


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
    eligible = sorted((s for s in summaries if not s.has_no_travel), key=_rank_key)
    ranking = [s.route_id for s in eligible]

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

    best = eligible[0]
    if len(eligible) == 1:
        if excluded:
            criterion = Criterion.ONLY_SAFE_ROUTE
            reason = "The only route without No Travel conditions."
        else:
            criterion = Criterion.ONLY_ROUTE
            reason = "The only route available."
        return Recommendation(best.route_id, criterion, reason, ranking, excluded)

    criterion, reason = _explain(best, eligible[1])
    return Recommendation(best.route_id, criterion, reason, ranking, excluded)


def _rank_key(summary: RouteSummary) -> tuple[float, float, float, float]:
    # Rounded so float noise in the distances never decides the order.
    average = inf if summary.average_risk is None else round(summary.average_risk, 2)
    return (
        round(summary.severe_mi, 1),
        round(summary.high_mi, 1),
        average,
        summary.duration_s,
    )


def _explain(best: RouteSummary, runner_up: RouteSummary) -> tuple[Criterion, str]:
    b, r = _rank_key(best), _rank_key(runner_up)
    if b[0] != r[0]:
        return Criterion.SEVERE_MILES, (
            f"Fewest Severe miles: {b[0]:.1f} vs {r[0]:.1f} on the next best route."
        )
    if b[1] != r[1]:
        return Criterion.HIGH_MILES, (
            f"Same Severe miles, fewest High miles: {b[1]:.1f} vs {r[1]:.1f} on the next best route."
        )
    if b[2] != r[2]:
        return Criterion.AVERAGE_RISK, (
            f"Same Severe and High miles, lowest average risk: "
            f"{b[2]:.2f} vs {r[2]:.2f} on the next best route."
        )
    if b[3] != r[3]:
        return Criterion.DURATION, (
            f"Same weather risk, shortest travel time: "
            f"{_format_duration(b[3])} vs {_format_duration(r[3])} on the next best route."
        )
    return Criterion.TIE, "All routes tie on every criterion; this is the provider's first choice."


def _format_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"
