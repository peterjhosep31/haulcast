from unittest import TestCase

from trips.domain.risk import (
    RiskLevel,
    Weather,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
    classify_wind_with_load,
    risk_index,
)

L, M, H, S, NT = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


class ClassifyWindTests(TestCase):
    def test_boundaries(self):
        cases = [
            (0, L), (24.9, L),
            (25, M), (34, M), (34.9, M),
            (35, H), (44.9, H),
            (45, S), (54.9, S),
            (55, NT), (80, NT),
        ]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph), expected)


class ClassifyRainTests(TestCase):
    def test_boundaries(self):
        cases = [
            (0, L), (0.09, L),
            (0.10, M), (0.24, M),
            (0.25, H), (0.49, H),
            (0.50, S), (1.00, S),
            (1.01, NT),
        ]
        for in_hr, expected in cases:
            with self.subTest(in_hr=in_hr):
                self.assertEqual(classify_rain(in_hr), expected)


class ClassifySnowTests(TestCase):
    def test_boundaries(self):
        cases = [
            (0, L), (0.49, L),
            (0.5, M), (0.99, M),
            (1.0, H), (1.99, H),
            (2.0, S), (3.0, S),
            (3.01, NT),
        ]
        for in_hr, expected in cases:
            with self.subTest(in_hr=in_hr):
                self.assertEqual(classify_snow(in_hr), expected)


class LoadRuleTests(TestCase):
    def test_wind_55_is_no_travel_for_any_load(self):
        self.assertEqual(classify_wind_with_load(55, 0), (NT, False))

    def test_wind_45_to_54_over_30000_lb_is_no_travel(self):
        self.assertEqual(classify_wind_with_load(45, 30_001), (NT, True))
        self.assertEqual(classify_wind_with_load(54.9, 45_000), (NT, True))

    def test_wind_45_to_54_at_or_below_30000_lb_stays_severe(self):
        self.assertEqual(classify_wind_with_load(50, 30_000), (S, False))

    def test_wind_35_to_44_over_40000_lb_is_severe(self):
        self.assertEqual(classify_wind_with_load(35, 40_001), (S, True))
        self.assertEqual(classify_wind_with_load(44.9, 80_000), (S, True))

    def test_wind_35_to_44_at_or_below_40000_lb_stays_high(self):
        self.assertEqual(classify_wind_with_load(40, 40_000), (H, False))

    def test_heavy_load_does_not_change_calm_wind(self):
        self.assertEqual(classify_wind_with_load(34.9, 80_000), (M, False))


class AssessTests(TestCase):
    def test_level_is_worst_condition(self):
        result = assess(Weather(wind_mph=26, rain_in_hr=0.3, snow_in_hr=2.5), load_lb=10_000)
        self.assertEqual((result.wind, result.rain, result.snow), (M, H, S))
        self.assertEqual(result.level, S)

    def test_load_rule_can_be_the_worst_condition(self):
        result = assess(Weather(wind_mph=46, rain_in_hr=0.0, snow_in_hr=0.0), load_lb=35_000)
        self.assertEqual(result.level, NT)
        self.assertTrue(result.load_rule_applied)

    def test_calm_weather_is_low(self):
        result = assess(Weather(wind_mph=5, rain_in_hr=0, snow_in_hr=0), load_lb=80_000)
        self.assertEqual(result.level, L)
        self.assertFalse(result.load_rule_applied)

    def test_labels(self):
        self.assertEqual(NT.label, "No Travel")
        self.assertEqual(M.label, "Moderate")


class GustTests(TestCase):
    def gusty(self, wind=20.0, gust=50.0):
        return Weather(wind_mph=wind, rain_in_hr=0, snow_in_hr=0, gust_mph=gust)

    def test_gusts_are_ignored_unless_asked_for(self):
        assessment = assess(self.gusty(), 10_000)
        self.assertEqual((assessment.wind, assessment.level), (L, L))
        self.assertEqual(risk_index(self.gusty(), 10_000), risk_index(self.gusty(gust=None), 10_000))

    def test_a_stronger_gust_counts_as_the_wind(self):
        self.assertEqual(assess(self.gusty(gust=50), 10_000, use_gusts=True).wind, S)
        self.assertEqual(assess(self.gusty(gust=60), 10_000, use_gusts=True).wind, NT)
        self.assertEqual(assess(self.gusty(gust=30), 10_000, use_gusts=True).wind, M)

    def test_a_gust_never_lowers_the_wind(self):
        self.assertEqual(assess(self.gusty(wind=50, gust=30), 10_000, use_gusts=True).wind, S)

    def test_no_gust_in_the_forecast_falls_back_to_the_wind(self):
        self.assertEqual(assess(self.gusty(wind=40, gust=None), 10_000, use_gusts=True).wind, H)

    def test_the_load_rules_read_the_gust_too(self):
        heavy = assess(self.gusty(gust=50), 35_000, use_gusts=True)
        self.assertEqual((heavy.wind, heavy.load_rule_applied), (NT, True))
        light = assess(self.gusty(gust=50), 25_000, use_gusts=True)
        self.assertEqual((light.wind, light.load_rule_applied), (S, False))

    def test_the_index_still_matches_the_level(self):
        for gust in (10, 26, 36, 46, 56, 70):
            weather = self.gusty(wind=10, gust=gust)
            level = assess(weather, 35_000, use_gusts=True).level
            self.assertEqual(int(risk_index(weather, 35_000, use_gusts=True) * 4), min(level, 4), gust)


class RiskIndexTests(TestCase):
    def test_breakpoints_mark_each_level(self):
        cases = [
            (Weather(0, 0, 0), 0.0),
            (Weather(12.5, 0, 0), 0.125),
            (Weather(25, 0, 0), 0.25),
            (Weather(0, 0.25, 0), 0.5),
            (Weather(0, 0, 2.0), 0.75),
            (Weather(55, 0, 0), 1.0),
            (Weather(0, 1.01, 0), 1.0),
        ]
        for weather, expected in cases:
            with self.subTest(weather=weather):
                self.assertAlmostEqual(risk_index(weather, load_lb=10_000), expected)

    def test_table_edge_stays_in_its_level(self):
        # Rain of exactly 1.00 in/hr is Severe, not No Travel.
        self.assertLess(risk_index(Weather(0, 1.0, 0), 0), 1.0)

    def test_load_rules_raise_the_index(self):
        self.assertEqual(risk_index(Weather(40, 0, 0), 45_000), 0.75)
        self.assertEqual(risk_index(Weather(50, 0, 0), 35_000), 1.0)

    def test_worst_condition_wins(self):
        self.assertAlmostEqual(risk_index(Weather(25, 0, 2.0), 0), 0.75)

    def test_always_matches_the_risk_level(self):
        """floor(index * 4) is the level, before and after rounding to 2 decimals."""
        for load in (10_000, 30_001, 40_001):
            for wind in range(0, 70, 1):
                for rain in (0, 0.05, 0.1, 0.249, 0.25, 0.5, 0.99, 1.0, 1.01):
                    for snow in (0, 0.49, 0.5, 2.0, 3.0, 3.01):
                        weather = Weather(wind, rain, snow)
                        level = assess(weather, load).level
                        index = risk_index(weather, load)
                        self.assertEqual(int(index * 4), level, weather)
                        self.assertEqual(int(round(index, 2) * 4), level, weather)
