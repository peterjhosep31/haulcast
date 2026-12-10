from datetime import UTC, datetime, timedelta
from unittest import TestCase

from trips.domain.risk import RiskLevel, Weather
from trips.providers.base import PlaceNotFound, ProviderError
from trips.services import HEATMAP_HOURS, TripError, TripRequest, plan_trip

from .fakes import ORIGIN, FakeRouter, FakeWeather, calm, straight_route

NOW = datetime(2026, 12, 10, 8, 20, tzinfo=UTC)
REQUEST = TripRequest(
    origin="Origin",
    destination="Destination",
    departure=NOW + timedelta(hours=2),
    load_lb=20_000,
    interval_mi=25,
)


def storm_on_route_a(cell, when):
    """Severe wind (50 mph) on longitude -97 (route A), calm elsewhere."""
    if cell[1] == -97.0:
        return Weather(wind_mph=50, rain_in_hr=0, snow_in_hr=0)
    return calm(cell, when)


class PlanTripTests(TestCase):
    def plan(self, router=None, weather=None, request=REQUEST):
        return plan_trip(request, router or FakeRouter(), weather or FakeWeather(), now=NOW)

    def test_three_routes_with_ids(self):
        plan = self.plan()
        self.assertEqual([r.id for r in plan.routes], ["A", "B", "C"])
        self.assertEqual(plan.origin, ORIGIN)

    def test_checkpoints_use_the_requested_interval(self):
        route = self.plan().routes[0]
        self.assertEqual([round(c.checkpoint.distance_mi) for c in route.checkpoints], [0, 25, 50, 75, 100])
        self.assertEqual(route.checkpoints[0].checkpoint.eta, REQUEST.departure)

    def test_storm_makes_the_fastest_route_lose(self):
        routes = [straight_route(-97.0, 5000), straight_route(-98.0, 6000), straight_route(-99.0, 7000)]
        plan = self.plan(router=FakeRouter(routes=routes), weather=FakeWeather(storm_on_route_a))

        self.assertEqual(plan.routes[0].summary.max_level, RiskLevel.SEVERE)
        self.assertEqual(plan.recommendation.route_id, "B")
        self.assertEqual(plan.recommendation.ranking, ["B", "C", "A"])
        # The reason compares the winner with the runner-up (C, also calm).
        self.assertEqual(plan.recommendation.criterion, "duration")

    def test_calm_weather_recommends_fastest(self):
        plan = self.plan()
        self.assertEqual(plan.recommendation.route_id, "B")
        self.assertEqual(plan.recommendation.criterion, "duration")

    def test_missing_forecast_leaves_checkpoints_unknown(self):
        def no_data_on_c(cell, when):
            return None if cell[1] == -99.0 else calm(cell, when)

        route_c = self.plan(weather=FakeWeather(no_data_on_c)).routes[2]
        self.assertTrue(all(c.level is None for c in route_c.checkpoints))
        self.assertAlmostEqual(route_c.summary.unknown_mi, 100, delta=0.5)

    def test_one_weather_call_covers_checkpoints_heatmap_and_48_hours(self):
        weather = FakeWeather()
        self.plan(weather=weather)

        self.assertEqual(len(weather.calls), 1)
        _, start, end = weather.calls[0]
        self.assertEqual(start, datetime(2026, 12, 10, 8, 0, tzinfo=UTC))
        self.assertGreaterEqual(end, start + timedelta(hours=HEATMAP_HOURS - 1))

    def test_heatmap(self):
        plan = self.plan(weather=FakeWeather(storm_on_route_a))
        cells = plan.heatmap_cells

        self.assertEqual(plan.heatmap_start, datetime(2026, 12, 10, 8, 0, tzinfo=UTC))
        self.assertEqual(len({(c.lat, c.lon) for c in cells}), len(cells))
        self.assertTrue(all(len(c.index) == HEATMAP_HOURS for c in cells))
        stormy = [c for c in cells if c.lon == -97.0]
        calm_cells = [c for c in cells if c.lon != -97.0]
        self.assertTrue(stormy and all(v >= 0.75 for c in stormy for v in c.index))
        self.assertTrue(all(v < 0.25 for c in calm_cells for v in c.index))

    def test_geometry_is_simplified_for_drawing(self):
        route = self.plan().routes[0]
        # A straight 101-point line needs only its two ends.
        self.assertEqual(len(route.geometry), 2)

    def test_timings_are_recorded(self):
        self.assertEqual(set(self.plan().timings_ms), {"geocode", "routes", "domain", "weather"})

    def test_same_place(self):
        router = FakeRouter(places={"Origin": ORIGIN, "Destination": ORIGIN})
        with self.assertRaises(TripError) as ctx:
            self.plan(router=router)
        self.assertEqual(ctx.exception.code, "same_place")

    def test_place_not_found_names_the_field(self):
        router = FakeRouter(errors={"Destination": PlaceNotFound('No place found for "Destination".')})
        with self.assertRaises(TripError) as ctx:
            self.plan(router=router)
        self.assertEqual((ctx.exception.code, ctx.exception.field, ctx.exception.status),
                         ("place_not_found", "destination", 422))

    def test_provider_outage(self):
        router = FakeRouter(route_error=ProviderError("TomTom is unavailable right now.", 503))
        with self.assertRaises(TripError) as ctx:
            self.plan(router=router)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("provider_unavailable", 502))

    def test_rejected_key_is_not_shown_to_the_user(self):
        router = FakeRouter(route_error=ProviderError("TomTom rejected the API key.", 403))
        with self.assertRaises(TripError) as ctx, self.assertLogs("trips.services", "ERROR"):
            self.plan(router=router)
        self.assertNotIn("key", ctx.exception.message)

    def test_weather_outage(self):
        weather = FakeWeather(error=ProviderError("Open-Meteo is unavailable right now.", 503))
        with self.assertRaises(TripError) as ctx:
            self.plan(weather=weather)
        self.assertEqual(ctx.exception.code, "provider_unavailable")

    def test_no_routes(self):
        with self.assertRaises(TripError) as ctx:
            self.plan(router=FakeRouter(routes=[]))
        self.assertEqual(ctx.exception.code, "no_route")
