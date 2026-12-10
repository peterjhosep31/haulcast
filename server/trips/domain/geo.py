"""Small geometry helpers for route polylines, in miles."""

from math import asin, cos, radians, sin, sqrt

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
