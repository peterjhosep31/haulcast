"""TomTom geocoding and truck routing."""

import hashlib
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import httpx
from django.core.cache import cache as default_cache
from django.core.cache import caches

from trips.domain.geo import LatLon, backtrack_mi, offset_midpoint
from trips.domain.truck import STANDARD_TRUCK

from .base import NoRouteFound, Place, PlaceNotFound, ProviderError, ProviderRoute
from .http import get_json
from .singleflight import SingleFlight

PROVIDER = "TomTom"
KG_PER_LB = 0.45359237
M_PER_MI = 1609.344

# A forced route goes through a point beside the middle of the main route,
# shifted by this fraction of the straight-line trip length.
DETOUR_FRACTION = 0.15
# Where a detour's point goes, tried in order for each side of the main route: a point
# in empty land is snapped to the nearest road, which can be a dead end that the route
# drives to and back. Such a detour is dropped and the next, nearer point is tried.
DETOUR_FRACTIONS = (DETOUR_FRACTION, 0.10)
# A detour may touch the same road again for this many miles (a ramp, a turn-around);
# more than that is an excursion to a dead end, not a different route.
MAX_DETOUR_BACKTRACK_MI = 3.0
# Routes whose lengths differ by less than this are treated as the same route.
DUPLICATE_LENGTH_RATIO = 0.01
# Places do not move: cache geocoding for a day to save TomTom quota.
GEOCODE_CACHE_TTL_S = 24 * 60 * 60
# The same trip asked again (or with another weather interval) reuses its routes.
ROUTE_CACHE_TTL_S = 60 * 60
# The main route with alternatives takes up to ~13 s on a cross-country trip; a
# detour is only a nice-to-have, so it gets less time. A timeout is not retried.
ROUTE_TIMEOUT_S = 30
DETOUR_TIMEOUT_S = 10
GEOCODE_TIMEOUT_S = 10
# Suggestions while the user types: short-lived answers, and no time to wait for them.
SUGGEST_CACHE_TTL_S = 60 * 60
SUGGEST_TIMEOUT_S = 5
SUGGEST_MIN_CHARS = 2
SUGGEST_LIMIT = 6
COUNTRIES = "US,CA"
# Geocoder answers trusted as they are; a bare street is not a useful trip end.
MIN_MATCH_CONFIDENCE = 0.8
TRUSTED_RESULT_TYPES = {"Geography", "Point Address", "Address Range"}


