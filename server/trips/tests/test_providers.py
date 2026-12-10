"""Provider tests. All HTTP goes through httpx.MockTransport: nothing reaches the network."""

import threading
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from urllib.parse import unquote

import httpx
from django.core.cache import cache, caches

from trips.providers.base import (
    HourlyForecast,
    NoRouteFound,
    Place,
    PlaceNotFound,
    ProviderError,
    WeatherLimitReached,
)
from trips.providers.http import RETRY_SERVER_ERRORS_ONLY, get_json
from trips.providers.singleflight import SingleFlight
from trips.providers.openmeteo import OpenMeteoClient, cell_of
from trips.providers.tomtom import TomTomClient

SECRET = "secret-test-key"
DALLAS = Place("Dallas, TX", 32.78, -96.80)
DENVER = Place("Denver, CO", 39.74, -104.99)
FUTURE = datetime.now(UTC) + timedelta(days=1)


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def no_sleep(_seconds: float) -> None:
    pass


class GetJsonTests(TestCase):
    def call(self, handler, **kwargs):
        return get_json(
            mock_client(handler),
            "https://api.example.com/x",
            {"key": SECRET},
            provider="Example",
            sleep=no_sleep,
            **kwargs,
        )

    def test_retries_temporary_errors(self):
        statuses = iter([503, 429, 200])

        def handler(request):
            status = next(statuses)
            return httpx.Response(status, json={"ok": True} if status == 200 else {})

        self.assertEqual(self.call(handler), {"ok": True})

    def test_gives_up_after_retries(self):
        with self.assertRaisesRegex(ProviderError, "unavailable") as ctx:
            self.call(lambda request: httpx.Response(500))
        self.assertEqual(ctx.exception.status, 500)

    def test_rejected_key(self):
        with self.assertRaisesRegex(ProviderError, "rejected the API key"):
            self.call(lambda request: httpx.Response(403))

    def test_network_error_never_leaks_the_key(self):
        def handler(request):
            raise httpx.ConnectError(f"failed to connect to {request.url}")

        with self.assertRaises(ProviderError) as ctx:
            self.call(handler)
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertIsNone(ctx.exception.__cause__)
        self.assertTrue(ctx.exception.__suppress_context__)

    def test_invalid_json(self):
        with self.assertRaisesRegex(ProviderError, "invalid response"):
            self.call(lambda request: httpx.Response(200, text="<html>"))

    def test_timeout_is_not_retried(self):
        calls = []

        def handler(request):
            calls.append(request)
            raise httpx.ReadTimeout(f"timed out: {request.url}")

        with self.assertRaisesRegex(ProviderError, "took too long") as ctx:
            self.call(handler)
        self.assertEqual(len(calls), 1)
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertTrue(ctx.exception.__suppress_context__)

    def test_rate_limit_is_not_retried_when_the_caller_says_so(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(429)

        with self.assertRaises(ProviderError) as ctx:
            self.call(handler, retry_statuses=RETRY_SERVER_ERRORS_ONLY)
        self.assertEqual((len(calls), ctx.exception.status), (1, 429))

    def test_timeout_is_passed_to_the_request(self):
        seen = []

        def handler(request):
            seen.append(request.extensions["timeout"])
            return httpx.Response(200, json={})

        self.call(handler, timeout=7)
        self.assertEqual(seen[0]["read"], 7)


class SingleFlightTests(TestCase):
    def test_concurrent_callers_share_one_call(self):
        flight = SingleFlight()
        started, release = threading.Event(), threading.Event()
        calls = []

        def slow():
            calls.append(1)
            started.set()
            release.wait(5)
            return "answer"

        results = []
        threads = [threading.Thread(target=lambda: results.append(flight.run("k", slow))) for _ in range(3)]
        threads[0].start()
        started.wait(5)
        for thread in threads[1:]:
            thread.start()
        release.set()
        for thread in threads:
            thread.join(5)

        self.assertEqual(results, ["answer"] * 3)
        self.assertEqual(len(calls), 1)

    def test_a_failure_reaches_everyone_and_the_next_call_starts_again(self):
        flight = SingleFlight()

        def fail():
            raise ProviderError("down")

        with self.assertRaises(ProviderError):
            flight.run("k", fail)
        self.assertEqual(flight.run("k", lambda: "ok"), "ok")


def tt_route(length_mi: float, duration_s: float, legs: list[list[tuple[float, float]]]):
    """A trimmed TomTom route: summary, legs with points, coded instructions."""
    total_points = sum(len(leg) for leg in legs)
    return {
        "summary": {"lengthInMeters": length_mi * 1609.344, "travelTimeInSeconds": duration_s},
        "legs": [{"points": [{"latitude": lat, "longitude": lon} for lat, lon in leg]} for leg in legs],
        "guidance": {
            "instructions": [
                {"pointIndex": 0, "travelTimeInSeconds": 0},
                {"pointIndex": total_points // 2, "travelTimeInSeconds": duration_s * 0.6},
                {"pointIndex": total_points - 1, "travelTimeInSeconds": duration_s},
                {"maneuver": "ARRIVE"},
            ]
        },
    }


STRAIGHT = [[(32.78, -96.80), (36.0, -100.0), (39.74, -104.99)]]


def tt_place(name, lat, lon, result_type="Geography", confidence=1.0):
    return {
        "type": result_type,
        "matchConfidence": {"score": confidence},
        "address": {"freeformAddress": name},
        "position": {"lat": lat, "lon": lon},
    }


class TomTomGeocodeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.requests: list[httpx.Request] = []

    def client(self, geocode_results, fuzzy_results=()):
        """Answers the structured geocoder and the fuzzy fallback separately."""

        def handler(request):
            self.requests.append(request)
            is_fuzzy = request.url.path.startswith("/search/2/search/")
            results = fuzzy_results if is_fuzzy else geocode_results
            return httpx.Response(200, json={"results": list(results)})

        return TomTomClient(SECRET, client=mock_client(handler))

    def test_confident_city_is_used(self):
        place = self.client([tt_place("Dallas, TX", 32.7779, -96.7962)]).geocode("  Dallas, TX ")

        self.assertEqual(place, Place("Dallas, TX", 32.7779, -96.7962))
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(unquote(self.requests[0].url.path), "/search/2/geocode/Dallas, TX.json")
        self.assertEqual(self.requests[0].url.params["countrySet"], "US,CA")
        self.assertEqual(self.requests[0].url.params["key"], SECRET)

    def test_numbered_address_is_used(self):
        result = tt_place("1600 Pennsylvania Ave NW, Washington, DC", 38.9, -77.0, "Point Address")
        self.assertEqual(self.client([result]).geocode("1600 Pennsylvania Ave").lat, 38.9)

    def test_bare_street_falls_back_to_cities(self):
        # "Cheyenne WY" comes back from the geocoder as "Cheyenne Way".
        place = self.client(
            [tt_place("Cheyenne Way, Nepean ON", 45.3, -75.7, "Street")],
            [tt_place("Cheyenne, WY", 41.14, -104.82)],
        ).geocode("Cheyenne WY")

        self.assertEqual(place.name, "Cheyenne, WY")
        fuzzy = self.requests[1].url.params
        self.assertEqual((fuzzy["idxSet"], fuzzy["typeahead"]), ("Geo", "false"))

    def test_unconfident_nonsense_is_not_found(self):
        client = self.client([tt_place("Nowhere Lane, Athens, GA", 34.0, -83.4, "Street", 0.597)], [])
        with self.assertRaises(PlaceNotFound):
            client.geocode("Qzxwvplk Nowhere")

    def test_geocode_is_cached(self):
        client = self.client([tt_place("Dallas, TX", 32.7779, -96.7962)])
        client.geocode("Dallas, TX")
        client.geocode("  dallas,   tx ")
        self.assertEqual(len(self.requests), 1)

    def test_the_same_place_asked_at_once_is_looked_up_once(self):
        started, release = threading.Event(), threading.Event()

        def handler(request):
            self.requests.append(request)
            started.set()
            release.wait(5)
            return httpx.Response(200, json={"results": [tt_place("Dallas, TX", 32.7779, -96.7962)]})

        client = TomTomClient(SECRET, client=mock_client(handler))
        places = []
        threads = [threading.Thread(target=lambda: places.append(client.geocode("Dallas, TX"))) for _ in range(2)]
        threads[0].start()
        started.wait(5)
        threads[1].start()
        release.set()
        for thread in threads:
            thread.join(5)

        self.assertEqual(len(places), 2)
        self.assertEqual(len(self.requests), 1)

    def test_geocoding_has_its_own_timeout(self):
        seen = []

        def handler(request):
            seen.append(request.extensions["timeout"]["read"])
            return httpx.Response(200, json={"results": [tt_place("Dallas, TX", 32.7779, -96.7962)]})

        TomTomClient(SECRET, client=mock_client(handler)).geocode("Dallas, TX")
        self.assertEqual(seen, [10])

    def test_place_not_found(self):
        client = self.client([], [])
        with self.assertRaises(PlaceNotFound):
            client.geocode("Nowhereville")
        with self.assertRaises(PlaceNotFound):
            client.geocode("   ")

    def test_missing_key(self):
        with self.assertRaises(ProviderError):
            TomTomClient("")


class TomTomSuggestTests(TestCase):
    def setUp(self):
        cache.clear()
        self.requests: list[httpx.Request] = []

    def client(self, results=(), status=200):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(status, json={"results": list(results)})

        return TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)

    def test_cities_with_their_coordinates(self):
        client = self.client([tt_place("Cheyenne, WY", 41.14, -104.82), tt_place("Cheyenne, OK", 35.6, -99.7)])

        places = client.suggest("  Chey ")

        self.assertEqual(places, [Place("Cheyenne, WY", 41.14, -104.82), Place("Cheyenne, OK", 35.6, -99.7)])
        params = self.requests[0].url.params
        self.assertEqual(unquote(self.requests[0].url.path), "/search/2/search/Chey.json")
        self.assertEqual(
            (params["typeahead"], params["idxSet"], params["entityTypeSet"], params["countrySet"]),
            ("true", "Geo", "Municipality", "US,CA"),
        )

    def test_a_single_letter_asks_nothing(self):
        self.assertEqual(self.client().suggest("c"), [])
        self.assertEqual(self.requests, [])

    def test_repeated_labels_and_unusable_results_are_skipped(self):
        client = self.client(
            [
                tt_place("Dallas, TX", 32.78, -96.80),
                tt_place("Dallas, TX", 32.9, -96.9),
                {"type": "Geography", "address": {}, "position": {"lat": 1, "lon": 1}},
                {"type": "Geography", "address": {"freeformAddress": "Nowhere"}},
            ]
        )

        self.assertEqual(client.suggest("Dal"), [Place("Dallas, TX", 32.78, -96.80)])

    def test_is_cached(self):
        client = self.client([tt_place("Dallas, TX", 32.78, -96.80)])
        client.suggest("Dal")
        client.suggest("  dal ")
        self.assertEqual(len(self.requests), 1)

    def test_its_own_short_timeout(self):
        seen = []

        def handler(request):
            seen.append(request.extensions["timeout"]["read"])
            return httpx.Response(200, json={"results": []})

        TomTomClient(SECRET, client=mock_client(handler)).suggest("Dal")
        self.assertEqual(seen, [5])

    def test_a_failing_provider_raises(self):
        with self.assertRaises(ProviderError):
            self.client(status=500).suggest("Dal")


class TomTomRoutesTests(TestCase):
    def setUp(self):
        caches["routes"].clear()
        self.requests: list[httpx.Request] = []

    def client(self, main_routes, forced=None, forced_status=200):
        """`main_routes` answer the origin-destination call; `forced` answers each detour call."""
        forced = list(forced or [])

        def handler(request):
            self.requests.append(request)
            locations = unquote(request.url.path).split("/")[4].count(":") + 1
            if locations == 2:
                return httpx.Response(200, json={"routes": main_routes})
            if forced_status != 200:
                return httpx.Response(forced_status, json={"error": {}})
            return httpx.Response(200, json={"routes": [forced.pop(0)]})

        return TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)

    def test_three_routes_need_one_call(self):
        routes = self.client([
            tt_route(880, 43_800, STRAIGHT),
            tt_route(798, 45_900, STRAIGHT),
            tt_route(822, 48_900, STRAIGHT),
        ]).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual(len(routes), 3)
        self.assertEqual(len(self.requests), 1)
        params = self.requests[0].url.params
        self.assertEqual(params["travelMode"], "truck")
        # Gross weight: 40,000 lb load + 35,000 lb tractor-trailer = 75,000 lb.
        self.assertEqual(params["vehicleWeight"], "34019")
        self.assertEqual(
            (params["vehicleLength"], params["vehicleWidth"], params["vehicleHeight"]),
            ("21.3", "2.59", "4.11"),
        )
        self.assertEqual(params["maxAlternatives"], "2")
        self.assertTrue(params["departAt"].endswith("Z"))

    def test_parses_route(self):
        two_legs = [[(32.78, -96.80), (34.0, -98.0)], [(34.0, -98.0), (39.74, -104.99)]]
        route = self.client([tt_route(800, 40_000, two_legs)] * 3).routes(
            DALLAS, DENVER, FUTURE, load_lb=40_000
        )[0]

        self.assertEqual(len(route.points), 4)
        self.assertAlmostEqual(route.distance_mi, 800)
        self.assertEqual(route.duration_s, 40_000)
        self.assertEqual(route.point_times, [(0, 0), (2, 24_000.0), (3, 40_000)])
        self.assertFalse(route.forced)

    def test_fills_missing_routes_with_detours(self):
        routes = self.client(
            [tt_route(800, 40_000, STRAIGHT)],
            forced=[tt_route(850, 42_000, STRAIGHT), tt_route(900, 44_000, STRAIGHT)],
        ).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 850, 900])
        self.assertEqual([r.forced for r in routes], [False, True, True])
        self.assertEqual(len(self.requests), 3)

    def test_drops_duplicate_detour(self):
        routes = self.client(
            [tt_route(800, 40_000, STRAIGHT)],
            forced=[tt_route(803, 40_100, STRAIGHT), tt_route(900, 44_000, STRAIGHT)],
        ).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 900])

    def test_detours_ask_not_to_reuse_roads(self):
        self.client(
            [tt_route(800, 40_000, STRAIGHT)],
            forced=[tt_route(850, 42_000, STRAIGHT), tt_route(900, 44_000, STRAIGHT)],
        ).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        main, *detours = self.requests
        self.assertNotIn("avoid", main.url.params)
        self.assertEqual({d.url.params["avoid"] for d in detours}, {"alreadyUsedRoads"})

    def test_a_detour_that_drives_to_a_dead_end_and_back_is_dropped_and_retried_nearer(self):
        out = [(32.0 + m / 69.09, -97.0) for m in range(60)]
        dead_end = tt_route(900, 45_000, [out + out[::-1]])
        real = tt_route(850, 42_000, STRAIGHT)
        client = self.client([tt_route(800, 40_000, STRAIGHT)], forced=[dead_end, real])
        main = client.main_route(DALLAS, DENVER, FUTURE, 40_000)
        self.requests.clear()

        route = client._detour(1, main, DALLAS, DENVER, FUTURE, 40_000)

        self.assertAlmostEqual(route.distance_mi, 850)
        vias = [unquote(r.url.path).split("/")[4].split(":")[1] for r in self.requests]
        self.assertEqual(len(vias), 2)
        self.assertNotEqual(vias[0], vias[1])  # the second try goes through a nearer point

    def test_a_detour_that_always_backtracks_is_given_up(self):
        out = [(32.0 + m / 69.09, -97.0) for m in range(60)]
        dead_end = tt_route(900, 45_000, [out + out[::-1]])
        client = self.client([tt_route(800, 40_000, STRAIGHT)], forced=[dead_end, dead_end])
        main = client.main_route(DALLAS, DENVER, FUTURE, 40_000)

        self.assertIsNone(client._detour(1, main, DALLAS, DENVER, FUTURE, 40_000))

    def test_a_point_off_the_road_network_is_retried_nearer_but_a_timeout_is_not(self):
        statuses = iter([400, 200])

        def handler(request):
            if unquote(request.url.path).split("/")[4].count(":") == 1:
                return httpx.Response(200, json={"routes": [tt_route(800, 40_000, STRAIGHT)]})
            status = next(statuses)
            return httpx.Response(status, json={"routes": [tt_route(850, 42_000, STRAIGHT)]} if status == 200 else {"error": {}})

        client = TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)
        main = client.main_route(DALLAS, DENVER, FUTURE, 40_000)
        self.assertAlmostEqual(client._detour(1, main, DALLAS, DENVER, FUTURE, 40_000).distance_mi, 850)

        def slow(request):
            if unquote(request.url.path).split("/")[4].count(":") == 1:
                return httpx.Response(200, json={"routes": [tt_route(800, 40_000, STRAIGHT)]})
            raise httpx.ReadTimeout("slow", request=request)

        slow_client = TomTomClient(SECRET, client=mock_client(slow), sleep=no_sleep)
        slow_main = slow_client.main_route(DALLAS, DENVER, FUTURE, 40_000)
        self.assertIsNone(slow_client._detour(1, slow_main, DALLAS, DENVER, FUTURE, 40_000))

    def test_failed_detour_is_skipped(self):
        routes = self.client([tt_route(800, 40_000, STRAIGHT)], forced_status=400).routes(
            DALLAS, DENVER, FUTURE, load_lb=40_000
        )
        self.assertEqual(len(routes), 1)

    def test_no_route(self):
        def handler(request):
            return httpx.Response(400, json={"error": {"description": "NO_ROUTE_FOUND"}})

        client = TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)
        with self.assertRaises(NoRouteFound):
            client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

    def test_the_same_trip_again_does_not_call_tomtom(self):
        client = self.client([tt_route(800, 40_000, STRAIGHT)] * 3)
        first = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        calls = len(self.requests)
        again = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual(len(self.requests), calls)
        self.assertEqual(again, first)

    def test_another_departure_or_weight_is_another_route(self):
        client = self.client([tt_route(800, 40_000, STRAIGHT)] * 3)
        client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        client.routes(DALLAS, DENVER, FUTURE + timedelta(hours=1), load_lb=40_000)
        client.routes(DALLAS, DENVER, FUTURE, load_lb=10_000)
        self.assertEqual(len(self.requests), 3)

    def test_the_cache_key_never_holds_the_api_key(self):
        client = self.client([tt_route(800, 40_000, STRAIGHT)] * 3)
        client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        keys = list(caches["routes"]._cache)
        self.assertTrue(keys)
        self.assertFalse(any(SECRET in key for key in keys))

    def test_main_route_asks_for_no_alternatives(self):
        route = self.client([tt_route(800, 40_000, STRAIGHT)]).main_route(DALLAS, DENVER, FUTURE, 40_000)

        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].url.params["maxAlternatives"], "0")
        self.assertAlmostEqual(route.distance_mi, 800)

    def test_main_route_without_routes(self):
        with self.assertRaises(NoRouteFound):
            self.client([]).main_route(DALLAS, DENVER, FUTURE, 40_000)

    def test_the_main_call_waits_longer_than_a_detour(self):
        timeouts = {}

        def handler(request):
            locations = unquote(request.url.path).split("/")[4].count(":") + 1
            timeouts[locations] = request.extensions["timeout"]["read"]
            return httpx.Response(200, json={"routes": [tt_route(800 + 60 * locations, 40_000, STRAIGHT)]})

        TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep).routes(
            DALLAS, DENVER, FUTURE, load_lb=40_000
        )
        self.assertEqual(timeouts, {2: 30, 3: 10})

    def test_a_timeout_is_not_retried_and_is_a_provider_error(self):
        calls = []

        def handler(request):
            calls.append(request)
            raise httpx.ReadTimeout("slow")

        client = TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)
        with self.assertRaisesRegex(ProviderError, "took too long"):
            client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        self.assertEqual(len(calls), 1)

    def test_departure_now_or_past_uses_now(self):
        self.client([tt_route(800, 40_000, STRAIGHT)] * 3).routes(
            DALLAS, DENVER, datetime.now(UTC) - timedelta(minutes=5), load_lb=10_000
        )
        self.assertEqual(self.requests[0].url.params["departAt"], "now")


