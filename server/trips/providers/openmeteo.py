"""Hourly weather from Open-Meteo, by grid cells, batched and cached.

Checkpoints and heatmap points are snapped to a 0.1-degree grid (about
7 miles), so nearby points share one forecast and a whole trip needs only a
few requests. Very long trips use a coarser grid (0.2 or 0.3 degrees).

Open-Meteo counts every cell of a request as one call and allows 600 a
minute, so cells are the thing to save: the forecast of a cell is cached for
an hour, and the cache does not depend on the hour it was asked in.
"""

import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import caches

from trips.domain.geo import LatLon

from .base import CELL_DEG, HourlyForecast, ProviderError, WeatherLimitReached
from .http import RETRY_SERVER_ERRORS_ONLY, get_json

PROVIDER = "Open-Meteo"
BATCH_SIZE = 100
CACHE_TTL_S = 60 * 60
# Forecasts are fetched this many hours past the end that was asked for, so a
# request made an hour later is still served from the cache.
CACHE_MARGIN_H = 2
# Open-Meteo forecasts reach 16 days ahead.
MAX_HOURS = 16 * 24


def cell_of(lat: float, lon: float, size: float = CELL_DEG) -> LatLon:
    """Centre of the grid cell holding a point.

    Centres of the 0.2 and 0.3 degree grids are also centres of the 0.1 grid,
    so a centre can always be sent back and recognised as the same cell.
    """
    return (round(round(lat / size) * size, 1), round(round(lon / size) * size, 1))


def floor_hour(when: datetime) -> datetime:
    return when.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


class OpenMeteoClient:
    def __init__(
        self,
        client: httpx.Client | None = None,
        base_url: str = "https://api.open-meteo.com/v1",
        cache: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._client = client or httpx.Client(timeout=20)
        self._base = base_url.rstrip("/")
        self._cache = cache if cache is not None else caches["weather"]
        self._sleep = sleep

    def hourly(
        self,
        cells: Iterable[LatLon],
        start: datetime,
        end: datetime,
        cell_deg: float = CELL_DEG,
    ) -> dict[LatLon, HourlyForecast]:
        """Hourly forecasts from `start` to `end` (both rounded to the hour) for each cell."""
        last_hour = floor_hour(start) + timedelta(hours=MAX_HOURS - 1)
        start = floor_hour(start)
        end = min(floor_hour(end), last_hour)
        fetch_end = min(end + timedelta(hours=CACHE_MARGIN_H), last_hour)
        unique_cells = list(dict.fromkeys(cell_of(lat, lon, cell_deg) for lat, lon in cells))

        forecasts: dict[LatLon, HourlyForecast] = {}
        missing: list[LatLon] = []
        for cell in unique_cells:
            cached = self._cache.get(_cache_key(cell))
            if cached is not None and cached.start <= start and cached.end >= end:
                forecasts[cell] = cached
            else:
                missing.append(cell)

        for batch_start in range(0, len(missing), BATCH_SIZE):
            batch = missing[batch_start : batch_start + BATCH_SIZE]
            for cell, forecast in zip(batch, self._fetch(batch, start, fetch_end)):
                forecasts[cell] = forecast
                self._cache.set(_cache_key(cell), forecast, CACHE_TTL_S)

        return forecasts

    def _fetch(self, cells: list[LatLon], start: datetime, end: datetime) -> list[HourlyForecast]:
        try:
            data = get_json(
                self._client,
                f"{self._base}/forecast",
                {
                    "latitude": ",".join(f"{lat:.1f}" for lat, _ in cells),
                    "longitude": ",".join(f"{lon:.1f}" for _, lon in cells),
                    "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall",
                    "wind_speed_unit": "mph",
                    "precipitation_unit": "inch",
                    "timezone": "GMT",
                    "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
                    "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
                },
                provider=PROVIDER,
                sleep=self._sleep,
                retry_statuses=RETRY_SERVER_ERRORS_ONLY,
            )
        except ProviderError as error:
            if error.status == 429:
                raise WeatherLimitReached(
                    "The weather service has reached its request limit. It renews every minute: "
                    "please try again in a minute.",
                    429,
                ) from None
            raise
        # One location returns an object; several return a list, in request order.
        locations = data if isinstance(data, list) else [data]
        return [_parse_location(location) for location in locations]


def _parse_location(location: dict[str, Any]) -> HourlyForecast:
    hourly = location["hourly"]
    first = datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC)
    return HourlyForecast(
        start=first,
        wind_mph=hourly["wind_speed_10m"],
        rain_in=hourly["rain"],
        snow_in=hourly["snowfall"],
        gust_mph=hourly.get("wind_gusts_10m"),
    )


def _cache_key(cell: LatLon) -> str:
    return f"openmeteo:{cell[0]:.1f}:{cell[1]:.1f}"