class TomTomClient:
    def __init__(
        self,
        api_key: str,
        client: httpx.Client | None = None,
        base_url: str = "https://api.tomtom.com",
        sleep: Callable[[float], None] = time.sleep,
        cache: Any = None,
        route_cache: Any = None,
    ):
        if not api_key:
            raise ProviderError("The TomTom API key is not configured.")
        self._key = api_key
        self._client = client or httpx.Client(timeout=15)
        self._base = base_url.rstrip("/")
        self._sleep = sleep
        self._cache = cache if cache is not None else default_cache
        self._route_cache = route_cache if route_cache is not None else caches["routes"]
        self._geocoding = SingleFlight()

    def geocode(self, query: str) -> Place:
        query = " ".join(query.split())
        if not query:
            raise PlaceNotFound("Enter a place name.")
        cache_key = f"tomtom:geocode:{quote(query.lower(), safe='')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        def look_up() -> Place:
            # Checked again: another caller may have finished since the check above.
            cached = self._cache.get(cache_key)
            if cached is not None:
                return cached
            place = self._geocode(query)
            self._cache.set(cache_key, place, GEOCODE_CACHE_TTL_S)
            return place

        return self._geocoding.run(cache_key, look_up)

    def suggest(self, query: str) -> list[Place]:
        """Cities and towns whose name starts like `query`, best match first.

        Meant for an autocomplete: the places carry their coordinates, so the
        trip can use the chosen one without looking it up again. Neighbourhoods
        and counties are left out; a trip goes from town to town.
        """
        query = " ".join(query.split())
        if len(query) < SUGGEST_MIN_CHARS:
            return []
        cache_key = f"tomtom:suggest:{quote(query.lower(), safe='')}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return list(cached)

        data = self._get(
            f"/search/2/search/{quote(query, safe='')}.json",
            {
                "countrySet": COUNTRIES,
                "limit": SUGGEST_LIMIT,
                "idxSet": "Geo",
                "typeahead": "true",
                "entityTypeSet": "Municipality",
            },
            timeout=SUGGEST_TIMEOUT_S,
        )
        places: list[Place] = []
        for result in data.get("results") or []:
            label = (result.get("address") or {}).get("freeformAddress")
            position = result.get("position") or {}
            if not label or "lat" not in position or "lon" not in position:
                continue
            if any(place.name == label for place in places):
                continue
            places.append(Place(label, position["lat"], position["lon"]))
        self._cache.set(cache_key, places, SUGGEST_CACHE_TTL_S)
        return places

    def _geocode(self, query: str) -> Place:
        """Structured geocoding first, then a fuzzy search limited to cities and regions.

        The geocoder reads "Cheyenne WY" as "Cheyenne Way" and turns nonsense
        into some street called "Nowhere Lane". So its answer is kept only when
        it is confident and is a city/region or a numbered address; anything
        else falls back to a fuzzy search over geographies only, which gets
        "Cheyenne, WY" right and finds nothing for nonsense.
        """
        encoded = quote(query, safe="")
        data = self._get(
            f"/search/2/geocode/{encoded}.json",
            {"countrySet": COUNTRIES, "limit": 1},
            timeout=GEOCODE_TIMEOUT_S,
        )
        result = (data.get("results") or [None])[0]
        if result and _is_trustworthy(result):
            return _place(result, query)

        data = self._get(
            f"/search/2/search/{encoded}.json",
            {"countrySet": COUNTRIES, "limit": 1, "idxSet": "Geo", "typeahead": "false"},
            timeout=GEOCODE_TIMEOUT_S,
        )
        result = (data.get("results") or [None])[0]
        if result:
            return _place(result, query)
        raise PlaceNotFound(f'No place found for "{query}". Try a city and state, e.g. "Dallas, TX".')

    def routes(
        self,
        origin: Place,
        destination: Place,
        departure: datetime,
        load_lb: float,
        count: int = 3,
    ) -> list[ProviderRoute]:
        """Up to `count` truck routes, the provider's best first.

        When TomTom offers fewer alternatives (common on short trips), the
        rest are generated by routing through a point to each side of the
        main route. Near-duplicates are dropped, so fewer than `count` routes
        can come back when the road network leaves no real alternative.
        """
        found = self._calculate(
            [origin.latlon, destination.latlon], departure, load_lb, count - 1, ROUTE_TIMEOUT_S
        )
        if not found:
            raise NoRouteFound("No truck route was found between these places.")

        if len(found) < count:
            main = found[0]
            # Both sides at once: the wait is one detour, not two. When one is enough,
            # the other call is spent for nothing, which TomTom's quota easily allows.
            with ThreadPoolExecutor(max_workers=2) as pool:
                detours = list(
                    pool.map(
                        lambda side: self._detour(side, main, origin, destination, departure, load_lb),
                        (1, -1),
                    )
                )
            for detour in detours:
                if len(found) < count and detour is not None and not _is_duplicate(detour, found):
                    found.append(replace(detour, forced=True))
        return found[:count]

    def main_route(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float
    ) -> ProviderRoute:
        """Only the provider's best route: quick, for showing something while `routes` runs.

        It is the same route `routes` puts first, so it becomes route A of the plan.
        """
        found = self._calculate(
            [origin.latlon, destination.latlon], departure, load_lb, 0, ROUTE_TIMEOUT_S
        )
        if not found:
            raise NoRouteFound("No truck route was found between these places.")
        return found[0]

    def _detour(
        self,
        side: int,
        main: ProviderRoute,
        origin: Place,
        destination: Place,
        departure: datetime,
        load_lb: float,
    ) -> ProviderRoute | None:
        for fraction in DETOUR_FRACTIONS:
            via = offset_midpoint(main.points, side * fraction)
            try:
                found = self._calculate(
                    [origin.latlon, via, destination.latlon],
                    departure,
                    load_lb,
                    0,
                    DETOUR_TIMEOUT_S,
                    avoid_reused_roads=True,
                )
            except NoRouteFound:
                continue  # The point is off the road network: a nearer one may work.
            except ProviderError:
                return None  # Best effort: a detour that cannot be had is not an error.
            if found and backtrack_mi(found[0].points) <= MAX_DETOUR_BACKTRACK_MI:
                return found[0]
        return None

    def _calculate(
        self,
        locations: list[LatLon],
        departure: datetime,
        load_lb: float,
        max_alternatives: int,
        timeout: float,
        avoid_reused_roads: bool = False,
    ) -> list[ProviderRoute]:
        path = ":".join(f"{lat:.6f},{lon:.6f}" for lat, lon in locations)
        params = {
            "travelMode": "truck",
            "vehicleCommercial": "true",
            # The whole vehicle, not just the load: restrictions apply to gross weight.
            "vehicleWeight": round(STANDARD_TRUCK.gross_weight_lb(load_lb) * KG_PER_LB),
            "vehicleLength": round(STANDARD_TRUCK.length_m, 1),
            "vehicleWidth": round(STANDARD_TRUCK.width_m, 2),
            "vehicleHeight": round(STANDARD_TRUCK.height_m, 2),
            "maxAlternatives": max_alternatives,
            "departAt": _depart_at(departure),
            "instructionsType": "coded",
        }
        if avoid_reused_roads:
            # Through a point, TomTom would otherwise drive out to it and back on the same road.
            params["avoid"] = "alreadyUsedRoads"
        cache_key = _route_cache_key(path, params)
        cached = self._route_cache.get(cache_key)
        if cached is not None:
            return list(cached)

        try:
            data = self._get(f"/routing/1/calculateRoute/{path}/json", params, timeout=timeout)
        except ProviderError as error:
            if error.status == 400:
                raise NoRouteFound("No truck route was found between these places.", 400) from None
            raise
        routes = [_parse_route(route) for route in data.get("routes") or []]
        if routes:
            self._route_cache.set(cache_key, routes, ROUTE_CACHE_TTL_S)
        return routes

    def _get(self, path: str, params: dict[str, Any], timeout: float | None = None) -> Any:
        return get_json(
            self._client,
            f"{self._base}{path}",
            {**params, "key": self._key},
            provider=PROVIDER,
            sleep=self._sleep,
            timeout=timeout,
        )


