from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest import TestCase

from trips.domain.risk import RiskLevel, Weather
from trips.providers.openmeteo import floor_hour
from trips.providers.base import PlaceNotFound, ProviderError, WeatherLimitReached
from trips.services import (
    HEATMAP_HOURS,
    HeatmapRequest,
    TripError,
    TripRequest,
    TripPlanner,
)

from .fakes import DESTINATION, ORIGIN, FakeRouter, FakeWeather, calm, straight_route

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
        return TripPlanner(router or FakeRouter(), weather or FakeWeather()).plan(request, now=NOW)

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

    def test_one_weather_call_covers_only_the_checkpoints_for_48_hours(self):
        weather = FakeWeather()
        plan = self.plan(weather=weather)

        self.assertEqual(len(weather.calls), 1)
        cells, start, end = weather.calls[0]
        self.assertEqual(start, datetime(2026, 12, 10, 8, 0, tzinfo=UTC))
        self.assertGreaterEqual(end, start + timedelta(hours=HEATMAP_HOURS - 1))
        # 3 routes x 5 checkpoints: the heatmap's own points are not fetched by the plan.
        self.assertEqual(cells, 15)
        self.assertGreater(len(plan.heatmap_points), 0)

    def test_heatmap_points(self):
        plan = self.plan()

        self.assertEqual(plan.heatmap_start, datetime(2026, 12, 10, 8, 0, tzinfo=UTC))
        self.assertEqual(plan.heatmap_spacing_mi, 12.5)
        self.assertEqual(len(set(plan.heatmap_points)), len(plan.heatmap_points))
        self.assertEqual({lon for _, lon in plan.heatmap_points}, {-97.0, -98.0, -99.0})

    def test_the_recommended_routes_points_come_first(self):
        routes = [straight_route(-97.0, 5000), straight_route(-98.0, 6000), straight_route(-99.0, 7000)]
        plan = self.plan(router=FakeRouter(routes=routes), weather=FakeWeather(storm_on_route_a))

        self.assertEqual(plan.recommendation.ranking, ["B", "C", "A"])
        order = []
        for _, lon in plan.heatmap_points:
            if lon not in order:
                order.append(lon)
        self.assertEqual(order, [-98.0, -99.0, -97.0])

    def test_a_long_trip_has_a_sparser_heatmap(self):
        # 3 x 1,000 miles every 12.5 miles would be ~240 cells: over the 200 limit.
        routes = [straight_route(lon, 60_000, miles=1000) for lon in (-97.0, -98.0, -99.0)]
        plan = self.plan(router=FakeRouter(routes=routes, places={"Origin": ORIGIN, "Destination": DESTINATION}))

        self.assertEqual(plan.heatmap_spacing_mi, 25.0)
        self.assertLessEqual(len(plan.heatmap_points), 200)

    def test_a_very_long_trip_every_10_miles_uses_a_coarser_grid(self):
        routes = [straight_route(lon, 80_000, miles=1500) for lon in (-97.0, -98.0, -99.0)]
        weather = FakeWeather()
        request = TripRequest("Origin", "Destination", REQUEST.departure, 20_000, interval_mi=10)
        far = FakeRouter(routes=routes)
        self.plan(router=far, weather=weather, request=request)

        # ~450 cells on the 0.1 grid, over the 400 limit; the 0.2 grid fits.
        self.assertEqual(weather.cell_degs, [0.2])
        self.assertLessEqual(weather.calls[0][0], 400)

    def test_a_short_trip_keeps_the_fine_grid(self):
        weather = FakeWeather()
        self.plan(weather=weather)
        self.assertEqual(weather.cell_degs, [0.1])

    def test_checkpoints_are_found_on_the_grid_they_were_fetched_with(self):
        routes = [straight_route(lon, 80_000, miles=1500) for lon in (-97.0, -98.0, -99.0)]
        request = TripRequest("Origin", "Destination", REQUEST.departure, 20_000, interval_mi=10)
        plan = self.plan(router=FakeRouter(routes=routes), request=request)
        self.assertTrue(all(c.level is not None for route in plan.routes for c in route.checkpoints))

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


class PreviewTripTests(TestCase):
    def test_the_first_route_is_route_a(self):
        preview = TripPlanner(FakeRouter(), FakeWeather()).preview(REQUEST)

        self.assertEqual(preview.route.id, "A")
        self.assertEqual(preview.route.distance_mi, 100)
        self.assertEqual(preview.route.arrival, REQUEST.departure + timedelta(seconds=6500))
        self.assertEqual(len(preview.route.geometry), 2)
        self.assertEqual((preview.origin, preview.destination), (ORIGIN, DESTINATION))
        self.assertEqual(set(preview.timings_ms), {"geocode", "routes"})

    def test_matches_route_a_of_the_plan(self):
        preview = TripPlanner(FakeRouter(), FakeWeather()).preview(REQUEST)
        route_a = TripPlanner(FakeRouter(), FakeWeather()).plan(REQUEST, now=NOW).routes[0]
        self.assertEqual(
            (preview.route.distance_mi, preview.route.duration_s, preview.route.geometry),
            (route_a.distance_mi, route_a.duration_s, route_a.geometry),
        )

    def test_errors_are_the_same_as_the_plans(self):
        cases = [
            (FakeRouter(errors={"Destination": PlaceNotFound("No place.")}), "place_not_found"),
            (FakeRouter(places={"Origin": ORIGIN, "Destination": ORIGIN}), "same_place"),
            (FakeRouter(route_error=ProviderError("TomTom is unavailable right now.", 503)), "provider_unavailable"),
        ]
        for router, code in cases:
            with self.subTest(code=code), self.assertRaises(TripError) as ctx:
                TripPlanner(router, FakeWeather()).preview(REQUEST)
            self.assertEqual(ctx.exception.code, code)


