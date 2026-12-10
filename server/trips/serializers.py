"""Request validation and response shapes for the trips API."""

from datetime import UTC, datetime, timedelta
from typing import Any

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers

from .domain.checkpoints import RestStop
from .domain.recommendation import AssessedCheckpoint, RouteSummary
from .domain.risk import RiskLevel
from .domain.truck import STANDARD_TRUCK
from .services import (
    HEATMAP_HOURS,
    MAX_HEATMAP_CHUNK,
    HeatmapCell,
    HeatmapChunk,
    HeatmapRequest,
    PlannedRoute,
    TripPlan,
    TripPreview,
    TripRequest,
)

# The load alone can go up to the legal gross limit, so the rules can be tried
# with very heavy loads; a load that makes the truck overweight is flagged in
# the response (`overweight`), not rejected.
MAX_LOAD_LB = STANDARD_TRUCK.legal_gross_limit_lb
INTERVALS_MI = (10, 25, 50)
# North America, from Puerto Rico and Hawaii to the Arctic coast (the geocoder is limited to the US and Canada).
MIN_LAT, MAX_LAT = 14.0, 75.0
MIN_LON, MAX_LON = -180.0, -50.0
DEPARTURE_GRACE = timedelta(minutes=5)
MAX_DEPARTURE_AHEAD = timedelta(days=7)
# A heatmap chunk belongs to a plan made moments ago: its start is the current hour.
MAX_HEATMAP_START_AGE = timedelta(hours=3)


class AwareDateTimeField(serializers.DateTimeField):
    """An ISO 8601 date-time that must state its time zone.

    A naive time would be read as UTC and could shift every ETA by hours.
    """

    default_error_messages = {
        "naive": "Include a time zone, e.g. 2026-12-11T14:00:00Z or 2026-12-11T08:00:00-06:00.",
    }

    def to_internal_value(self, value):
        if isinstance(value, str):
            parsed = parse_datetime(value.strip())
            if parsed is not None and parsed.tzinfo is None:
                self.fail("naive")
        return super().to_internal_value(value)


class PointField(serializers.ListField):
    """A [latitude, longitude] pair in North America, where the routing provider covers.

    A point elsewhere could only spend the providers' quota on an answer that
    cannot be used, so it is refused here.
    """

    def __init__(self, **kwargs):
        super().__init__(child=serializers.FloatField(), min_length=2, max_length=2, **kwargs)

    def to_internal_value(self, data):
        values = super().to_internal_value(data)
        # The length is also a field rule, but that runs after this: check it before unpacking.
        if len(values) == 2:
            lat, lon = values
            if MIN_LAT <= lat <= MAX_LAT and MIN_LON <= lon <= MAX_LON:
                return (lat, lon)
        raise serializers.ValidationError("The point must be in North America as [latitude, longitude].")


class ReverseQuerySerializer(serializers.Serializer):
    """A point picked on the map: it has to be where the routing provider covers."""

    lat = serializers.FloatField(min_value=MIN_LAT, max_value=MAX_LAT)
    lon = serializers.FloatField(min_value=MIN_LON, max_value=MAX_LON)


class TripRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    origin_point = PointField(required=False)
    destination_point = PointField(required=False)
    departure = AwareDateTimeField()
    load_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=INTERVALS_MI)
    include_rests = serializers.BooleanField(required=False, default=False)
    include_gusts = serializers.BooleanField(required=False, default=False)

    def validate_departure(self, value: datetime) -> datetime:
        now = timezone.now()
        if value < now - DEPARTURE_GRACE:
            raise serializers.ValidationError("Departure cannot be in the past.")
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError("Departure must be within the next 7 days.")
        return value

    def to_trip_request(self) -> TripRequest:
        data = self.validated_data
        return TripRequest(
            origin=data["origin"],
            destination=data["destination"],
            departure=data["departure"].astimezone(UTC),
            load_lb=data["load_lb"],
            interval_mi=data["interval_mi"],
            origin_point=data.get("origin_point"),
            destination_point=data.get("destination_point"),
            include_rests=data["include_rests"],
            include_gusts=data["include_gusts"],
        )


class HeatmapRequestSerializer(serializers.Serializer):
    """A few of the points a plan listed, to get their 0-48 h risk."""

    cells = serializers.ListField(child=PointField(), min_length=1, max_length=MAX_HEATMAP_CHUNK)
    start = AwareDateTimeField()
    load_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)
    include_gusts = serializers.BooleanField(required=False, default=False)

    def validate_start(self, value: datetime) -> datetime:
        age = timezone.now() - value
        if not -timedelta(hours=1) <= age <= MAX_HEATMAP_START_AGE:
            raise serializers.ValidationError("The start must be the current hour of the plan.")
        return value

    def to_heatmap_request(self) -> HeatmapRequest:
        data = self.validated_data
        return HeatmapRequest(
            cells=data["cells"],
            start=data["start"].astimezone(UTC),
            load_lb=data["load_lb"],
            include_gusts=data["include_gusts"],
        )


def preview_to_dict(preview: TripPreview) -> dict[str, Any]:
    route = preview.route
    return {
        "origin": _place(preview.origin),
        "destination": _place(preview.destination),
        "departure": _iso(preview.request.departure),
        "route": {
            "id": route.id,
            "distance_mi": round(route.distance_mi, 1),
            "duration_s": round(route.duration_s),
            "arrival": _iso(route.arrival),
            "geometry": [[round(lon, 5), round(lat, 5)] for lat, lon in route.geometry],
        },
    }