def _route_cache_key(path: str, params: dict[str, Any]) -> str:
    """The request without the API key: the same trip, departure and weight give the same key."""
    request = json.dumps([path, sorted(params.items())], default=str)
    return f"tomtom:route:{hashlib.sha256(request.encode()).hexdigest()}"


def _is_trustworthy(result: dict[str, Any]) -> bool:
    confidence = (result.get("matchConfidence") or {}).get("score", 0)
    return confidence >= MIN_MATCH_CONFIDENCE and result.get("type") in TRUSTED_RESULT_TYPES


def _place(result: dict[str, Any], query: str) -> Place:
    return Place(
        name=result.get("address", {}).get("freeformAddress", query),
        lat=result["position"]["lat"],
        lon=result["position"]["lon"],
    )


def _depart_at(departure: datetime) -> str:
    # TomTom rejects a departAt in the past; "now" covers a departure that is due.
    if departure <= datetime.now(UTC) + timedelta(minutes=1):
        return "now"
    return departure.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_route(route: dict[str, Any]) -> ProviderRoute:
    # pointIndex counts across all legs, so the legs' points are joined as they are.
    points = [
        (point["latitude"], point["longitude"])
        for leg in route.get("legs", [])
        for point in leg.get("points", [])
    ]
    point_times = [
        (instruction["pointIndex"], instruction["travelTimeInSeconds"])
        for instruction in route.get("guidance", {}).get("instructions", [])
        if "pointIndex" in instruction and "travelTimeInSeconds" in instruction
    ]
    summary = route["summary"]
    return ProviderRoute(
        points=points,
        distance_mi=summary["lengthInMeters"] / M_PER_MI,
        duration_s=summary["travelTimeInSeconds"],
        point_times=point_times,
    )


def _is_duplicate(candidate: ProviderRoute, routes: list[ProviderRoute]) -> bool:
    return any(
        abs(candidate.distance_mi - route.distance_mi) / max(route.distance_mi, 1e-9)
        < DUPLICATE_LENGTH_RATIO
        for route in routes
    )