class PlanHeatmapTests(TestCase):
    START = datetime(2026, 12, 10, 8, 0, tzinfo=UTC)

    def chunk(self, cells, weather=None, load_lb=20_000):
        return TripPlanner(FakeRouter(), weather or FakeWeather(storm_on_route_a)).heatmap(HeatmapRequest(cells, self.START, load_lb))

    def test_risk_for_every_hour(self):
        chunk = self.chunk([(30.5, -97.0), (30.5, -98.0)])

        self.assertEqual(chunk.start, self.START)
        self.assertEqual([(c.lat, c.lon) for c in chunk.cells], [(30.5, -97.0), (30.5, -98.0)])
        stormy, quiet = chunk.cells
        self.assertEqual(len(stormy.index), HEATMAP_HOURS)
        self.assertTrue(all(v >= 0.75 for v in stormy.index))
        self.assertTrue(all(v < 0.25 for v in quiet.index))

    def test_same_values_as_the_plan_used_to_give(self):
        plan = TripPlanner(FakeRouter(), FakeWeather(storm_on_route_a)).plan(REQUEST, now=NOW)
        chunk = self.chunk(plan.heatmap_points[:30])
        self.assertEqual(len(chunk.cells), len(plan.heatmap_points[:30]))
        self.assertTrue(all(len(c.index) == HEATMAP_HOURS for c in chunk.cells))

    def test_one_request_to_the_weather_service_for_the_whole_chunk(self):
        weather = FakeWeather()
        self.chunk([(30.5 + i * 0.1, -97.0) for i in range(20)], weather)
        self.assertEqual(len(weather.calls), 1)
        _, start, end = weather.calls[0]
        self.assertEqual(end - start, timedelta(hours=HEATMAP_HOURS - 1))

    def test_points_are_snapped_and_repeats_dropped(self):
        chunk = self.chunk([(30.52, -97.01), (30.48, -96.99)])
        self.assertEqual([(c.lat, c.lon) for c in chunk.cells], [(30.5, -97.0)])

    def test_the_start_is_rounded_to_the_hour(self):
        request = HeatmapRequest([(30.5, -97.0)], self.START + timedelta(minutes=25), 20_000)
        self.assertEqual(TripPlanner(FakeRouter(), FakeWeather()).heatmap(request).start, self.START)

    def test_missing_forecast_is_none(self):
        chunk = self.chunk([(30.5, -97.0)], FakeWeather(lambda cell, when: None))
        self.assertEqual(chunk.cells[0].index, [None] * HEATMAP_HOURS)

    def test_a_cell_keeps_the_weather_and_the_risk_its_index_comes_from(self):
        def mixed(cell, when):
            from trips.domain.risk import Weather

            # Wind 40 mph (High, but Severe for a 44,000 lb load), rain and snow below every threshold.
            return Weather(wind_mph=40, rain_in_hr=0.04, snow_in_hr=0.2)

        cell = self.chunk([(30.5, -97.0)], FakeWeather(mixed), load_lb=44_000).cells[0]

        self.assertEqual(len(cell.weather), HEATMAP_HOURS)
        self.assertEqual(len(cell.risk), HEATMAP_HOURS)
        self.assertEqual((cell.weather[3].wind_mph, cell.weather[3].rain_in_hr, cell.weather[3].snow_in_hr), (40, 0.04, 0.2))
        risk = cell.risk[3]
        self.assertEqual((int(risk.wind), int(risk.rain), int(risk.snow)), (3, 0, 0))
        self.assertTrue(risk.load_rule_applied)
        self.assertEqual(int(cell.index[3] * 4), int(risk.level))

    def test_no_forecast_leaves_no_weather_and_no_risk(self):
        cell = self.chunk([(30.5, -97.0)], FakeWeather(lambda cell, when: None)).cells[0]
        self.assertEqual(cell.weather, [None] * HEATMAP_HOURS)
        self.assertEqual(cell.risk, [None] * HEATMAP_HOURS)

    def test_a_heavy_load_raises_the_risk(self):
        def gusty(cell, when):
            from trips.domain.risk import Weather

            return Weather(wind_mph=40, rain_in_hr=0, snow_in_hr=0)

        light = self.chunk([(30.5, -97.0)], FakeWeather(gusty), load_lb=10_000).cells[0].index[0]
        heavy = self.chunk([(30.5, -97.0)], FakeWeather(gusty), load_lb=44_000).cells[0].index[0]
        self.assertGreater(heavy, light)

    def test_weather_limit_is_its_own_error(self):
        weather = FakeWeather(error=WeatherLimitReached("The weather service has reached its request limit.", 429))
        with self.assertRaises(TripError) as ctx:
            self.chunk([(30.5, -97.0)], weather)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("weather_limit", 503))

    def test_weather_outage(self):
        weather = FakeWeather(error=ProviderError("Open-Meteo is unavailable right now.", 503))
        with self.assertRaises(TripError) as ctx:
            self.chunk([(30.5, -97.0)], weather)
        self.assertEqual(ctx.exception.code, "provider_unavailable")


