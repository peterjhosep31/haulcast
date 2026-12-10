"""Checkpoints every N miles along a route, each with its estimated arrival time."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import LatLon, cumulative_mi, point_at_distance

# A final sample closer than this to the destination is dropped,
# so the destination is not listed twice.
MIN_GAP_MI = 0.1


@dataclass(frozen=True)
class Checkpoint:
    index: int
    distance_mi: float
    lat: float
    lon: float
    eta: datetime


def sample_checkpoints(
    points: list[LatLon],
    interval_mi: float,
    departure: datetime,
    duration_s: float,
    point_times: list[tuple[int, float]] | None = None,
    cumulative: list[float] | None = None,
) -> list[Checkpoint]:
    """Sample a route every `interval_mi` miles, including the origin and destination.

    `point_times` are (polyline point index, seconds since departure) pairs
    from the routing provider. They let the ETA follow the real speed of each
    stretch (slow in cities, fast on interstates). Without them, the ETA is
    spread evenly over `duration_s`.

    `cumulative` is `cumulative_mi(points)`, for a caller that samples the same
    route more than once and does not want to measure it every time.
    """
    if len(points) < 2:
        raise ValueError("A route needs at least two points.")
    if interval_mi <= 0:
        raise ValueError("The sampling interval must be positive.")

    if cumulative is None:
        cumulative = cumulative_mi(points)
    total_mi = cumulative[-1]
    profile = _time_profile(cumulative, duration_s, point_times or [])

    targets = [0.0]
    next_target = interval_mi
    while next_target < total_mi - MIN_GAP_MI:
        targets.append(next_target)
        next_target += interval_mi
    if total_mi > 0:
        targets.append(total_mi)

    checkpoints = []
    for index, distance in enumerate(targets):
        lat, lon = point_at_distance(points, cumulative, distance)
        elapsed_s = _interpolate(profile, distance)
        checkpoints.append(
            Checkpoint(
                index=index,
                distance_mi=distance,
                lat=lat,
                lon=lon,
                eta=departure + timedelta(seconds=elapsed_s),
            )
        )
    return checkpoints


def _time_profile(
    cumulative: list[float],
    duration_s: float,
    point_times: list[tuple[int, float]],
) -> list[tuple[float, float]]:
    """(miles, seconds) pairs from the start to the end, never going backwards."""
    total_mi = cumulative[-1]
    profile = [(0.0, 0.0)]
    for point_index, elapsed_s in sorted(point_times):
        if not 0 < point_index < len(cumulative) - 1:
            continue
        distance = cumulative[point_index]
        last_distance, last_elapsed = profile[-1]
        if distance > last_distance and last_elapsed <= elapsed_s <= duration_s:
            profile.append((distance, elapsed_s))
    profile.append((total_mi, duration_s))
    return profile


def _interpolate(profile: list[tuple[float, float]], distance: float) -> float:
    distances = [d for d, _ in profile]
    if distance <= 0:
        return 0.0
    if distance >= distances[-1]:
        return profile[-1][1]
    i = bisect_right(distances, distance)
    (d0, s0), (d1, s1) = profile[i - 1], profile[i]
    if d1 <= d0:
        return s1
    return s0 + (s1 - s0) * (distance - d0) / (d1 - d0)
