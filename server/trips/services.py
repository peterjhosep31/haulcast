"""Plans a trip in three steps, so the map can fill in as the answers arrive.

  preview: geocode both places and ask for the provider's best route only.
           It is quick, and it is the route that becomes route A of the plan.
  plan:    up to 3 routes, checkpoints with ETAs, the weather at each
           checkpoint, risk and the recommendation. It also lists where the
           heatmap has points, but not their values.
  heatmap: the 0-48 h risk of a few of those points (a "chunk"), so the
           client can ask for them one chunk at a time.

Weather is what is rationed: Open-Meteo counts every cell of a request as a
call and allows 600 a minute. So `plan` only fetches the checkpoint cells,
heatmap points are chosen to land on the same cells, and a very long trip
uses a coarser grid.
"""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache

from django.conf import settings

from .domain.checkpoints import Checkpoint, RestStop, place_rests, sample_checkpoints
from .domain.geo import LatLon, cumulative_mi, haversine_mi, simplify
from .domain.recommendation import (
    AssessedCheckpoint,
    Recommendation,
    RouteSummary,
    recommend,
    summarize_route,
)
from .domain.rests import Rest, required_rests, total_rest_s
from .domain.risk import RiskAssessment, Weather, assess, risk_index
from .providers.base import (
    HourlyForecast,
    NoRouteFound,
    Place,
    PlaceNotFound,
    ProviderError,
    CELL_DEG,
    ProviderRoute,
    Router,
    WeatherLimitReached,
    WeatherSource,
)
from .providers.openmeteo import OpenMeteoClient, cell_of, floor_hour
from .providers.tomtom import TomTomClient

logger = logging.getLogger(__name__)

ROUTE_IDS = "ABC"
HEATMAP_HOURS = 49  # hour 0 (now) to hour 48
GEOMETRY_TOLERANCE_DEG = 0.001  # ~100 m: invisible at route zoom, ~95% fewer points
SAME_PLACE_MI = 1.0

# Grids for a trip whose checkpoints would need too many cells (a cross-country
# trip every 10 miles needs ~700 of the 0.1-degree cells; the quota is 600 a minute).
GRID_STEPS_DEG = (CELL_DEG, 0.2, 0.3)
MAX_CHECKPOINT_CELLS = 400
# More points than this make the heatmap sparser; a corridor does not need them.
MAX_HEATMAP_CELLS = 200
# The most points one heatmap request may ask for.
MAX_HEATMAP_CHUNK = 60


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: datetime
    load_lb: float
    interval_mi: int
    # Coordinates of a place the user picked from the suggestions: no need to look it up.
    origin_point: LatLon | None = None
    destination_point: LatLon | None = None
    # Take the legal rests (see domain/rests.py) into the arrival times. Off by default: the
    # driver is asked first, because a trip over 8 hours of driving changes a lot with them.
    include_rests: bool = False
    # Read the wind of the risk table as the stronger of the wind and its gusts (see wind_for_risk).
    include_gusts: bool = False


@dataclass(frozen=True)
class HeatmapRequest:
    cells: list[LatLon]
    start: datetime
    load_lb: float
    include_gusts: bool = False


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
    # `duration_s` and `arrival` include the rests taken. `required_rest_s` is what the rules ask
    # for whether or not they are taken (`rests` is empty when they are not).
    driving_s: float
    required_rest_s: float
    rests: list[RestStop]


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    origin: Place
    destination: Place
    routes: list[PlannedRoute]
    recommendation: Recommendation
    heatmap_start: datetime
    # Where the heatmap has points, the recommended route's first. Their values come from `TripPlanner.heatmap`.
    heatmap_points: list[LatLon]
    heatmap_spacing_mi: float
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class PreviewRoute:
    id: str
    distance_mi: float
    duration_s: float
    arrival: datetime
    geometry: list[LatLon]


