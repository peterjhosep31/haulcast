"""The rests a truck driver must take, from the driving time of a trip.

The US federal rules for property-carrying drivers (49 CFR 395.3), simplified:

  * a 30-minute break once 8 hours have been driven without one;
  * 10 hours off duty after 11 hours of driving.

The driver is assumed to leave rested, and a 10-hour rest starts a new shift.
Not modelled: the 14-hour duty window, the 60/70-hour weekly limit, loading
time and fuel stops. A break takes the 14-hour window less than an hour, so
the two rules above are the ones that decide the schedule.
"""

from dataclasses import dataclass
from enum import StrEnum

BREAK_AFTER_S = 8 * 3600
BREAK_S = 30 * 60
DRIVING_LIMIT_S = 11 * 3600
OFF_DUTY_S = 10 * 3600


class RestKind(StrEnum):
    BREAK = "break"
    OFF_DUTY = "off_duty"


@dataclass(frozen=True)
class Rest:
    driving_s: float  # driving done when the rest begins
    duration_s: float
    kind: RestKind


def required_rests(driving_s: float) -> list[Rest]:
    """The rests of a trip with `driving_s` seconds at the wheel, in order.

    A rest is only listed when there is driving left after it: a trip that
    ends exactly when a break or a rest is due needs neither.
    """
    rests: list[Rest] = []
    shift_start = 0.0
    while True:
        break_at = shift_start + BREAK_AFTER_S
        off_duty_at = shift_start + DRIVING_LIMIT_S
        if driving_s <= break_at:
            return rests
        rests.append(Rest(break_at, BREAK_S, RestKind.BREAK))
        if driving_s <= off_duty_at:
            return rests
        rests.append(Rest(off_duty_at, OFF_DUTY_S, RestKind.OFF_DUTY))
        shift_start = off_duty_at


def total_rest_s(rests: list[Rest]) -> float:
    return sum(rest.duration_s for rest in rests)


def elapsed_with_rests(rests: list[Rest], driving_s: float) -> float:
    """Seconds since departure when `driving_s` of driving is done: the rests already taken are added."""
    return driving_s + sum(rest.duration_s for rest in rests if rest.driving_s < driving_s)
