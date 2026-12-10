from unittest import TestCase

from trips.domain.risk import (
    RiskLevel,
    Weather,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
    classify_wind_with_load,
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