@dataclass(frozen=True)
class TripPreview:
    request: TripRequest
    origin: Place
    destination: Place
    route: PreviewRoute
    timings_ms: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class HeatmapCell:
    """One point of the heatmap. Each list has one value per hour from the request's `start`."""

    lat: float
    lon: float
    index: list[float | None]
    # What the index comes from, so the map can say it in numbers; None where there is no forecast.
    weather: list[Weather | None]
    risk: list[RiskAssessment | None]


@dataclass(frozen=True)
class HeatmapChunk:
    start: datetime
    cells: list[HeatmapCell]
    timings_ms: dict[str, float] = field(default_factory=dict)


@lru_cache(maxsize=1)
def default_providers() -> tuple[Router, WeatherSource]:
    """One pair of clients per process, so HTTP connections are reused."""
    return (
        TomTomClient(settings.TOMTOM_API_KEY, base_url=settings.TOMTOM_BASE_URL),
        OpenMeteoClient(base_url=settings.OPEN_METEO_BASE_URL),
    )


class TripPlanner:
    """Plans trips with the routing and weather providers it is given.

    The providers are handed in, so tests (and any other provider) plug in without
    patching: the planner only knows the `Router` and `WeatherSource` protocols.
    """

    def __init__(self, router: Router, weather: WeatherSource):
        self._router = router
        self._weather = weather

    def preview(self, request: TripRequest) -> TripPreview:
        """The provider's best route and nothing else: the first thing the map can show."""
        timer = _Timer()
        with timer("geocode"):
            origin, destination = self._locate(request)

        with timer("routes"):
            try:
                route = self._router.main_route(origin, destination, request.departure, request.load_lb)
            except ProviderError as error:
                raise _provider_trip_error(error) from None

        duration_s = route.duration_s + (total_rest_s(required_rests(route.duration_s)) if request.include_rests else 0)
        return TripPreview(
            request=request,
            origin=origin,
            destination=destination,
            route=PreviewRoute(
                id=ROUTE_IDS[0],
                distance_mi=route.distance_mi,
                duration_s=duration_s,
                arrival=request.departure + timedelta(seconds=duration_s),
                geometry=simplify(route.points, GEOMETRY_TOLERANCE_DEG),
            ),
            timings_ms=timer.totals,
        )

    def plan(self, request: TripRequest, now: datetime) -> TripPlan:
        timer = _Timer()

        with timer("geocode"):
            origin, destination = self._locate(request)

        with timer("routes"):
            try:
                provider_routes = self._router.routes(origin, destination, request.departure, request.load_lb)
            except ProviderError as error:
                raise _provider_trip_error(error) from None
        if not provider_routes:
            raise TripError("no_route", "No truck route was found between these places.", status=422)
        provider_routes = provider_routes[: len(ROUTE_IDS)]

        with timer("domain"):
            # Measured once per route: sampling the checkpoints and the heatmap both need it.
            lengths = [cumulative_mi(route.points) for route in provider_routes]
            required = [required_rests(route.duration_s) for route in provider_routes]
            sampled = [
                sample_checkpoints(
                    route.points,
                    request.interval_mi,
                    request.departure,
                    route.duration_s,
                    route.point_times,
                    cumulative=length,
                    rests=taken if request.include_rests else None,
                )
                for route, length, taken in zip(provider_routes, lengths, required)
            ]
            checkpoint_points = [(c.lat, c.lon) for checkpoints in sampled for c in checkpoints]
            cell_deg = _grid_step(checkpoint_points)
            # With the rests, whether or not they are taken: the forecast is fetched once for the
            # longest trip, so asking for the rests later finds it in the cache.
            last_eta = max(
                request.departure + timedelta(seconds=route.duration_s + total_rest_s(taken))
                for route, taken in zip(provider_routes, required)
            )

        # The checkpoint cells get the whole 48 hours: the heatmap asks for the same
        # cells later and finds them in the cache.
        heatmap_start = floor_hour(now)
        with timer("weather"):
            try:
                forecasts = self._weather.hourly(
                    checkpoint_points,
                    heatmap_start,
                    max(last_eta, heatmap_start + timedelta(hours=HEATMAP_HOURS - 1)),
                    cell_deg,
                )
            except ProviderError as error:
                raise _provider_trip_error(error) from None

        with timer("domain"):
            routes = [
                _planned_route(
                    route_id,
                    provider_route,
                    _assess(checkpoints, forecasts, cell_deg, request.load_lb, request.include_gusts),
                    request,
                    taken,
                    length,
                )
                for route_id, provider_route, checkpoints, taken, length in zip(
                    ROUTE_IDS, provider_routes, sampled, required, lengths
                )
            ]
            recommendation = recommend([route.summary for route in routes])

            by_id = {route.id: (provider_route, length) for route, provider_route, length in
                     zip(routes, provider_routes, lengths)}
            heatmap_points, spacing = _heatmap_points(
                [by_id[route_id] for route_id in _rank_order(recommendation, [r.id for r in routes])],
                request,
                {cell_of(lat, lon, cell_deg) for lat, lon in checkpoint_points},
                cell_deg,
            )

        return TripPlan(
            request=request,
            origin=origin,
            destination=destination,
            routes=routes,
            recommendation=recommendation,
            heatmap_start=heatmap_start,
            heatmap_points=heatmap_points,
            heatmap_spacing_mi=spacing,
            timings_ms=timer.totals,
        )

    def heatmap(self, request: HeatmapRequest) -> HeatmapChunk:
        """The risk index of every hour from `request.start` for a few heatmap points."""
        timer = _Timer()
        start = floor_hour(request.start)
        cells = list(dict.fromkeys(cell_of(lat, lon) for lat, lon in request.cells))

        with timer("weather"):
            try:
                forecasts = self._weather.hourly(cells, start, start + timedelta(hours=HEATMAP_HOURS - 1))
            except ProviderError as error:
                raise _provider_trip_error(error) from None

        with timer("domain"):
            result = [_heatmap_cell(cell, forecasts.get(cell), start, request.load_lb, request.include_gusts) for cell in cells]
        return HeatmapChunk(start=start, cells=result, timings_ms=timer.totals)

    def _locate(self, request: TripRequest) -> tuple[Place, Place]:
        origin, destination = self._geocode_both(request)
        if haversine_mi(origin.latlon, destination.latlon) < SAME_PLACE_MI:
            raise TripError(
                "same_place", "Origin and destination are the same place.", status=422, field="destination"
            )
        return origin, destination

    def _geocode_both(self, request: TripRequest) -> tuple[Place, Place]:
        asked = {
            "origin": (request.origin, request.origin_point),
            "destination": (request.destination, request.destination_point),
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = {
                name: pool.submit(self._resolve, text, point) for name, (text, point) in asked.items()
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

    def _resolve(self, text: str, point: LatLon | None) -> Place:
        """The place the user picked, as it is; otherwise whatever the text geocodes to."""
        if point is not None:
            return Place(text, point[0], point[1])
        return self._router.geocode(text)


def _assess(
    checkpoints: list[Checkpoint],
    forecasts: dict[LatLon, HourlyForecast],
    cell_deg: float,
    load_lb: float,
    use_gusts: bool = False,
) -> list[AssessedCheckpoint]:
    """Each checkpoint with the forecast for the hour the truck gets there, and its risk."""
    assessed = []
    for checkpoint in checkpoints:
        forecast = forecasts.get(cell_of(checkpoint.lat, checkpoint.lon, cell_deg))
        conditions = forecast.weather_at(checkpoint.eta) if forecast else None
        risk = assess(conditions, load_lb, use_gusts) if conditions else None
        assessed.append(AssessedCheckpoint(checkpoint, conditions, risk))
    return assessed


def _planned_route(
    route_id: str,
    route: ProviderRoute,
    assessed: list[AssessedCheckpoint],
    request: TripRequest,
    required: list[Rest],
    cumulative: list[float],
) -> PlannedRoute:
    """The route as planned: with the rests taken into its time only when the request asks for them."""
    taken = required if request.include_rests else []
    duration_s = route.duration_s + total_rest_s(taken)
    return PlannedRoute(
        id=route_id,
        forced=route.forced,
        distance_mi=route.distance_mi,
        duration_s=duration_s,
        arrival=request.departure + timedelta(seconds=duration_s),
        geometry=simplify(route.points, GEOMETRY_TOLERANCE_DEG),
        checkpoints=assessed,
        summary=summarize_route(route_id, assessed, duration_s),
        driving_s=route.duration_s,
        required_rest_s=total_rest_s(required),
        rests=place_rests(
            route.points, request.departure, route.duration_s, taken, route.point_times, cumulative
        ),
    )


def _grid_step(points: list[LatLon]) -> float:
    """The finest grid on which the checkpoints need no more than MAX_CHECKPOINT_CELLS cells."""
    for step in GRID_STEPS_DEG:
        if len({cell_of(lat, lon, step) for lat, lon in points}) <= MAX_CHECKPOINT_CELLS:
            return step
    return GRID_STEPS_DEG[-1]


def _rank_order(recommendation: Recommendation, route_ids: list[str]) -> list[str]:
    """Best route first, then the others, then those left out for No Travel."""
    order = [*recommendation.ranking, *recommendation.excluded]
    return [*order, *(route_id for route_id in route_ids if route_id not in order)]


def _heatmap_points(
    routes: list[tuple[ProviderRoute, list[float]]],
    request: TripRequest,
    checkpoint_cells: set[LatLon],
    cell_deg: float,
) -> tuple[list[LatLon], float]:
    """Heatmap points every 10-12.5 miles, or every 25-50 if that would be too many cells.

    The points are the weather cells the corridor passes through, so most of
    them are cells a checkpoint has already fetched.
    """
    fine = 10.0 if request.interval_mi == 10 else 12.5
    coarse = 50.0 if request.interval_mi == 50 else 25.0
    for spacing in (fine, coarse):
        points = _corridor_cells(routes, spacing, request.departure, cell_deg)
        if spacing == coarse or len(checkpoint_cells | set(points)) <= MAX_HEATMAP_CELLS:
            return points, spacing
    raise AssertionError("unreachable")


def _corridor_cells(
    routes: list[tuple[ProviderRoute, list[float]]], spacing_mi: float, departure: datetime, cell_deg: float
) -> list[LatLon]:
    """Weather cells every `spacing_mi` along the routes, without repeats, in route order."""
    cells: dict[LatLon, None] = {}
    for route, length in routes:
        for sample in sample_checkpoints(
            route.points, spacing_mi, departure, route.duration_s, cumulative=length
        ):
            cells.setdefault(cell_of(sample.lat, sample.lon, cell_deg), None)
    return list(cells)


def _heatmap_cell(
    cell: LatLon, forecast: HourlyForecast | None, start: datetime, load_lb: float, use_gusts: bool = False
) -> HeatmapCell:
    weather = [
        forecast.weather_at(start + timedelta(hours=hour)) if forecast else None for hour in range(HEATMAP_HOURS)
    ]
    return HeatmapCell(
        lat=cell[0],
        lon=cell[1],
        index=[None if w is None else round(risk_index(w, load_lb, use_gusts), 2) for w in weather],
        weather=weather,
        risk=[None if w is None else assess(w, load_lb, use_gusts) for w in weather],
    )


def _provider_trip_error(error: ProviderError) -> TripError:
    if isinstance(error, NoRouteFound):
        return TripError("no_route", error.message, status=422)
    if isinstance(error, PlaceNotFound):
        return TripError("place_not_found", error.message, status=422)
    if isinstance(error, WeatherLimitReached):
        return TripError("weather_limit", error.message, status=503)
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
