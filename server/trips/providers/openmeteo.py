"""Hourly weather from Open-Meteo, by 0.1-degree cells, batched and cached.

Checkpoints and heatmap points are snapped to a 0.1-degree grid (about
7 miles), so nearby points share one forecast and a whole trip needs only a
few requests. The forecast for a cell is cached for 30 minutes.
"""

import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from django.core.cache import cache as default_cache

from trips.domain.geo import LatLon

from .base import HourlyForecast
from .http import get_json

PROVIDER = "Open-Meteo"
CELL_DEG = 0.1
BATCH_SIZE = 100
CACHE_TTL_S = 30 * 60
# Open-Meteo forecasts reach 16 days ahead.
MAX_HOURS = 16 * 24


def cell_of(lat: float, lon: float) -> LatLon:
    """Centre of the 0.1-degree grid cell holding a point."""
    return (round(round(lat / CELL_DEG) * CELL_DEG, 1), round(round(lon / CELL_DEG) * CELL_DEG, 1))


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
        self._cache = cache if cache is not None else default_cache
        self._sleep = sleep

    def hourly(
        self, cells: Iterable[LatLon], start: datetime, end: datetime
    ) -> dict[LatLon, HourlyForecast]:
        """Hourly forecasts from `start` to `end` (both rounded to the hour) for each cell."""
        start = floor_hour(start)
        end = min(floor_hour(end), start + timedelta(hours=MAX_HOURS - 1))
        unique_cells = list(dict.fromkeys(cell_of(lat, lon) for lat, lon in cells))

        forecasts: dict[LatLon, HourlyForecast] = {}
        missing: list[LatLon] = []
        for cell in unique_cells:
            cached = self._cache.get(_cache_key(cell, start))
            if cached is not None and cached.end >= end:
                forecasts[cell] = cached
            else:
                missing.append(cell)

        for batch_start in range(0, len(missing), BATCH_SIZE):
            batch = missing[batch_start : batch_start + BATCH_SIZE]
            for cell, forecast in zip(batch, self._fetch(batch, start, end)):
                forecasts[cell] = forecast
                self._cache.set(_cache_key(cell, start), forecast, CACHE_TTL_S)

        return forecasts

    def _fetch(self, cells: list[LatLon], start: datetime, end: datetime) -> list[HourlyForecast]:
        data = get_json(
            self._client,
            f"{self._base}/forecast",
            {
                "latitude": ",".join(f"{lat:.1f}" for lat, _ in cells),
                "longitude": ",".join(f"{lon:.1f}" for _, lon in cells),
                "hourly": "wind_speed_10m,rain,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "GMT",
                "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
                "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
            },
            provider=PROVIDER,
            sleep=self._sleep,
        )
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
    )


def _cache_key(cell: LatLon, start: datetime) -> str:
    return f"openmeteo:{cell[0]:.1f}:{cell[1]:.1f}:{start:%Y%m%d%H}"
