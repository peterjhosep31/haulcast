"""Weather risk classification for a single checkpoint.

Thresholds come from the assessment's risk table. Each level is defined by
its lower bound, so a value on a shared boundary (e.g. 0.25 in/hr of rain,
listed under both Moderate and High) goes to the higher level. The exception
is the No Travel column for rain and snow, which is strictly greater than
(>1.00, >3.0), so 1.00 and 3.0 stay Severe.
"""

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True)
class Weather:
    """Forecast at one place and hour, in the units of the risk table."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_rule_applied: bool


# Load rules: (min wind mph, max wind mph exclusive, load above lb, resulting level).
LOAD_RULES = (
    (45.0, 55.0, 30_000, RiskLevel.NO_TRAVEL),
    (35.0, 45.0, 40_000, RiskLevel.SEVERE),
)


def classify_wind(mph: float) -> RiskLevel:
    if mph >= 55:
        return RiskLevel.NO_TRAVEL
    if mph >= 45:
        return RiskLevel.SEVERE
    if mph >= 35:
        return RiskLevel.HIGH
    if mph >= 25:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_rain(in_hr: float) -> RiskLevel:
    if in_hr > 1.00:
        return RiskLevel.NO_TRAVEL
    if in_hr >= 0.50:
        return RiskLevel.SEVERE
    if in_hr >= 0.25:
        return RiskLevel.HIGH
    if in_hr >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow(in_hr: float) -> RiskLevel:
    if in_hr > 3.0:
        return RiskLevel.NO_TRAVEL
    if in_hr >= 2.0:
        return RiskLevel.SEVERE
    if in_hr >= 1.0:
        return RiskLevel.HIGH
    if in_hr >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_wind_with_load(mph: float, load_lb: float) -> tuple[RiskLevel, bool]:
    """Wind level after the load rules. Returns the level and whether a rule raised it.

    The load rules only ever raise the level: wind of 55 mph or more is
    already No Travel for any load.
    """
    level = classify_wind(mph)
    for min_mph, max_mph, load_above_lb, rule_level in LOAD_RULES:
        if min_mph <= mph < max_mph and load_lb > load_above_lb and rule_level > level:
            return rule_level, True
    return level, False


def assess(weather: Weather, load_lb: float) -> RiskAssessment:
    """Risk at one checkpoint: the worst of wind (with load rules), rain and snow."""
    wind, load_rule_applied = classify_wind_with_load(weather.wind_mph, load_lb)
    rain = classify_rain(weather.rain_in_hr)
    snow = classify_snow(weather.snow_in_hr)
    return RiskAssessment(
        level=max(wind, rain, snow),
        wind=wind,
        rain=rain,
        snow=snow,
        load_rule_applied=load_rule_applied,
    )
