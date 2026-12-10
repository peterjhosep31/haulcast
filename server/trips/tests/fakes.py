"""In-memory providers for service and API tests: no network, fully predictable."""

from collections.abc import Callable
from datetime import datetime, timedelta

from trips.domain.geo import LatLon
from trips.domain.risk import Weather
from trips.providers.base import HourlyForecast, Place, ProviderRoute
from trips.providers.openmeteo import CELL_DEG, cell_of, floor_hour

MI_PER_DEG_LAT = 69.09

ORIGIN = Place("Origin, TX", 30.0, -97.0)
DESTINATION = Place("Destination, TX", 30.0 + 100 / MI_PER_DEG_LAT, -97.0)


def straight_route(lon: float, duration_s: float, miles: int = 100) -> ProviderRoute:
    """A straight route north along longitude `lon`, one point per mile."""
    points = [(30.0 + m / MI_PER_DEG_LAT, lon) for m in range(miles + 1)]
    return ProviderRoute(points=points, distance_mi=miles, duration_s=duration_s)


# Three parallel routes, a degree of longitude apart so they never share a weather cell.
THREE_ROUTES = [
    straight_route(-97.0, 6500),
    straight_route(-98.0, 6000),
    straight_route(-99.0, 7000),
]


class FakeRouter:
    def __init__(self, routes=None, places=None, errors=None, route_error=None):
        self._routes = list(THREE_ROUTES if routes is None else routes)
        self._places = places or {"Origin": ORIGIN, "Destination": DESTINATION}
        self._errors = errors or {}
        self._route_error = route_error

    def geocode(self, query: str) -> Place:
        if query in self._errors:
            raise self._errors[query]
        return self._places[query]

    def suggest(self, query: str) -> list[Place]:
        if len(query.strip()) < 2:  # like the real provider
            return []
        return [place for place in self._places.values() if place.name.lower().startswith(query.lower())]

    def reverse(self, lat: float, lon: float) -> Place:
        return Place(f"Town near {lat}, {lon}", lat, lon)

    def main_route(self, origin, destination, departure, load_lb):
        if self._route_error:
            raise self._route_error
        return self._routes[0]

    def routes(self, origin, destination, departure, load_lb, count=3):
        if self._route_error:
            raise self._route_error
        return self._routes[:count]


Conditions = Callable[[LatLon, datetime], Weather | None]


def calm(cell: LatLon, when: datetime) -> Weather:
    return Weather(wind_mph=5, rain_in_hr=0, snow_in_hr=0)


class FakeWeather:
    def __init__(self, conditions: Conditions = calm, error=None):
        self._conditions = conditions
        self._error = error
        self.calls: list[tuple[int, datetime, datetime]] = []
        self.cell_degs: list[float] = []

    def hourly(self, cells, start: datetime, end: datetime, cell_deg=CELL_DEG) -> dict[LatLon, HourlyForecast]:
        if self._error:
            raise self._error
        start, end = floor_hour(start), floor_hour(end)
        unique = list(dict.fromkeys(cell_of(lat, lon, cell_deg) for lat, lon in cells))
        self.calls.append((len(unique), start, end))
        self.cell_degs.append(cell_deg)
        hours = int((end - start).total_seconds() // 3600) + 1

        forecasts = {}
        for cell in unique:
            series = [self._conditions(cell, start + timedelta(hours=h)) for h in range(hours)]
            forecasts[cell] = HourlyForecast(
                start=start,
                wind_mph=[w.wind_mph if w else None for w in series],
                rain_in=[w.rain_in_hr if w else None for w in series],
                snow_in=[w.snow_in_hr if w else None for w in series],
                gust_mph=[w.gust_mph if w else None for w in series],
            )
        return forecasts