def om_location(start: datetime, hours: int, wind=10.0, rain=0.0, snow=0.0):
    return {
        "hourly": {
            "time": [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(hours)],
            "wind_speed_10m": [wind] * hours,
            "rain": [rain] * hours,
            "snowfall": [snow] * hours,
        }
    }


class OpenMeteoTests(TestCase):
    START = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)

    def setUp(self):
        caches["weather"].clear()
        self.requests: list[httpx.Request] = []

    def client(self, hours=49, start=None):
        def handler(request):
            self.requests.append(request)
            first = datetime.fromisoformat(request.url.params["start_hour"]).replace(tzinfo=UTC)
            count = len(request.url.params["latitude"].split(","))
            locations = [om_location(start or first, hours, wind=20.0 + i) for i in range(count)]
            return httpx.Response(200, json=locations[0] if count == 1 else locations)

        return OpenMeteoClient(client=mock_client(handler), sleep=no_sleep)

    def test_cell_of(self):
        self.assertEqual(cell_of(32.7767, -96.797), (32.8, -96.8))
        self.assertEqual(cell_of(32.74, -96.84), (32.7, -96.8))

    def test_coarser_grids_snap_to_centres_of_the_fine_grid(self):
        self.assertEqual(cell_of(32.74, -96.84, 0.2), (32.8, -96.8))
        self.assertEqual(cell_of(32.74, -96.84, 0.3), (32.7, -96.9))
        # A centre of a coarse cell is recognised as the same cell by the fine grid.
        for size in (0.2, 0.3):
            centre = cell_of(40.123, -104.987, size)
            self.assertEqual(cell_of(*centre), centre)

    def test_a_coarser_grid_needs_fewer_cells(self):
        points = [(30 + i * 0.05, -97.0) for i in range(60)]
        end = self.START + timedelta(hours=48)
        self.client().hourly(points, self.START, end)
        self.client().hourly(points, self.START, end, cell_deg=0.3)
        fine, coarse = (len(r.url.params["latitude"].split(",")) for r in self.requests)
        self.assertEqual((fine, coarse), (31, 11))

    def test_points_in_one_cell_share_a_request(self):
        end = self.START + timedelta(hours=48)
        result = self.client().hourly([(32.77, -96.79), (32.78, -96.81)], self.START, end)

        self.assertEqual(list(result), [(32.8, -96.8)])
        params = self.requests[0].url.params
        self.assertEqual(params["latitude"], "32.8")
        self.assertEqual(params["wind_speed_unit"], "mph")
        self.assertEqual(params["precipitation_unit"], "inch")
        self.assertEqual(params["start_hour"], "2026-12-10T08:00")
        # Two hours past the end that was asked for, so the cache still serves an hour later.
        self.assertEqual(params["end_hour"], "2026-12-12T10:00")

    def test_batches_and_keeps_request_order(self):
        cells = [(30 + i * 0.1, -97.0) for i in range(150)]
        result = self.client().hourly(cells, self.START, self.START + timedelta(hours=48))

        self.assertEqual(len(self.requests), 2)
        self.assertEqual(len(self.requests[0].url.params["latitude"].split(",")), 100)
        self.assertEqual(result[cell_of(30, -97)].wind_mph[0], 20.0)
        self.assertEqual(result[cell_of(30 + 100 * 0.1, -97)].wind_mph[0], 20.0)
        self.assertEqual(result[cell_of(30 + 101 * 0.1, -97)].wind_mph[0], 21.0)

    def test_cache_avoids_second_request(self):
        client = self.client()
        end = self.START + timedelta(hours=48)
        client.hourly([(32.8, -96.8)], self.START, end)
        client.hourly([(32.8, -96.8)], self.START + timedelta(minutes=30), end)
        self.assertEqual(len(self.requests), 1)

    def test_cache_refetches_when_too_short(self):
        client = self.client(hours=10)
        client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=9))
        client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=48))
        self.assertEqual(len(self.requests), 2)

    def test_cache_survives_the_next_hour(self):
        client = self.client(hours=51)
        client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=48))
        client.hourly([(32.8, -96.8)], self.START + timedelta(hours=1), self.START + timedelta(hours=49))
        self.assertEqual(len(self.requests), 1)

    def test_cache_refetches_when_it_starts_too_late(self):
        client = self.client(hours=51)
        client.hourly([(32.8, -96.8)], self.START + timedelta(hours=3), self.START + timedelta(hours=40))
        client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=40))
        self.assertEqual(len(self.requests), 2)

    def test_the_cache_does_not_depend_on_which_trip_asked(self):
        client = self.client()
        end = self.START + timedelta(hours=48)
        client.hourly([(32.8, -96.8), (33.0, -96.8)], self.START, end)
        client.hourly([(33.0, -96.8), (34.0, -96.8)], self.START, end)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.requests[1].url.params["latitude"], "34.0")

    def test_rate_limit_is_reported_and_not_retried(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(429, json={"error": True, "reason": "Minutely API request limit exceeded."})

        client = OpenMeteoClient(client=mock_client(handler), sleep=no_sleep)
        with self.assertRaisesRegex(WeatherLimitReached, "request limit") as ctx:
            client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=48))
        self.assertEqual(len(calls), 1)
        self.assertEqual(ctx.exception.status, 429)

    def test_batches_fetched_before_a_rate_limit_are_kept(self):
        answered = []

        def handler(request):
            count = len(request.url.params["latitude"].split(","))
            if answered:
                return httpx.Response(429)
            answered.append(count)
            return httpx.Response(200, json=[om_location(self.START, 51)] * count)

        client = OpenMeteoClient(client=mock_client(handler), sleep=no_sleep)
        cells = [(30 + i * 0.1, -97.0) for i in range(150)]
        end = self.START + timedelta(hours=48)
        with self.assertRaises(WeatherLimitReached):
            client.hourly(cells, self.START, end)

        # A minute later only the 50 cells that were not fetched are asked for.
        retry = self.client(hours=51)
        retry.hourly(cells, self.START, end)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(self.requests[0].url.params["latitude"].split(",")), 50)

    def test_server_errors_are_still_retried(self):
        statuses = iter([503, 200])

        def handler(request):
            status = next(statuses)
            return httpx.Response(status, json=om_location(self.START, 51))

        client = OpenMeteoClient(client=mock_client(handler), sleep=no_sleep)
        result = client.hourly([(32.8, -96.8)], self.START, self.START + timedelta(hours=48))
        self.assertEqual(len(result), 1)


class HourlyForecastTests(TestCase):
    START = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)

    def forecast(self):
        return HourlyForecast(
            start=self.START,
            wind_mph=[10.0, 30.0, None],
            rain_in=[0.0, 0.2, 0.0],
            snow_in=[0.0, 0.0, 0.0],
        )

    def test_nearest_hour(self):
        weather = self.forecast().weather_at(self.START + timedelta(minutes=40))
        self.assertEqual((weather.wind_mph, weather.rain_in_hr), (30.0, 0.2))

    def test_outside_range_or_missing_value_is_none(self):
        forecast = self.forecast()
        self.assertIsNone(forecast.weather_at(self.START - timedelta(hours=2)))
        self.assertIsNone(forecast.weather_at(self.START + timedelta(hours=5)))
        self.assertIsNone(forecast.weather_at(self.START + timedelta(hours=2)))

    def test_end(self):
        self.assertEqual(self.forecast().end, self.START + timedelta(hours=2))
