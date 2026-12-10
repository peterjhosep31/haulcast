"""Provider tests. All HTTP goes through httpx.MockTransport: nothing reaches the network."""

import threading
import time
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
from trips.domain.geo import offset_midpoint
from trips.providers.tomtom import DETOUR_OFFSETS, TomTomClient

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

    def test_the_reason_a_provider_refuses_is_logged_without_the_key(self):
        def handler(request):
            return httpx.Response(429, json={"error": True, "reason": "Hourly API request limit exceeded."})

        with self.assertLogs("trips.providers.http", level="WARNING") as logs:
            with self.assertRaises(ProviderError):
                self.call(handler, retry_statuses=RETRY_SERVER_ERRORS_ONLY)
        self.assertEqual(
            logs.output, ["WARNING:trips.providers.http:Example answered HTTP 429: Hourly API request limit exceeded."]
        )
        self.assertNotIn(SECRET, "".join(logs.output))

    def test_an_answer_without_a_reason_logs_nothing(self):
        with self.assertNoLogs("trips.providers.http", level="WARNING"):
            with self.assertRaises(ProviderError):
                self.call(lambda request: httpx.Response(400, text="<html>nope</html>"))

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


def road(lon: float) -> list[tuple[float, float]]:
    """A straight road north along longitude `lon`, a point every mile: roads at other
    longitudes (a degree is about 55 mi) share no ground."""
    return [(32.0 + mile / 69.09, lon) for mile in range(100)]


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

    def test_text_typed_by_the_user_stays_inside_its_own_url_segment(self):
        # Slashes, question marks and fragments in a name must not reach another path or add a
        # parameter such as a second `key`: the name is one encoded segment and nothing else.
        names = ["../../admin", "a/b?key=evil#frag", "%2e%2e/%2e%2e/", "Dallas&limit=9999", "x\r\nHost: evil"]
        for name in names:
            with self.subTest(name=name):
                self.requests.clear()
                cache.clear()
                self.client([tt_place("Dallas, TX", 32.7779, -96.7962)]).geocode(name)

                url = self.requests[0].url
                self.assertEqual(url.host, "api.tomtom.com")
                self.assertRegex(url.raw_path.decode().split("?")[0], r"^/search/2/geocode/[^/]+\.json$")
                self.assertEqual(url.params.get_list("key"), [SECRET])
                self.assertEqual(url.params["limit"], "1")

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


