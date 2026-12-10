"""Plans a trip end to end: providers -> domain logic -> a TripPlan for the API.

Steps:
  1. Geocode origin and destination (in parallel).
  2. Ask the router for up to 3 truck routes.
  3. Sample checkpoints on each route's full geometry, with ETAs.
  4. Sample the corridor every 10 miles for the heatmap.
  5. Fetch hourly weather once for every checkpoint and heatmap cell.
  6. Assess each checkpoint at its ETA, summarise routes, recommend one.
  7. Build the 0-48 h heatmap and simplify the geometry for drawing.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Protocol

from django.conf import settings

from .domain.checkpoints import sample_checkpoints
from .domain.geo import LatLon, haversine_mi, simplify
from .domain.recommendation import (
    AssessedCheckpoint,
    Recommendation,
    RouteSummary,
    recommend,
    summarize_route,
)
from .domain.risk import assess, risk_index
from .providers.base import (
    HourlyForecast,
    NoRouteFound,
    Place,
    PlaceNotFound,
    ProviderError,
    ProviderRoute,
)
from .providers.openmeteo import OpenMeteoClient, cell_of, floor_hour
from .providers.tomtom import TomTomClient

logger = logging.getLogger(__name__)

ROUTE_IDS = "ABC"
HEATMAP_HOURS = 49  # hour 0 (now) to hour 48
HEATMAP_SAMPLE_MI = 10
GEOMETRY_TOLERANCE_DEG = 0.001  # ~100 m: invisible at route zoom, ~95% fewer points
SAME_PLACE_MI = 1.0


class Router(Protocol):
    def geocode(self, query: str) -> Place: ...

    def routes(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float, count: int = 3
    ) -> list[ProviderRoute]: ...


class WeatherSource(Protocol):
    def hourly(
        self, cells: list[LatLon], start: datetime, end: datetime
    ) -> dict[LatLon, HourlyForecast]: ...


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: datetime
    load_lb: float
    interval_mi: int


class TripError(Exception):
    """A trip cannot be planned. `message` is safe to show to the user."""

    def __init__(self, code: str, message: str, status: int, field: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.field = field


@dataclass(frozen=True)
class PlannedRoute:
    id: str
    forced: bool
    distance_mi: float
    duration_s: float
    arrival: datetime
    geometry: list[LatLon]  # simplified, for drawing only
    checkpoints: list[AssessedCheckpoint]
    summary: RouteSummary


@dataclass(frozen=True)
class HeatmapCell:
    lat: float
    lon: float
    index: list[float | None]  # one value per hour from `TripPlan.heatmap_start`


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    origin: Place
    destination: Place
    routes: list[PlannedRoute]
    recommendation: Recommendation
    heatmap_start: datetime
    heatmap_cells: list[HeatmapCell]
    timings_ms: dict[str, float] = field(default_factory=dict)


@lru_cache(maxsize=1)
def default_providers() -> tuple[Router, WeatherSource]:
    """One pair of clients per process, so HTTP connections are reused."""
    return (
        TomTomClient(settings.TOMTOM_API_KEY, base_url=settings.TOMTOM_BASE_URL),
        OpenMeteoClient(base_url=settings.OPEN_METEO_BASE_URL),
    )


def plan_trip(request: TripRequest, router: Router, weather: WeatherSource, now: datetime) -> TripPlan:
    timer = _Timer()

    with timer("geocode"):
        origin, destination = _geocode_both(router, request.origin, request.destination)
    if haversine_mi(origin.latlon, destination.latlon) < SAME_PLACE_MI:
        raise TripError(
            "same_place", "Origin and destination are the same place.", status=422, field="destination"
        )

    with timer("routes"):
        try:
            provider_routes = router.routes(origin, destination, request.departure, request.load_lb)
        except ProviderError as error:
            raise _provider_trip_error(error) from None
    if not provider_routes:
        raise TripError("no_route", "No truck route was found between these places.", status=422)
    provider_routes = provider_routes[: len(ROUTE_IDS)]

    with timer("domain"):
        sampled = [
            sample_checkpoints(
                route.points, request.interval_mi, request.departure, route.duration_s, route.point_times
            )
            for route in provider_routes
        ]
        heatmap_cells = _corridor_cells(provider_routes, request.departure)
        checkpoint_cells = [(c.lat, c.lon) for checkpoints in sampled for c in checkpoints]
        last_eta = max(checkpoints[-1].eta for checkpoints in sampled)

    heatmap_start = floor_hour(now)
    with timer("weather"):
        try:
            forecasts = weather.hourly(
                checkpoint_cells + heatmap_cells,
                heatmap_start,
                max(last_eta, heatmap_start + timedelta(hours=HEATMAP_HOURS - 1)),
            )
        except ProviderError as error:
            raise _provider_trip_error(error) from None

    with timer("domain"):
        routes = []
        for route_id, provider_route, checkpoints in zip(ROUTE_IDS, provider_routes, sampled):
            assessed = []
            for checkpoint in checkpoints:
                forecast = forecasts.get(cell_of(checkpoint.lat, checkpoint.lon))
                conditions = forecast.weather_at(checkpoint.eta) if forecast else None
                risk = assess(conditions, request.load_lb) if conditions else None
                assessed.append(AssessedCheckpoint(checkpoint, conditions, risk))
            routes.append(
                PlannedRoute(
                    id=route_id,
                    forced=provider_route.forced,
                    distance_mi=provider_route.distance_mi,
                    duration_s=provider_route.duration_s,
                    arrival=request.departure + timedelta(seconds=provider_route.duration_s),
                    geometry=simplify(provider_route.points, GEOMETRY_TOLERANCE_DEG),
                    checkpoints=assessed,
                    summary=summarize_route(route_id, assessed, provider_route.duration_s),
                )
            )
        recommendation = recommend([route.summary for route in routes])
        heatmap = [
            _heatmap_cell(cell, forecasts.get(cell), heatmap_start, request.load_lb)
            for cell in heatmap_cells
        ]

    return TripPlan(
        request=request,
        origin=origin,
        destination=destination,
        routes=routes,
        recommendation=recommendation,
        heatmap_start=heatmap_start,
        heatmap_cells=heatmap,
        timings_ms=timer.totals,
    )


def _geocode_both(router: Router, origin: str, destination: str) -> tuple[Place, Place]:
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {
            "origin": pool.submit(router.geocode, origin),
            "destination": pool.submit(router.geocode, destination),
        }
        places = {}
        for field_name, future in futures.items():
            try:
                places[field_name] = future.result()
            except PlaceNotFound as error:
                raise TripError("place_not_found", error.message, status=422, field=field_name) from None
            except ProviderError as error:
                raise _provider_trip_error(error) from None
    return places["origin"], places["destination"]


def _corridor_cells(routes: list[ProviderRoute], departure: datetime) -> list[LatLon]:
    """Weather cells every 10 miles along all routes, without repeats, in route order."""
    cells: dict[LatLon, None] = {}
    for route in routes:
        for sample in sample_checkpoints(route.points, HEATMAP_SAMPLE_MI, departure, route.duration_s):
            cells.setdefault(cell_of(sample.lat, sample.lon), None)
    return list(cells)


def _heatmap_cell(
    cell: LatLon, forecast: HourlyForecast | None, start: datetime, load_lb: float
) -> HeatmapCell:
    values: list[float | None] = []
    for hour in range(HEATMAP_HOURS):
        conditions = forecast.weather_at(start + timedelta(hours=hour)) if forecast else None
        values.append(None if conditions is None else round(risk_index(conditions, load_lb), 2))
    return HeatmapCell(lat=cell[0], lon=cell[1], index=values)


def _provider_trip_error(error: ProviderError) -> TripError:
    if isinstance(error, NoRouteFound):
        return TripError("no_route", error.message, status=422)
    if isinstance(error, PlaceNotFound):
        return TripError("place_not_found", error.message, status=422)
    if error.status in (401, 403):
        logger.error("A provider rejected its API key: %s", error.message)
        return TripError(
            "provider_unavailable",
            "The routing service is unavailable right now. Please try again later.",
            status=502,
        )
    logger.warning("Provider error: %s", error.message)
    return TripError("provider_unavailable", error.message, status=502)


class _Timer:
    """Adds up wall time per step, for the Server-Timing header."""

    def __init__(self):
        self.totals: dict[str, float] = {}

    @contextmanager
    def __call__(self, name: str):
        start = time.perf_counter()
        try:
            yield
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.totals[name] = self.totals.get(name, 0.0) + elapsed_ms