class WeatherLimitInPlanTests(TestCase):
    def test_plan_reports_the_weather_limit(self):
        weather = FakeWeather(error=WeatherLimitReached("The weather service has reached its request limit.", 429))
        with self.assertRaises(TripError) as ctx:
            TripPlanner(FakeRouter(), weather).plan(REQUEST, now=NOW)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ("weather_limit", 503))


def long_trips(*hours: float):
    return FakeRouter(routes=[straight_route(-97.0 - i, h * 3600) for i, h in enumerate(hours)])


class RestsTests(TestCase):
    def plan(self, router, include_rests, weather=None):
        request = replace(REQUEST, include_rests=include_rests)
        return TripPlanner(router, weather or FakeWeather()).plan(request, now=NOW)

    def test_a_short_trip_needs_no_rests(self):
        route = self.plan(FakeRouter(), include_rests=True).routes[0]
        self.assertEqual((route.required_rest_s, route.rests), (0, []))
        self.assertEqual(route.duration_s, route.driving_s)

    def test_without_the_rests_the_times_are_the_driving_times(self):
        route = self.plan(long_trips(12, 13), include_rests=False).routes[0]

        self.assertEqual(route.duration_s, 12 * 3600)
        self.assertEqual(route.arrival, REQUEST.departure + timedelta(hours=12))
        self.assertEqual(route.required_rest_s, 30 * 60 + 10 * 3600)  # asked for, not taken
        self.assertEqual(route.rests, [])

    def test_with_the_rests_the_arrival_and_the_checkpoints_move_later(self):
        route = self.plan(long_trips(12, 13), include_rests=True).routes[0]

        self.assertEqual(route.driving_s, 12 * 3600)
        self.assertEqual(route.duration_s, 12 * 3600 + 30 * 60 + 10 * 3600)
        self.assertEqual(route.arrival, REQUEST.departure + timedelta(seconds=route.duration_s))
        self.assertEqual(route.checkpoints[-1].checkpoint.eta, route.arrival)
        self.assertEqual([rest.kind for rest in route.rests], ["break", "off_duty"])
        self.assertEqual(route.summary.duration_s, route.duration_s)

    def test_the_recommendation_compares_the_times_with_the_rests(self):
        # 11.5 h at the wheel crosses the 11 h limit and needs 10.5 h of rests; 10.5 h needs 30 min.
        recommendation = self.plan(long_trips(11.5, 10.5), include_rests=True).recommendation

        self.assertEqual(recommendation.route_id, "B")
        self.assertIn("11 h 00 min vs 22 h 00 min", recommendation.reason)

    def test_the_forecast_covers_the_trip_with_the_rests_even_when_they_are_not_taken(self):
        # 40 h of driving need three rests of 10 h and three breaks: the trip ends 71.5 h after
        # departure, past the 48 hours the heatmap shows. The forecast is fetched once, for the whole trip.
        weather = FakeWeather()
        self.plan(long_trips(40), include_rests=False, weather=weather)

        _, _, end = weather.calls[0]
        self.assertEqual(end, floor_hour(REQUEST.departure + timedelta(hours=71.5)))

    def test_the_weather_at_a_checkpoint_is_read_at_its_arrival_with_the_rests(self):
        def windy_after_a_day(cell, when):
            wind = 50 if when >= REQUEST.departure + timedelta(hours=20) else 5
            return Weather(wind_mph=wind, rain_in_hr=0, snow_in_hr=0)

        routes = long_trips(12)
        calm_end = self.plan(routes, False, FakeWeather(windy_after_a_day)).routes[0]
        late_end = self.plan(routes, True, FakeWeather(windy_after_a_day)).routes[0]

        self.assertEqual(calm_end.checkpoints[-1].weather.wind_mph, 5)  # 12 h: before the wind
        self.assertEqual(late_end.checkpoints[-1].weather.wind_mph, 50)  # 22.5 h: in the wind

    def test_the_preview_includes_the_rests_when_asked(self):
        preview = TripPlanner(long_trips(12), FakeWeather()).preview(replace(REQUEST, include_rests=True))
        self.assertEqual(preview.route.duration_s, 12 * 3600 + 30 * 60 + 10 * 3600)