class TomTomReverseTests(TestCase):
    def setUp(self):
        cache.clear()
        self.requests: list[httpx.Request] = []

    def client(self, addresses, status=200):
        def handler(request):
            self.requests.append(request)
            return httpx.Response(status, json={"addresses": addresses})

        return TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)

    @staticmethod
    def town(label="Cheyenne, WY", country="US"):
        return {"address": {"freeformAddress": label, "countryCode": country}}

    def test_a_point_is_named_after_its_town_and_keeps_its_coordinates(self):
        client = self.client([self.town()])

        place = client.reverse(41.13999, -104.82024)

        self.assertEqual(place, Place("Cheyenne, WY", 41.14, -104.8202))
        request = self.requests[0]
        self.assertEqual(unquote(request.url.path), "/search/2/reverseGeocode/41.14,-104.8202.json")
        self.assertEqual(request.url.params["entityType"], "Municipality")
        self.assertEqual(request.url.params["radius"], "25000")

    def test_canada_is_covered(self):
        self.assertEqual(self.client([self.town("Toronto ON", "CA")]).reverse(43.65, -79.38).name, "Toronto ON")

    def test_the_sea_has_no_town(self):
        with self.assertRaises(PlaceNotFound):
            self.client([]).reverse(27.0, -90.0)

    def test_mexico_is_outside_the_service_area(self):
        with self.assertRaises(PlaceNotFound):
            self.client([self.town("Monterrey, Nuevo León", "MX")]).reverse(25.7, -100.3)

    def test_an_answer_without_a_name_is_not_a_place(self):
        with self.assertRaises(PlaceNotFound):
            self.client([{"address": {"countryCode": "US"}}]).reverse(41.0, -104.0)

    def test_is_cached_and_a_nearby_click_shares_the_answer(self):
        client = self.client([self.town()])
        client.reverse(41.14, -104.8202)
        client.reverse(41.140001, -104.820199)
        self.assertEqual(len(self.requests), 1)

    def test_a_failing_provider_is_an_error_that_never_shows_the_key(self):
        with self.assertRaises(ProviderError) as ctx:
            self.client([], status=500).reverse(41.0, -104.0)
        self.assertNotIn(SECRET, ctx.exception.message)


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

    def client(self, main_routes, detours=None, detour_status=200):
        """`main_routes` answer the origin-destination call.

        Each detour call goes through a point beside the straight line; `detours` maps the
        point's offset (see DETOUR_OFFSETS) to the TomTom route it answers. Points left out
        are "off the road network" (HTTP 400), or every detour answers `detour_status` if that is not 200.
        """
        detours = detours or {}
        offsets = {
            f"{lat:.6f},{lon:.6f}": offset
            for offset in DETOUR_OFFSETS
            for lat, lon in [offset_midpoint([DALLAS.latlon, DENVER.latlon], offset)]
        }

        def handler(request):
            self.requests.append(request)
            path = unquote(request.url.path).split("/")[4]
            if path.count(":") == 1:
                return httpx.Response(200, json={"routes": main_routes})
            if detour_status != 200:
                return httpx.Response(detour_status, json={"error": {}})
            route = detours.get(offsets[path.split(":")[1]])
            if route is None:
                return httpx.Response(400, json={"error": {}})
            return httpx.Response(200, json={"routes": [route]})

        return TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)

    def detour_requests(self):
        return [r for r in self.requests if unquote(r.url.path).split("/")[4].count(":") == 2]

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
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={0.15: tt_route(850, 42_000, [road(-98.0)]), -0.15: tt_route(900, 44_000, [road(-99.0)])},
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 850, 900])
        self.assertEqual([r.forced for r in routes], [False, True, True])
        self.assertEqual(len(self.detour_requests()), len(DETOUR_OFFSETS))  # all at once

    def test_detours_go_through_points_beside_the_straight_line(self):
        self.client([tt_route(800, 40_000, [road(-97.0)])]).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        vias = {unquote(r.url.path).split("/")[4].split(":")[1] for r in self.detour_requests()}
        expected = {
            f"{lat:.6f},{lon:.6f}"
            for offset in DETOUR_OFFSETS
            for lat, lon in [offset_midpoint([DALLAS.latlon, DENVER.latlon], offset)]
        }
        self.assertEqual(vias, expected)

    def test_detours_ask_not_to_reuse_roads(self):
        self.client([tt_route(800, 40_000, [road(-97.0)])]).routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertNotIn("avoid", self.requests[0].url.params)
        self.assertEqual({r.url.params["avoid"] for r in self.detour_requests()}, {"alreadyUsedRoads"})

    def test_keeps_the_detours_that_follow_the_most_different_roads(self):
        half_shared = [(32.0 + m / 69.09, -97.0 if m < 50 else -98.5) for m in range(100)]
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={
                0.15: tt_route(820, 41_000, [road(-97.0)]),  # the main road again
                -0.15: tt_route(900, 44_000, [road(-99.0)]),  # a road of its own
                0.08: tt_route(870, 43_000, [half_shared]),  # half on the main road
            },
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 900, 870])

    def test_when_nothing_is_different_the_least_similar_route_is_still_offered(self):
        # Three routes are expected: a route over mostly the same ground (measured: 90 %, 90 mi
        # on the main road and then 2 mi beside it) beats showing fewer.
        mostly_main_road = [(32.0 + m / 69.09, -97.0 if m < 90 else -97.03) for m in range(100)]
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={0.15: tt_route(830, 41_000, [mostly_main_road])},
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 830])

    def test_a_detour_over_the_same_roads_is_the_same_route(self):
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={0.15: tt_route(830, 41_000, [road(-97.0)]), -0.15: tt_route(900, 44_000, [road(-99.0)])},
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 900])

    def test_a_different_road_of_almost_the_same_length_is_an_alternative(self):
        # Grand Junction instead of Wyoming: 618 mi against 616.
        client = self.client(
            [tt_route(616, 31_000, [road(-97.0)])],
            detours={0.15: tt_route(618, 33_000, [road(-98.0)])},
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [616, 618])

    def test_a_detour_far_longer_than_the_main_route_is_not_offered(self):
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={0.15: tt_route(1_300, 70_000, [road(-98.0)])},
        )
        self.assertEqual(len(client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)), 1)

    def test_a_detour_that_drives_to_a_dead_end_and_back_is_dropped(self):
        out = [(32.0 + m / 69.09, -98.0) for m in range(60)]
        client = self.client(
            [tt_route(800, 40_000, [road(-97.0)])],
            detours={
                0.15: tt_route(900, 45_000, [out + out[::-1]]),
                -0.15: tt_route(850, 42_000, [road(-99.0)]),
            },
        )

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual([round(r.distance_mi) for r in routes], [800, 850])

    def slow_main_client(self, main_routes, head_start_s=0.05, main_delay_s=0.4):
        """The main call answers after `main_delay_s`; detours answer at once (HTTP 400: no route)."""
        order: list[str] = []

        def handler(request):
            if unquote(request.url.path).split("/")[4].count(":") == 1:
                time.sleep(main_delay_s)
                order.append("main")
                return httpx.Response(200, json={"routes": main_routes})
            order.append("detour")
            return httpx.Response(400, json={"error": {}})

        client = TomTomClient(
            SECRET, client=mock_client(handler), sleep=no_sleep, detour_head_start_s=head_start_s
        )
        return client, order

    def test_detours_start_while_a_slow_main_call_runs(self):
        client, order = self.slow_main_client([tt_route(800, 40_000, STRAIGHT)])

        routes = client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

        self.assertEqual(len(routes), 1)
        self.assertEqual(order[:-1], ["detour"] * len(DETOUR_OFFSETS))
        self.assertEqual(order[-1], "main")

    def test_slow_main_call_with_three_routes_does_not_wait_for_detours(self):
        three = [tt_route(880, 43_800, STRAIGHT), tt_route(798, 45_900, STRAIGHT), tt_route(822, 48_900, STRAIGHT)]
        client, _ = self.slow_main_client(three)

        self.assertEqual(len(client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)), 3)

    def test_a_quick_main_call_with_three_routes_spends_no_detour_call(self):
        three = [tt_route(880, 43_800, STRAIGHT), tt_route(798, 45_900, STRAIGHT), tt_route(822, 48_900, STRAIGHT)]
        client, order = self.slow_main_client(three, head_start_s=5, main_delay_s=0)

        client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        self.assertEqual(order, ["main"])

    def test_a_quick_main_call_with_fewer_routes_asks_for_detours_after_it(self):
        client, order = self.slow_main_client([tt_route(800, 40_000, STRAIGHT)], head_start_s=5, main_delay_s=0)

        client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)
        self.assertEqual(order, ["main"] + ["detour"] * len(DETOUR_OFFSETS))

    def test_a_failing_main_call_still_fails_while_detours_run(self):
        def handler(request):
            if unquote(request.url.path).split("/")[4].count(":") == 1:
                time.sleep(0.2)
                return httpx.Response(200, json={"routes": []})
            return httpx.Response(400, json={"error": {}})

        client = TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep, detour_head_start_s=0.01)
        with self.assertRaises(NoRouteFound):
            client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)

    def test_failed_detours_are_skipped(self):
        routes = self.client([tt_route(800, 40_000, STRAIGHT)], detour_status=400).routes(
            DALLAS, DENVER, FUTURE, load_lb=40_000
        )
        self.assertEqual(len(routes), 1)

    def test_a_detour_that_times_out_is_not_retried(self):
        calls = []

        def handler(request):
            if unquote(request.url.path).split("/")[4].count(":") == 1:
                return httpx.Response(200, json={"routes": [tt_route(800, 40_000, [road(-97.0)])]})
            calls.append(request)
            raise httpx.ReadTimeout("slow", request=request)

        client = TomTomClient(SECRET, client=mock_client(handler), sleep=no_sleep)

        self.assertEqual(len(client.routes(DALLAS, DENVER, FUTURE, load_lb=40_000)), 1)
        self.assertEqual(len(calls), len(DETOUR_OFFSETS))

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
            "wind_gusts_10m": [wind * 1.5] * hours,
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

    def test_asks_for_gusts_and_reads_them(self):
        end = self.START + timedelta(hours=48)
        result = self.client().hourly([(32.77, -96.79)], self.START, end)

        self.assertIn("wind_gusts_10m", self.requests[0].url.params["hourly"])
        weather = next(iter(result.values())).weather_at(self.START)
        self.assertEqual((weather.wind_mph, weather.gust_mph), (20.0, 30.0))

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
