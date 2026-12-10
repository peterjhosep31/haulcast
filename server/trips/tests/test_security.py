import logging
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.throttling import ScopedRateThrottle

from .fakes import FakeRouter, FakeWeather

SERVER_DIR = Path(__file__).resolve().parents[2]
ORIGIN = "https://app.example"
HEALTH = "/api/health/"
PLAN = "/api/trips/plan/"
HEATMAP = "/api/trips/heatmap/"


def start_settings(code: str, **env) -> subprocess.CompletedProcess:
    """Run `code` in a fresh process (settings are read once, at start) with only `env` set."""
    base = {"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1", "DJANGO_ENV_FILE": os.devnull}
    return subprocess.run(
        [sys.executable, "-c", code], cwd=SERVER_DIR, env={**base, **env}, capture_output=True, text=True
    )


def trip_body(**overrides):
    body = {
        "origin": "Origin",
        "destination": "Destination",
        "departure": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_lb": 40_000,
        "interval_mi": 25,
    }
    return {**body, **overrides}


class ResponseHeaderTests(SimpleTestCase):
    def test_answers_may_not_load_or_be_framed_or_sniffed(self):
        response = self.client.get(HEALTH)

        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        csp = response["Content-Security-Policy"]
        self.assertIn("default-src 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)

    def test_errors_carry_the_same_headers(self):
        response = self.client.post(PLAN, {}, content_type="application/json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("Content-Security-Policy", response)


@override_settings(CORS_ALLOWED_ORIGINS=[ORIGIN])
class CorsTests(SimpleTestCase):
    def test_the_app_origin_may_read_answers(self):
        response = self.client.get(HEALTH, headers={"Origin": ORIGIN})
        self.assertEqual(response["Access-Control-Allow-Origin"], ORIGIN)
        self.assertNotIn("Access-Control-Allow-Credentials", response)

    def test_another_site_may_not(self):
        for origin in ("https://evil.example", "null", "http://app.example"):
            with self.subTest(origin=origin):
                response = self.client.get(HEALTH, headers={"Origin": origin})
                self.assertNotIn("Access-Control-Allow-Origin", response)

    def test_a_preflight_allows_only_what_the_app_sends(self):
        response = self.client.options(
            PLAN,
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(response["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(set(response["Access-Control-Allow-Methods"].split(", ")), {"GET", "POST", "OPTIONS"})
        self.assertEqual(response["Access-Control-Allow-Headers"], "content-type")

    def test_other_headers_and_methods_are_refused_in_a_preflight(self):
        response = self.client.options(
            PLAN,
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        self.assertNotIn("DELETE", response.get("Access-Control-Allow-Methods", ""))
        self.assertNotIn("authorization", response.get("Access-Control-Allow-Headers", ""))


class RateLimitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        patcher = mock.patch("trips.views.default_providers", lambda: (FakeRouter(), FakeWeather()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def requests_until_limited(self, forwarded_for, rate="2/min"):
        """How many requests get through when each one claims a different address."""
        allowed = 0
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"plan": rate}):
            for attempt, claimed in enumerate(forwarded_for):
                response = self.client.post(
                    PLAN,
                    trip_body(),
                    content_type="application/json",
                    headers={"X-Forwarded-For": claimed},
                )
                if response.status_code == 429:
                    return allowed
                allowed += 1
        return allowed

    def rest_framework(self, proxies):
        return override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": proxies})

    def test_a_made_up_forwarded_address_does_not_buy_more_requests(self):
        with self.rest_framework(0):
            allowed = self.requests_until_limited([f"203.0.113.{n}" for n in range(1, 9)])
        self.assertEqual(allowed, 2)

    def test_behind_one_proxy_only_the_address_it_added_counts(self):
        # The proxy appends the address it saw; whatever the client wrote before it is not trusted.
        with self.rest_framework(1):
            allowed = self.requests_until_limited([f"{n}.{n}.{n}.{n}, 198.51.100.7" for n in range(1, 9)])
        self.assertEqual(allowed, 2)

    def test_each_endpoint_counts_on_its_own(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"plan": "1/min", "suggest": "5/min"}):
            self.client.post(PLAN, trip_body(), content_type="application/json")
            limited = self.client.post(PLAN, trip_body(), content_type="application/json")
            suggest = self.client.get("/api/places/suggest/?q=Den")
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(suggest.status_code, 200)

    def test_the_uptime_check_is_never_limited(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {}):
            statuses = {self.client.get(HEALTH).status_code for _ in range(5)}
        self.assertEqual(statuses, {200})


class InputLimitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        patcher = mock.patch("trips.views.default_providers", lambda: (FakeRouter(), FakeWeather()))
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, url, body):
        return self.client.post(url, body, content_type="application/json")

    def test_points_outside_north_america_are_refused(self):
        for point in ([48.85, 2.35], [-33.9, 151.2], [0, 0], [91, -100]):
            with self.subTest(point=point):
                response = self.post(PLAN, trip_body(origin_point=point))
                self.assertEqual(response.status_code, 400)
                self.assertIn("origin_point", response.json()["error"]["fields"])

    def test_a_point_in_north_america_is_accepted(self):
        for point in ([41.14, -104.82], [21.3, -157.9], [64.8, -147.7], [45.5, -73.6]):
            with self.subTest(point=point):
                self.assertEqual(self.post(PLAN, trip_body(origin_point=point)).status_code, 200)

    def test_a_point_that_is_not_a_pair_is_a_validation_error_not_a_crash(self):
        for point in ([41.1], [41.1, -104.8, 5], [], "41,-104", None, [None, None], ["a", "b"], ["nan", "nan"]):
            with self.subTest(point=point):
                response = self.post(PLAN, trip_body(origin_point=point))
                self.assertEqual(response.status_code, 400, response.content)

    def test_heatmap_cells_must_be_pairs_in_north_america(self):
        start = timezone.now().replace(minute=0, second=0, microsecond=0).isoformat()
        for cells in ([[48.85, 2.35]], [[41.1, -104.8, 3]], [[41.1]], [["x", "y"]]):
            with self.subTest(cells=cells):
                response = self.post(HEATMAP, {"cells": cells, "start": start, "load_lb": 40_000})
                self.assertEqual(response.status_code, 400, response.content)

    def test_a_huge_body_is_refused_before_it_is_read(self):
        body = trip_body(origin="x" * (settings.DATA_UPLOAD_MAX_MEMORY_SIZE + 1))
        self.assertEqual(self.post(PLAN, body).status_code, 400)


class SafeStartTests(SimpleTestCase):
    """The settings are read when Django starts, so they are tried in a fresh process."""

    def settings_error(self, **env):
        result = start_settings("import config.settings", **env)
        return result.returncode, result.stderr

    def test_nothing_set_is_production_and_it_needs_a_secret_key(self):
        code, error = self.settings_error()
        self.assertNotEqual(code, 0)
        self.assertIn("DJANGO_SECRET_KEY", error)

    def test_a_secret_key_is_enough_for_production(self):
        self.assertEqual(self.settings_error(DJANGO_SECRET_KEY="k" * 64)[0], 0)

    def test_debug_is_an_explicit_choice_for_development(self):
        self.assertEqual(self.settings_error(DJANGO_DEBUG="true")[0], 0)

    def test_production_requires_https(self):
        probe = (
            "import config.settings as s; "
            "assert s.DEBUG is False and s.SECURE_SSL_REDIRECT is True and s.SECURE_HSTS_SECONDS >= 31536000; "
            "assert s.SECURE_PROXY_SSL_HEADER == ('HTTP_X_FORWARDED_PROTO', 'https')"
        )
        result = start_settings(probe, DJANGO_SECRET_KEY="k" * 64)
        self.assertEqual(result.returncode, 0, result.stderr)


class KeyNeverLoggedTests(SimpleTestCase):
    def test_the_http_client_does_not_log_request_urls(self):
        # TomTom's key travels in the URL, and httpx writes every URL at INFO level.
        for name in ("httpx", "httpcore"):
            self.assertGreaterEqual(logging.getLogger(name).getEffectiveLevel(), logging.WARNING)


class RenderHostTests(SimpleTestCase):
    SETTINGS = "import os; os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; from django.conf import settings; print(settings.ALLOWED_HOSTS)"

    def test_the_host_render_gives_the_service_is_allowed(self):
        result = start_settings(
            self.SETTINGS, DJANGO_SECRET_KEY="x", RENDER_EXTERNAL_HOSTNAME="haulcast-api.onrender.com"
        )
        self.assertIn("haulcast-api.onrender.com", result.stdout, result.stderr)

    def test_without_it_only_the_configured_hosts_are_allowed(self):
        result = start_settings(self.SETTINGS, DJANGO_SECRET_KEY="x")
        self.assertNotIn("onrender", result.stdout, result.stderr)
