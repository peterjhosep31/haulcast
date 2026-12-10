"""Provider tests. All HTTP goes through httpx.MockTransport: nothing reaches the network."""

from datetime import UTC, datetime, timedelta
from unittest import TestCase
from urllib.parse import unquote

import httpx
from django.core.cache import cache

from trips.providers.base import (
    HourlyForecast,
    NoRouteFound,
    Place,
    PlaceNotFound,
    ProviderError,
)
from trips.providers.http import get_json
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

    def test_place_not_found(self):
        client = self.client([], [])
        with self.assertRaises(PlaceNotFound):
            client.geocode("Nowhereville")
        with self.assertRaises(PlaceNotFound):
            client.geocode("   ")

    def test_missing_key(self):
        with self.assertRaises(ProviderError):
            TomTomClient("")


class TomTomRoutesTests(TestCase):
    def setUp(self):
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
        cache.clear()
        self.requests: list[httpx.Request] = []

    def client(self, hours=49):
        def handler(request):
            self.requests.append(request)
            count = len(request.url.params["latitude"].split(","))
            locations = [om_location(self.START, hours, wind=20.0 + i) for i in range(count)]
            return httpx.Response(200, json=locations[0] if count == 1 else locations)

        return OpenMeteoClient(client=mock_client(handler), sleep=no_sleep)

    def test_cell_of(self):
        self.assertEqual(cell_of(32.7767, -96.797), (32.8, -96.8))
        self.assertEqual(cell_of(32.74, -96.84), (32.7, -96.8))

    def test_points_in_one_cell_share_a_request(self):
        end = self.START + timedelta(hours=48)
        result = self.client().hourly([(32.77, -96.79), (32.78, -96.81)], self.START, end)

        self.assertEqual(list(result), [(32.8, -96.8)])
        params = self.requests[0].url.params
        self.assertEqual(params["latitude"], "32.8")
        self.assertEqual(params["wind_speed_unit"], "mph")
        self.assertEqual(params["precipitation_unit"], "inch")
        self.assertEqual(params["start_hour"], "2026-12-10T08:00")
        self.assertEqual(params["end_hour"], "2026-12-12T08:00")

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