def heatmap_to_dict(chunk: HeatmapChunk) -> dict[str, Any]:
    return {
        "start": _iso(chunk.start),
        "hours": HEATMAP_HOURS,
        "cells": [_heatmap_cell(cell) for cell in chunk.cells],
    }


def _heatmap_cell(cell: HeatmapCell) -> dict[str, Any]:
    """One point with a list per quantity, one value per hour: compact, and null without a forecast.

    The numbers are rounded as a checkpoint's are, so the map shows the same weather in both.
    """
    weather, risk = cell.weather, cell.risk
    return {
        "lat": cell.lat,
        "lon": cell.lon,
        "index": cell.index,
        "wind_mph": [None if w is None else round(w.wind_mph, 1) for w in weather],
        "gust_mph": [None if w is None or w.gust_mph is None else round(w.gust_mph, 1) for w in weather],
        "rain_in_hr": [None if w is None else round(w.rain_in_hr, 2) for w in weather],
        "snow_in_hr": [None if w is None else round(w.snow_in_hr, 2) for w in weather],
        "wind_level": [None if r is None else int(r.wind) for r in risk],
        "rain_level": [None if r is None else int(r.rain) for r in risk],
        "snow_level": [None if r is None else int(r.snow) for r in risk],
        "load_rule": [bool(r and r.load_rule_applied) for r in risk],
    }


def plan_to_dict(plan: TripPlan) -> dict[str, Any]:
    request = plan.request
    return {
        "origin": _place(plan.origin),
        "destination": _place(plan.destination),
        "departure": _iso(request.departure),
        "load_lb": request.load_lb,
        "gross_weight_lb": STANDARD_TRUCK.gross_weight_lb(request.load_lb),
        "overweight": STANDARD_TRUCK.is_overweight(request.load_lb),
        "max_legal_load_lb": STANDARD_TRUCK.max_legal_load_lb,
        "interval_mi": request.interval_mi,
        "include_rests": request.include_rests,
        "include_gusts": request.include_gusts,
        "risk_levels": [
            {"value": int(level), "key": _level_key(level), "label": level.label} for level in RiskLevel
        ],
        "routes": [_route(route) for route in plan.routes],
        "recommendation": {
            "route_id": plan.recommendation.route_id,
            "criterion": plan.recommendation.criterion.value,
            "reason": plan.recommendation.reason,
            "ranking": plan.recommendation.ranking,
            "excluded": plan.recommendation.excluded,
        },
        # Where the heatmap has points; their values come from /api/trips/heatmap/.
        "heatmap": {
            "start": _iso(plan.heatmap_start),
            "hours": HEATMAP_HOURS if plan.heatmap_points else 0,
            "spacing_mi": plan.heatmap_spacing_mi,
            "cells": [{"lat": lat, "lon": lon} for lat, lon in plan.heatmap_points],
        },
    }


def server_timing(timings_ms: dict[str, float]) -> str:
    return ", ".join(f"{name};dur={ms:.0f}" for name, ms in timings_ms.items())


def _route(route: PlannedRoute) -> dict[str, Any]:
    return {
        "id": route.id,
        "forced": route.forced,
        "distance_mi": round(route.distance_mi, 1),
        "duration_s": round(route.duration_s),
        "driving_s": round(route.driving_s),
        "required_rest_s": round(route.required_rest_s),
        "rests": [_rest(rest) for rest in route.rests],
        "arrival": _iso(route.arrival),
        # GeoJSON order: [lon, lat].
        "geometry": [[round(lon, 5), round(lat, 5)] for lat, lon in route.geometry],
        "summary": _summary(route.summary),
        "checkpoints": [_checkpoint(c) for c in route.checkpoints],
    }


def _rest(rest: RestStop) -> dict[str, Any]:
    return {
        "kind": rest.kind.value,
        "mile": round(rest.distance_mi, 1),
        "lat": round(rest.lat, 5),
        "lon": round(rest.lon, 5),
        "start": _iso(rest.start),
        "end": _iso(rest.end),
    }


def _summary(summary: RouteSummary) -> dict[str, Any]:
    return {
        "miles_by_level": {_level_key(level): round(mi, 1) for level, mi in summary.miles_by_level.items()},
        "unknown_mi": round(summary.unknown_mi, 1),
        "average_risk": None if summary.average_risk is None else round(summary.average_risk, 2),
        "max_level": None if summary.max_level is None else int(summary.max_level),
        "has_no_travel": summary.has_no_travel,
    }


def _checkpoint(assessed: AssessedCheckpoint) -> dict[str, Any]:
    checkpoint, weather, risk = assessed.checkpoint, assessed.weather, assessed.risk
    return {
        "index": checkpoint.index,
        "mile": round(checkpoint.distance_mi, 1),
        "lat": round(checkpoint.lat, 5),
        "lon": round(checkpoint.lon, 5),
        "eta": _iso(checkpoint.eta),
        "level": None if risk is None else int(risk.level),
        "weather": None if weather is None else {
            "wind_mph": round(weather.wind_mph, 1),
            "gust_mph": None if weather.gust_mph is None else round(weather.gust_mph, 1),
            "rain_in_hr": round(weather.rain_in_hr, 2),
            "snow_in_hr": round(weather.snow_in_hr, 2),
        },
        "factors": None if risk is None else {
            "wind": int(risk.wind),
            "rain": int(risk.rain),
            "snow": int(risk.snow),
        },
        "load_rule_applied": bool(risk and risk.load_rule_applied),
    }


def _place(place) -> dict[str, Any]:
    return {"name": place.name, "lat": round(place.lat, 5), "lon": round(place.lon, 5)}


def _level_key(level: RiskLevel) -> str:
    return level.name.lower()


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
