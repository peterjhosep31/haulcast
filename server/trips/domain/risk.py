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
    # The strongest gust of the hour. None when the forecast has none.
    gust_mph: float | None = None


def wind_for_risk(weather: Weather, use_gusts: bool) -> float:
    """The speed the risk table is read with: the wind, or the gust when it is stronger and gusts count.

    The assessment's table speaks of "wind" without saying whether it means the sustained speed or the
    gusts, so the sustained speed is the default and counting gusts is the driver's choice.
    """
    if use_gusts and weather.gust_mph is not None:
        return max(weather.wind_mph, weather.gust_mph)
    return weather.wind_mph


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


#: Breakpoints of the continuous index: (value, index). They sit on the
#: table's thresholds, so index 0.25 / 0.5 / 0.75 / 1 marks Moderate / High /
#: Severe / No Travel and floor(index * 4) equals the risk level.
INDEX_BREAKPOINTS = {
    "wind": ((0.0, 0.0), (25.0, 0.25), (35.0, 0.5), (45.0, 0.75), (55.0, 1.0)),
    "rain": ((0.0, 0.0), (0.10, 0.25), (0.25, 0.5), (0.50, 0.75), (1.00, 1.0)),
    "snow": ((0.0, 0.0), (0.5, 0.25), (1.0, 0.5), (2.0, 0.75), (3.0, 1.0)),
}

# Below the next level's index, with room for rounding to 2 decimals.
_LEVEL_TOP_MARGIN = 0.01


def risk_index(weather: Weather, load_lb: float, use_gusts: bool = False) -> float:
    """A 0-1 index for the heatmap that shows weather building up before it changes level.

    Each condition is interpolated between the table thresholds, then kept
    inside its own risk level's band (so load rules and the table's edge
    cases, like rain of exactly 1.00 in/hr staying Severe, are respected).
    The worst condition wins, and floor(index * 4) always equals the level
    from `assess`.
    """
    wind_mph = wind_for_risk(weather, use_gusts)
    wind_level, _ = classify_wind_with_load(wind_mph, load_lb)
    return max(
        _condition_index(wind_mph, INDEX_BREAKPOINTS["wind"], wind_level),
        _condition_index(weather.rain_in_hr, INDEX_BREAKPOINTS["rain"], classify_rain(weather.rain_in_hr)),
        _condition_index(weather.snow_in_hr, INDEX_BREAKPOINTS["snow"], classify_snow(weather.snow_in_hr)),
    )


def _condition_index(value: float, breakpoints: tuple, level: RiskLevel) -> float:
    if level == RiskLevel.NO_TRAVEL:
        return 1.0
    raw = _interpolate(value, breakpoints)
    band_low = level / 4
    band_top = (level + 1) / 4 - _LEVEL_TOP_MARGIN
    return min(max(raw, band_low), band_top)


def _interpolate(value: float, breakpoints: tuple) -> float:
    if value <= breakpoints[0][0]:
        return breakpoints[0][1]
    for (x0, y0), (x1, y1) in zip(breakpoints, breakpoints[1:]):
        if value <= x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return breakpoints[-1][1]


def assess(weather: Weather, load_lb: float, use_gusts: bool = False) -> RiskAssessment:
    """Risk at one checkpoint: the worst of wind (with load rules), rain and snow."""
    wind, load_rule_applied = classify_wind_with_load(wind_for_risk(weather, use_gusts), load_lb)
    rain = classify_rain(weather.rain_in_hr)
    snow = classify_snow(weather.snow_in_hr)
    return RiskAssessment(
        level=max(wind, rain, snow),
        wind=wind,
        rain=rain,
        snow=snow,
        load_rule_applied=load_rule_applied,
    )
