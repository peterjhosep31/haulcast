from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from trips.domain.risk import Weather
from trips.providers.base import PlaceNotFound, ProviderError, WeatherLimitReached

from .fakes import FakeRouter, FakeWeather, straight_route

URL = "/api/trips/plan/"
PREVIEW_URL = "/api/trips/preview/"
HEATMAP_URL = "/api/trips/heatmap/"
SUGGEST_URL = "/api/places/suggest/"
REVERSE_URL = "/api/places/reverse/"


def valid_body(**overrides):
    body = {
        "origin": "Origin",
        "destination": "Destination",
        "departure": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_lb": 40_000,
        "interval_mi": 25,
    }
    body.update(overrides)
    return body


class PlanEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()  # throttle history
        self.router, self.weather = FakeRouter(), FakeWeather()
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, self.weather))
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, body):
        return self.client.post(URL, body, content_type="application/json")

    def assertError(self, response, status, code):
        self.assertEqual(response.status_code, status, response.content)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertTrue(response.json()["error"]["message"])

    def test_rests_are_off_unless_asked_for(self):
        self.router = FakeRouter(routes=[straight_route(-97.0, 12 * 3600), straight_route(-98.0, 13 * 3600)])
        data = self.post(valid_body()).json()

        self.assertFalse(data["include_rests"])
        route = data["routes"][0]
        self.assertEqual((route["driving_s"], route["duration_s"]), (12 * 3600, 12 * 3600))
        self.assertEqual(route["required_rest_s"], 30 * 60 + 10 * 3600)
        self.assertEqual(route["rests"], [])

    def test_asked_for_the_rests_are_in_the_times(self):
        self.router = FakeRouter(routes=[straight_route(-97.0, 12 * 3600), straight_route(-98.0, 13 * 3600)])
        data = self.post(valid_body(include_rests=True)).json()

        self.assertTrue(data["include_rests"])
        route = data["routes"][0]
        self.assertEqual(route["driving_s"], 12 * 3600)
        self.assertEqual(route["duration_s"], 12 * 3600 + 30 * 60 + 10 * 3600)
        self.assertEqual([rest["kind"] for rest in route["rests"]], ["break", "off_duty"])
        self.assertEqual(set(route["rests"][0]), {"kind", "mile", "lat", "lon", "start", "end"})
        self.assertEqual(route["checkpoints"][-1]["eta"], route["arrival"])

    def test_include_gusts_defaults_to_off_and_must_be_a_boolean(self):
        self.assertIs(self.post(valid_body()).json()["include_gusts"], False)
        self.assertIs(self.post(valid_body(include_gusts=True)).json()["include_gusts"], True)
        self.assertError(self.post(valid_body(include_gusts="maybe")), 400, "invalid_request")

    def test_include_rests_must_be_a_boolean(self):
        self.assertError(self.post(valid_body(include_rests="maybe")), 400, "invalid_request")

    def test_plan(self):
        response = self.post(valid_body())

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(
            set(data),
            {"origin", "destination", "departure", "load_lb", "gross_weight_lb", "overweight",
             "max_legal_load_lb", "interval_mi", "include_rests", "include_gusts", "risk_levels", "routes", "recommendation",
             "heatmap"},
        )
        self.assertEqual((data["gross_weight_lb"], data["overweight"]), (75_000, False))
        self.assertEqual([r["id"] for r in data["routes"]], ["A", "B", "C"])
        self.assertEqual(data["risk_levels"][4], {"value": 4, "key": "no_travel", "label": "No Travel"})
        self.assertEqual(data["recommendation"]["route_id"], "B")
        self.assertEqual(data["heatmap"]["hours"], 49)
        # The plan only says where the heatmap has points; their values come in chunks.
        self.assertEqual(data["heatmap"]["spacing_mi"], 12.5)
        self.assertTrue(data["heatmap"]["cells"])
        self.assertTrue(all(set(cell) == {"lat", "lon"} for cell in data["heatmap"]["cells"]))

        route = data["routes"][0]
        self.assertEqual(route["geometry"][0], [-97.0, 30.0])  # GeoJSON order: [lon, lat]
        self.assertEqual(
            set(route["summary"]["miles_by_level"]), {"low", "moderate", "high", "severe", "no_travel"}
        )
        checkpoint = route["checkpoints"][1]
        self.assertEqual(checkpoint["mile"], 25.0)
        self.assertEqual(checkpoint["level"], 0)
        self.assertTrue(checkpoint["eta"].endswith("Z"))
        self.assertEqual(set(checkpoint["weather"]), {"wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr"})

        self.assertIn("routes;dur=", response["Server-Timing"])

    def test_overweight_is_flagged_not_rejected(self):
        data = self.post(valid_body(load_lb=45_001)).json()
        self.assertEqual((data["gross_weight_lb"], data["overweight"]), (80_001, True))
        self.assertEqual(data["max_legal_load_lb"], 45_000)

    def test_missing_fields(self):
        response = self.post({})
        self.assertError(response, 400, "invalid_request")
        self.assertEqual(
            set(response.json()["error"]["fields"]),
            {"origin", "destination", "departure", "load_lb", "interval_mi"},
        )

    def test_invalid_values(self):
        cases = {
            "load_lb": [0, 80_001, "heavy"],
            "interval_mi": [15, 0],
            "origin": ["", "x" * 201],
            "departure": [
                "tomorrow",
                "2026-12-11T14:00:00",  # no time zone
                (timezone.now() - timedelta(hours=1)).isoformat(),
                (timezone.now() + timedelta(days=8)).isoformat(),
            ],
        }
        for field_name, values in cases.items():
            for value in values:
                with self.subTest(field=field_name, value=value):
                    response = self.post(valid_body(**{field_name: value}))
                    self.assertError(response, 400, "invalid_request")
                    self.assertIn(field_name, response.json()["error"]["fields"])

    def test_naive_departure_explains_the_time_zone(self):
        response = self.post(valid_body(departure="2026-12-11T14:00:00"))
        self.assertIn("time zone", response.json()["error"]["fields"]["departure"][0])

    def test_malformed_json(self):
        response = self.client.post(URL, "{not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    def test_place_not_found(self):
        self.router = FakeRouter(errors={"Origin": PlaceNotFound('No place found for "Origin".')})
        response = self.post(valid_body())
        self.assertError(response, 422, "place_not_found")
        self.assertEqual(response.json()["error"]["field"], "origin")

    def test_provider_unavailable(self):
        self.router = FakeRouter(route_error=ProviderError("TomTom is unavailable right now.", 503))
        self.assertError(self.post(valid_body()), 502, "provider_unavailable")

    def test_get_is_not_allowed(self):
        self.assertError(self.client.get(URL), 405, "method_not_allowed")

    def test_rate_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"plan": "2/min"}):
            self.post(valid_body())
            self.post(valid_body())
            response = self.post(valid_body())
        self.assertError(response, 429, "rate_limited")
        self.assertIn("Retry-After", response)


class PreviewEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.router, self.weather = FakeRouter(), FakeWeather()
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, self.weather))
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, body):
        return self.client.post(PREVIEW_URL, body, content_type="application/json")

    def test_preview(self):
        response = self.post(valid_body())

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(set(data), {"origin", "destination", "departure", "route"})
        self.assertEqual(set(data["route"]), {"id", "distance_mi", "duration_s", "arrival", "geometry"})
        self.assertEqual(data["route"]["id"], "A")
        self.assertEqual(data["route"]["geometry"][0], [-97.0, 30.0])
        self.assertIn("routes;dur=", response["Server-Timing"])
        # The preview never asks for weather.
        self.assertEqual(self.weather.calls, [])

    def test_same_validation_as_the_plan(self):
        response = self.post(valid_body(load_lb=0))
        self.assertEqual(response.status_code, 400)
        self.assertIn("load_lb", response.json()["error"]["fields"])

    def test_place_not_found(self):
        self.router = FakeRouter(errors={"Origin": PlaceNotFound('No place found for "Origin".')})
        response = self.post(valid_body())
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["field"], "origin")

    def test_has_its_own_rate_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"preview": "1/min"}):
            self.post(valid_body())
            response = self.post(valid_body())
        self.assertEqual(response.status_code, 429)
        # ...and does not use up the plan's.
        self.assertEqual(self.client.post(URL, valid_body(), content_type="application/json").status_code, 200)


def heatmap_body(**overrides):
    body = {
        "cells": [[30.5, -97.0], [30.6, -97.0]],
        "start": timezone.now().replace(minute=0, second=0, microsecond=0).isoformat(),
        "load_lb": 40_000,
    }
    body.update(overrides)
    return body


class HeatmapEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.router, self.weather = FakeRouter(), FakeWeather()
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, self.weather))
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, body):
        return self.client.post(HEATMAP_URL, body, content_type="application/json")

    def test_chunk(self):
        response = self.post(heatmap_body())

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(set(data), {"start", "hours", "cells"})
        self.assertEqual(data["hours"], 49)
        self.assertEqual([(c["lat"], c["lon"]) for c in data["cells"]], [(30.5, -97.0), (30.6, -97.0)])
        self.assertEqual(len(data["cells"][0]["index"]), 49)
        self.assertIn("weather;dur=", response["Server-Timing"])

    def test_every_cell_carries_the_weather_of_each_hour(self):
        cell = self.post(heatmap_body()).json()["cells"][0]

        quantities = ["wind_mph", "rain_in_hr", "snow_in_hr", "wind_level", "rain_level", "snow_level", "load_rule"]
        for name in ["index", *quantities]:
            self.assertEqual(len(cell[name]), 49, name)
        # The same hour read three ways agrees: the level is the worst of the three, and the index follows it.
        for hour in range(49):
            worst = max(cell["wind_level"][hour], cell["rain_level"][hour], cell["snow_level"][hour])
            self.assertEqual(int(cell["index"][hour] * 4), worst)

    def test_gusts_count_as_wind_only_when_asked(self):
        # Calm wind (10 mph) with gusts of 50 mph: Low by the sustained wind; by the gusts, Severe, and No Travel
        # for the 40,000 lb load of the body (the load rule for 45-54 mph over 30,000 lb).
        self.weather = FakeWeather(lambda cell, when: Weather(wind_mph=10, rain_in_hr=0, snow_in_hr=0, gust_mph=50))

        plain = self.post(heatmap_body()).json()["cells"][0]
        gusty = self.post(heatmap_body(include_gusts=True)).json()["cells"][0]

        self.assertEqual((plain["wind_level"][0], gusty["wind_level"][0]), (0, 4))
        self.assertEqual((plain["wind_mph"][0], gusty["wind_mph"][0]), (10.0, 10.0))  # the speed shown is the wind
        self.assertEqual((plain["gust_mph"][0], gusty["gust_mph"][0]), (50.0, 50.0))
        self.assertGreater(gusty["index"][0], plain["index"][0])

    def test_invalid_values(self):
        cases = {
            "cells": [[], [[1, 2, 3]], [[95, 0]], [[0, 200]], [[1, "x"]], [[30.5, -97.0]] * 61, "all"],
            "load_lb": [0, 80_001, "heavy"],
            "start": [
                "now",
                "2026-12-11T14:00:00",  # no time zone
                (timezone.now() - timedelta(hours=5)).isoformat(),
                (timezone.now() + timedelta(hours=5)).isoformat(),
            ],
        }
        for field_name, values in cases.items():
            for value in values:
                with self.subTest(field=field_name, value=value):
                    response = self.post(heatmap_body(**{field_name: value}))
                    self.assertEqual(response.status_code, 400, response.content)
                    self.assertIn(field_name, response.json()["error"]["fields"])

    def test_missing_fields(self):
        response = self.post({})
        self.assertEqual(set(response.json()["error"]["fields"]), {"cells", "start", "load_lb"})

    def test_weather_limit_says_when_to_retry(self):
        self.weather = FakeWeather(error=WeatherLimitReached("The weather service has reached its request limit.", 429))
        response = self.post(heatmap_body())

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "weather_limit")
        self.assertEqual(response["Retry-After"], "60")

    def test_weather_outage(self):
        self.weather = FakeWeather(error=ProviderError("Open-Meteo is unavailable right now.", 503))
        response = self.post(heatmap_body())
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (502, "provider_unavailable"))

    def test_has_its_own_rate_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"heatmap": "2/min"}):
            self.post(heatmap_body())
            self.post(heatmap_body())
            response = self.post(heatmap_body())
        self.assertEqual((response.status_code, response.json()["error"]["code"]), (429, "rate_limited"))

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(HEATMAP_URL).status_code, 405)


class CompressionTests(SimpleTestCase):
    def test_a_plan_is_gzipped_when_the_browser_accepts_it(self):
        cache.clear()
        with mock.patch("trips.views.default_providers", lambda: (FakeRouter(), FakeWeather())):
            response = self.client.post(
                URL, valid_body(), content_type="application/json", headers={"Accept-Encoding": "gzip"}
            )
        self.assertEqual(response["Content-Encoding"], "gzip")


class SuggestEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.router = FakeRouter()
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, FakeWeather()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_suggestions_with_coordinates(self):
        response = self.client.get(SUGGEST_URL, {"q": "orig"})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"suggestions": [{"label": "Origin, TX", "lat": 30.0, "lon": -97.0}]})

    def test_nothing_typed_gives_no_suggestions(self):
        self.assertEqual(self.client.get(SUGGEST_URL).json(), {"suggestions": []})
        self.assertEqual(self.client.get(SUGGEST_URL, {"q": "x" * 5000}).status_code, 200)

    def test_a_failing_provider_is_a_bad_gateway(self):
        with mock.patch.object(self.router, "suggest", side_effect=ProviderError("TomTom is not answering.")):
            response = self.client.get(SUGGEST_URL, {"q": "dal"})

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error"], {"code": "suggest_unavailable", "message": "TomTom is not answering."})

    def test_has_its_own_rate_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"suggest": "2/min"}):
            for _ in range(2):
                self.client.get(SUGGEST_URL, {"q": "dal"})
            response = self.client.get(SUGGEST_URL, {"q": "dal"})

        self.assertEqual((response.status_code, response.json()["error"]["code"]), (429, "rate_limited"))


class ReverseEndpointTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.router = FakeRouter()
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, FakeWeather()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_names_the_point(self):
        response = self.client.get(REVERSE_URL, {"lat": "41.14", "lon": "-104.82"})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"label": "Town near 41.14, -104.82", "lat": 41.14, "lon": -104.82})

    def test_points_outside_north_america_are_refused_before_asking_anyone(self):
        with mock.patch.object(self.router, "reverse") as reverse:
            for query in ({"lat": "48.85", "lon": "2.35"}, {"lat": "95", "lon": "-100"}, {"lat": "x", "lon": "-100"}, {}):
                response = self.client.get(REVERSE_URL, query)
                self.assertEqual((response.status_code, response.json()["error"]["code"]), (400, "invalid_request"), query)
        reverse.assert_not_called()

    def test_a_point_with_no_town_is_unprocessable(self):
        with mock.patch.object(self.router, "reverse", side_effect=PlaceNotFound("No town or city was found near this point.")):
            response = self.client.get(REVERSE_URL, {"lat": "30", "lon": "-90"})

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "place_not_found")

    def test_a_failing_provider_is_a_bad_gateway(self):
        with mock.patch.object(self.router, "reverse", side_effect=ProviderError("TomTom is not answering.")):
            response = self.client.get(REVERSE_URL, {"lat": "30", "lon": "-90"})

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["error"]["code"], "reverse_unavailable")

    def test_has_its_own_rate_limit(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"reverse": "2/min"}):
            for _ in range(2):
                self.client.get(REVERSE_URL, {"lat": "30", "lon": "-90"})
            response = self.client.get(REVERSE_URL, {"lat": "30", "lon": "-90"})

        self.assertEqual((response.status_code, response.json()["error"]["code"]), (429, "rate_limited"))


class PickedPlaceTests(SimpleTestCase):
    """A place chosen from the suggestions travels with its coordinates: no geocoding."""

    def setUp(self):
        cache.clear()
        self.router = FakeRouter(errors={"Picked A": PlaceNotFound("not looked up"), "Picked B": PlaceNotFound("not looked up")})
        patcher = mock.patch("trips.views.default_providers", lambda: (self.router, FakeWeather()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, **overrides):
        return self.client.post(PREVIEW_URL, valid_body(**overrides), content_type="application/json")

    def test_the_points_replace_the_geocoding(self):
        response = self.post(
            origin="Picked A", destination="Picked B", origin_point=[30.0, -97.0], destination_point=[31.45, -97.0]
        )

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["origin"]["name"], "Picked A")
        self.assertEqual((data["origin"]["lat"], data["origin"]["lon"]), (30.0, -97.0))

    def test_a_typed_place_is_still_looked_up(self):
        response = self.post(origin="Picked A", destination="Destination")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["field"], "origin")

    def test_a_point_out_of_range_is_rejected(self):
        response = self.post(origin_point=[95.0, -97.0])

        self.assertEqual(response.status_code, 400)
        self.assertIn("origin_point", response.json()["error"]["fields"])
