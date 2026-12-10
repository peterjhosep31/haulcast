from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase
from django.utils import timezone

from trips.providers.base import PlaceNotFound, ProviderError
from trips.views import PlanRateThrottle

from .fakes import FakeRouter, FakeWeather

URL = "/api/trips/plan/"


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

    def test_plan(self):
        response = self.post(valid_body())

        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(
            set(data),
            {"origin", "destination", "departure", "load_lb", "gross_weight_lb", "overweight",
             "max_legal_load_lb", "interval_mi", "risk_levels", "routes", "recommendation", "heatmap"},
        )
        self.assertEqual((data["gross_weight_lb"], data["overweight"]), (75_000, False))
        self.assertEqual([r["id"] for r in data["routes"]], ["A", "B", "C"])
        self.assertEqual(data["risk_levels"][4], {"value": 4, "key": "no_travel", "label": "No Travel"})
        self.assertEqual(data["recommendation"]["route_id"], "B")
        self.assertEqual(data["heatmap"]["hours"], 49)

        route = data["routes"][0]
        self.assertEqual(route["geometry"][0], [-97.0, 30.0])  # GeoJSON order: [lon, lat]
        self.assertEqual(
            set(route["summary"]["miles_by_level"]), {"low", "moderate", "high", "severe", "no_travel"}
        )
        checkpoint = route["checkpoints"][1]
        self.assertEqual(checkpoint["mile"], 25.0)
        self.assertEqual(checkpoint["level"], 0)
        self.assertTrue(checkpoint["eta"].endswith("Z"))
        self.assertEqual(set(checkpoint["weather"]), {"wind_mph", "rain_in_hr", "snow_in_hr"})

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
        with mock.patch.object(PlanRateThrottle, "THROTTLE_RATES", {"plan": "2/min"}):
            self.post(valid_body())
            self.post(valid_body())
            response = self.post(valid_body())
        self.assertError(response, 429, "rate_limited")
        self.assertIn("Retry-After", response)
