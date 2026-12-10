"""TomTom geocoding and truck routing."""

import hashlib
import json
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import httpx
from django.core.cache import cache as default_cache
from django.core.cache import caches

from trips.domain.geo import LatLon, backtrack_mi, offset_midpoint, shared_fraction
from trips.domain.truck import STANDARD_TRUCK

from .base import NoRouteFound, Place, PlaceNotFound, ProviderError, ProviderRoute
from .http import get_json
from .singleflight import SingleFlight

PROVIDER = "TomTom"
KG_PER_LB = 0.45359237
M_PER_MI = 1609.344

# Extra routes are made by routing through a point beside the middle of the straight
# line from origin to destination, shifted sideways by these fractions of that line's
# length (positive to the left). The line, not the main route: the main route can wind
# far from it (Colorado Springs to Salt Lake City goes up to Wyoming), and a point beside
# the line is where the other roads (through Grand Junction) are. All the points are tried
# at once (the wait is one call, not four) and only the most different routes are kept.
# More points were tried: six cost about 2 s more, as TomTom queues simultaneous calls.
DETOUR_OFFSETS = (0.15, -0.15, 0.08, -0.08)
# The detours do not depend on the main call, so on a trip where it is slow (long trips take
# 5 to 10 s) they are asked for while it runs. A quick main call is awaited first: when it
# already brings three routes, or the trip is short, no detour call is spent.
DETOUR_HEAD_START_S = 1.0
# A point in empty land is snapped to the nearest road, which can be a dead end the route
# drives to and back. A detour may touch the same road again for this many miles (a ramp,
# a turn-around); more than that is an excursion, not a different route.
MAX_DETOUR_BACKTRACK_MI = 3.0
# A detour is preferably a different way: at most this share of its miles on ground another
# route already covers. When nothing is that different, the least similar is still offered
# (three routes are expected), unless it is the same route (over this share) or absurdly
# longer than the main route.
MAX_SHARED_FRACTION = 0.85
SAME_ROUTE_FRACTION = 0.95
MAX_DETOUR_STRETCH = 1.5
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
# A point picked on the map is named after the town it belongs to; one in the countryside
# takes the nearest town within this radius. Places do not move: the name is cached for a day.
REVERSE_RADIUS_M = 25_000
REVERSE_TIMEOUT_S = 5
REVERSE_DECIMALS = 4  # about 11 m: a click is not more exact than that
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
        detour_head_start_s: float = DETOUR_HEAD_START_S,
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
        self._detour_head_start_s = detour_head_start_s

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

    def reverse(self, lat: float, lon: float) -> Place:
        """The town or city a point on the map belongs to, at the point itself.

        The place keeps the clicked coordinates (that is where the trip starts or
        ends) and takes the town's name. A point at sea, or outside the US and
        Canada, is not a place a truck can be sent from.
        """
        lat, lon = round(lat, REVERSE_DECIMALS), round(lon, REVERSE_DECIMALS)
        cache_key = f"tomtom:reverse:{lat}:{lon}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        data = self._get(
            f"/search/2/reverseGeocode/{lat},{lon}.json",
            {"radius": REVERSE_RADIUS_M, "entityType": "Municipality", "returnSpeedLimit": "false"},
            timeout=REVERSE_TIMEOUT_S,
        )
        address = ((data.get("addresses") or [{}])[0]).get("address") or {}
        label = address.get("freeformAddress")
        if not label or address.get("countryCode") not in COUNTRIES.split(","):
            raise PlaceNotFound("No town or city was found near this point. Pick a point in the US or Canada.")
        place = Place(label, lat, lon)
        self._cache.set(cache_key, place, GEOCODE_CACHE_TTL_S)
        return place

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

        When TomTom offers fewer alternatives (common on long trips), the rest
        are made by routing through points beside the straight line from origin
        to destination, keeping the ones that follow the most different roads.
        Fewer than `count` routes come back when the road network leaves no
        real alternative.
        """
        pool = ThreadPoolExecutor(max_workers=2)
        try:
            direct = pool.submit(self._direct, origin, destination, departure, load_lb, count - 1)
            early: Future[list[ProviderRoute]] | None = None
            try:
                found = direct.result(timeout=self._detour_head_start_s)
            except FutureTimeout:
                # A slow main call: the detours are asked for now instead of after it.
                early = pool.submit(self._detour_candidates, origin, destination, departure, load_lb)
                found = direct.result()

            if len(found) < count:
                found += self._detours(
                    found, origin, destination, departure, load_lb, count - len(found), early
                )
            return found[:count]
        finally:
            # Detour calls still running when three routes are already there are not waited for.
            pool.shutdown(wait=False, cancel_futures=True)

    def _detours(
        self,
        routes: list[ProviderRoute],
        origin: Place,
        destination: Place,
        departure: datetime,
        load_lb: float,
        needed: int,
        asked: Future[list[ProviderRoute]] | None = None,
    ) -> list[ProviderRoute]:
        """
        The `needed` most different routes among those through a point beside the straight
        line. `asked` is the call already started for the candidates, if there is one.
        """
        main = routes[0]
        taken = list(routes)
        candidates = (
            asked.result() if asked else self._detour_candidates(origin, destination, departure, load_lb)
        )
        chosen: list[ProviderRoute] = []

        # The different ones first, then, if three routes are still not there, the least similar.
        for strict in (True, False):
            while len(chosen) < needed:
                usable = [c for c in candidates if _is_worth_offering(c, taken, main, strict)]
                if not usable:
                    break
                # The one that follows the most new roads; the shorter wins a tie.
                best = min(usable, key=lambda route: (_overlap(route, taken), route.distance_mi))
                candidates.remove(best)
                taken.append(best)
                chosen.append(replace(best, forced=True))
        return chosen

    def _detour_candidates(
        self,
        origin: Place,
        destination: Place,
        departure: datetime,
        load_lb: float,
    ) -> list[ProviderRoute]:
        """The routes through points beside the straight line, one call per point, all at once.

        Most calls are spent for nothing, which TomTom's quota easily allows.
        """
        line = [origin.latlon, destination.latlon]
        with ThreadPoolExecutor(max_workers=len(DETOUR_OFFSETS)) as pool:
            attempts = pool.map(
                lambda offset: self._detour(offset_midpoint(line, offset), origin, destination, departure, load_lb),
                DETOUR_OFFSETS,
            )
            return [route for route in attempts if route is not None]

    def main_route(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float
    ) -> ProviderRoute:
        """Only the provider's best route: quick, for showing something while `routes` runs.

        It is the same route `routes` puts first, so it becomes route A of the plan.
        """
        return self._direct(origin, destination, departure, load_lb, 0)[0]

    def _direct(
        self, origin: Place, destination: Place, departure: datetime, load_lb: float, alternatives: int
    ) -> list[ProviderRoute]:
        """The provider's own routes from origin to destination, best first; there is always one."""
        found = self._calculate(
            [origin.latlon, destination.latlon], departure, load_lb, alternatives, ROUTE_TIMEOUT_S
        )
        if not found:
            raise NoRouteFound("No truck route was found between these places.")
        return found

    def _detour(
        self,
        via: LatLon,
        origin: Place,
        destination: Place,
        departure: datetime,
        load_lb: float,
    ) -> ProviderRoute | None:
        """The route through `via`, or None when there is none worth having."""
        try:
            found = self._calculate(
                [origin.latlon, via, destination.latlon],
                departure,
                load_lb,
                0,
                DETOUR_TIMEOUT_S,
                avoid_reused_roads=True,
            )
        except ProviderError:
            return None  # Best effort: a point off the road network, or a slow answer, is not an error.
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


def _overlap(candidate: ProviderRoute, routes: list[ProviderRoute]) -> float:
    """The most ground the candidate shares with any one of the routes, from 0 to 1."""
    return max(
        max(shared_fraction(candidate.points, route.points), shared_fraction(route.points, candidate.points))
        for route in routes
    )


def _is_worth_offering(
    candidate: ProviderRoute, routes: list[ProviderRoute], main: ProviderRoute, strict: bool
) -> bool:
    """Whether the candidate is a real alternative to the routes already taken.

    One over the same roads as a route already taken is the same route, whatever
    its length; one far longer than the main route is not an option. `strict` asks
    it also to be over mostly new ground.
    """
    overlap = _overlap(candidate, routes)
    return (
        overlap <= (MAX_SHARED_FRACTION if strict else SAME_ROUTE_FRACTION)
        and candidate.distance_mi <= main.distance_mi * MAX_DETOUR_STRETCH
    )
