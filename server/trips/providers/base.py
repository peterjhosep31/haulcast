"""Types shared by the third-party providers, independent of any one API."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from trips.domain.geo import LatLon
from trips.domain.risk import Weather


# The weather grid's finest cell, in degrees (about 7 miles).
CELL_DEG = 0.1


class ProviderError(Exception):
    """A provider failed. The message is safe to show to the user: it never contains URLs or keys."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.message = message
        self.status = status


class WeatherLimitReached(ProviderError):
    """The weather service's request quota is used up. It renews every minute."""


class PlaceNotFound(ProviderError):
    pass


class NoRouteFound(ProviderError):
    pass


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float

    @property
    def latlon(self) -> LatLon:
        return (self.lat, self.lon)


@dataclass(frozen=True)
class ProviderRoute:
    points: list[LatLon]
    distance_mi: float
    duration_s: float
    # (polyline point index, seconds since departure), for ETAs that follow real speeds.
    point_times: list[tuple[int, float]] = field(default_factory=list)
    # True when the route was generated through a detour point, not offered by the provider.
    forced: bool = False


@dataclass(frozen=True)
class HourlyForecast:
    """Hourly series for one place, starting at `start` (UTC, on the hour)."""

    start: datetime
    wind_mph: list[float | None]
    rain_in: list[float | None]
    snow_in: list[float | None]
    # Gusts, hour by hour, when the provider gives them.
    gust_mph: list[float | None] | None = None

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    @property
    def end(self) -> datetime:
        return self.start + timedelta(hours=self.hours - 1)

    def weather_at(self, when: datetime) -> Weather | None:
        """Forecast for the hour nearest to `when`, or None outside the series.

        Rain and snowfall are totals over the preceding hour, so they read
        directly as inches per hour.
        """
        index = round((when - self.start).total_seconds() / 3600)
        return self.weather_at_index(index)

    def weather_at_index(self, index: int) -> Weather | None:
        if not 0 <= index < self.hours:
            return None
        wind, rain, snow = self.wind_mph[index], self.rain_in[index], self.snow_in[index]
        if wind is None or rain is None or snow is None:
            return None
        gust = self.gust_mph[index] if self.gust_mph is not None and index < len(self.gust_mph) else None
        return Weather(wind_mph=wind, rain_in_hr=rain, snow_in_hr=snow, gust_mph=gust)


class Router(Protocol):
    def geocode(self, query: str) -> Place: ...

    def suggest(self, query: str) -> list[Place]: ...

    def reverse(self, lat: float, lon: float) -> Place: ...

    def main_route(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float
    ) -> ProviderRoute: ...

    def routes(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float, count: int = 3
    ) -> list[ProviderRoute]: ...


class WeatherSource(Protocol):
    def hourly(
        self, cells: list[LatLon], start: datetime, end: datetime, cell_deg: float = CELL_DEG
    ) -> dict[LatLon, HourlyForecast]: ...
