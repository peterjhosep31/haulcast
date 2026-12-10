"""Small geometry helpers for route polylines, in miles."""

from bisect import bisect_right
from math import asin, cos, floor, hypot, radians, sin, sqrt

LatLon = tuple[float, float]

EARTH_RADIUS_MI = 3958.7613


def haversine_mi(a: LatLon, b: LatLon) -> float:
    """Great-circle distance between two (lat, lon) points, in miles."""
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(h))


def cumulative_mi(points: list[LatLon]) -> list[float]:
    """Distance from the first point to each point along the polyline."""
    distances = [0.0]
    for previous, current in zip(points, points[1:]):
        distances.append(distances[-1] + haversine_mi(previous, current))
    return distances


def lerp_point(a: LatLon, b: LatLon, t: float) -> LatLon:
    """Point at fraction t between a and b.

    Linear in lat/lon, which is accurate enough between consecutive polyline
    vertices (a few hundred metres apart).
    """
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def point_at_distance(points: list[LatLon], cumulative: list[float], distance: float) -> LatLon:
    """Point `distance` miles along the polyline, given its cumulative distances."""
    if distance <= 0:
        return points[0]
    if distance >= cumulative[-1]:
        return points[-1]
    i = bisect_right(cumulative, distance)
    start, end = cumulative[i - 1], cumulative[i]
    t = (distance - start) / (end - start) if end > start else 0.0
    return lerp_point(points[i - 1], points[i], t)


def simplify(points: list[LatLon], tolerance_deg: float) -> list[LatLon]:
    """Douglas-Peucker simplification, keeping both ends.

    Only for drawing: risk and ETAs are always computed on the full polyline.
    Iterative, so a 10,000-point route cannot hit the recursion limit.
    Distances are measured in degrees, which is fine at map-drawing tolerances.
    """
    if len(points) <= 2:
        return list(points)

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    tolerance_sq = tolerance_deg * tolerance_deg
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        # The distance from each point to the segment start-end, written out in
        # the loop: a 3,000-mile route runs it a million times, and a function
        # call per point made this the slowest step of planning a trip.
        ax, ay = points[start]
        dx, dy = points[end][0] - ax, points[end][1] - ay
        length_sq = dx * dx + dy * dy
        farthest, farthest_sq = start, -1.0
        for i in range(start + 1, end):
            px, py = points[i][0] - ax, points[i][1] - ay
            if length_sq:
                t = (px * dx + py * dy) / length_sq
                if t > 0:
                    if t > 1:
                        t = 1.0
                    px -= t * dx
                    py -= t * dy
            distance_sq = px * px + py * py
            if distance_sq > farthest_sq:
                farthest, farthest_sq = i, distance_sq
        if farthest_sq > tolerance_sq:
            keep[farthest] = True
            stack.append((start, farthest))
            stack.append((farthest, end))
    return [point for point, kept in zip(points, keep) if kept]


def offset_midpoint(points: list[LatLon], fraction: float) -> LatLon:
    """A point beside the middle of the route, to force a different route through it.

    It is shifted perpendicular to the origin-destination line by `fraction`
    of that line's length: positive to the left, negative to the right.
    Uses a local flat projection, fine for the few hundred miles involved.
    """
    cumulative = cumulative_mi(points)
    mid_lat, mid_lon = point_at_distance(points, cumulative, cumulative[-1] / 2)

    (lat1, lon1), (lat2, lon2) = points[0], points[-1]
    k = cos(radians((lat1 + lat2) / 2))
    dx, dy = (lon2 - lon1) * k, lat2 - lat1
    length = hypot(dx, dy)
    if length == 0:
        return (mid_lat, mid_lon)

    shift = fraction * length
    normal_x, normal_y = -dy / length, dx / length
    return (mid_lat + normal_y * shift, mid_lon + normal_x * shift / k)


def backtrack_mi(points: list[LatLon], cell_deg: float = 0.01, min_gap_mi: float = 5.0) -> float:
    """Miles of the route that go back over ground it already covered.

    A route forced through a point off the road network goes to the nearest
    road, along it to the dead end and back: out and back over the same
    miles. Crossing a road once, or a few hairpins, covers little ground twice;
    an excursion covers it all.

    The ground is cut into cells of about 0.7 mi. A segment counts when its
    cell was already visited at least `min_gap_mi` earlier along the route.
    """
    cumulative = cumulative_mi(points)
    first_visit: dict[tuple[int, int], float] = {}
    repeated = 0.0
    for index, (lat, lon) in enumerate(points):
        cell = (floor(lat / cell_deg), floor(lon / cell_deg))
        earlier = first_visit.get(cell)
        if earlier is None:
            first_visit[cell] = cumulative[index]
        elif index > 0 and cumulative[index] - earlier >= min_gap_mi:
            repeated += cumulative[index] - cumulative[index - 1]
    return repeated


def shared_fraction(route: list[LatLon], other: list[LatLon], cell_deg: float = 0.01) -> float:
    """The share of `route`'s length that runs over the same ground as `other`, from 0 to 1.

    A point of `route` is on the same ground when `other` has a point in its cell
    of about 0.7 mi or in one next to it, so within about a mile. Two routes on
    the same road (or on the two carriageways of a highway, even when the road
    runs along the edge of a cell) share it; roads several miles apart do not.
    """
    cumulative = cumulative_mi(route)
    if cumulative[-1] == 0:
        return 0.0
    covered = {(floor(lat / cell_deg), floor(lon / cell_deg)) for lat, lon in other}
    shared = 0.0
    for index in range(1, len(route)):
        lat, lon = route[index]
        row, column = floor(lat / cell_deg), floor(lon / cell_deg)
        if any((row + dr, column + dc) in covered for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
            shared += cumulative[index] - cumulative[index - 1]
    return shared / cumulative[-1]
