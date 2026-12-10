import logging

from django.utils import timezone
from rest_framework import exceptions
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .providers.base import ProviderError
from .serializers import (
    HeatmapRequestSerializer,
    TripRequestSerializer,
    heatmap_to_dict,
    plan_to_dict,
    preview_to_dict,
    server_timing,
)
from .services import TripError, default_providers, plan_heatmap, plan_trip, preview_trip

logger = logging.getLogger(__name__)

WEATHER_LIMIT = "weather_limit"


class PlanRateThrottle(AnonRateThrottle):
    scope = "plan"


class PreviewRateThrottle(AnonRateThrottle):
    scope = "preview"


class HeatmapRateThrottle(AnonRateThrottle):
    scope = "heatmap"


class SuggestRateThrottle(AnonRateThrottle):
    scope = "suggest"


@api_view(["GET"])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


MAX_SUGGEST_QUERY = 100


@api_view(["GET"])
@throttle_classes([SuggestRateThrottle])
def suggest(request: Request) -> Response:
    """Cities that match what the user has typed so far, for the origin and destination fields."""
    query = " ".join(request.query_params.get("q", "").split())[:MAX_SUGGEST_QUERY]

    providers = _providers()
    if isinstance(providers, Response):
        return providers
    router, _ = providers

    try:
        places = router.suggest(query)
    except ProviderError as error:
        return _error("suggest_unavailable", error.message, 502)

    return Response({"suggestions": [{"label": p.name, "lat": p.lat, "lon": p.lon} for p in places]})


@api_view(["POST"])
@throttle_classes([PreviewRateThrottle])
def preview(request: Request) -> Response:
    """The provider's best route, quickly: the map shows it while `plan` is still working."""
    serializer = TripRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    providers = _providers()
    if isinstance(providers, Response):
        return providers
    router, _ = providers

    try:
        trip_preview = preview_trip(serializer.to_trip_request(), router)
    except TripError as error:
        return _error(error.code, error.message, error.status, field=error.field)

    response = Response(preview_to_dict(trip_preview))
    response["Server-Timing"] = server_timing(trip_preview.timings_ms)
    return response


@api_view(["POST"])
@throttle_classes([PlanRateThrottle])
def plan(request: Request) -> Response:
    serializer = TripRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    providers = _providers()
    if isinstance(providers, Response):
        return providers
    router, weather = providers

    try:
        trip_plan = plan_trip(serializer.to_trip_request(), router, weather, now=timezone.now())
    except TripError as error:
        return _error(error.code, error.message, error.status, field=error.field)

    response = Response(plan_to_dict(trip_plan))
    response["Server-Timing"] = server_timing(trip_plan.timings_ms)
    return response


@api_view(["POST"])
@throttle_classes([HeatmapRateThrottle])
def heatmap(request: Request) -> Response:
    """The 0-48 h risk of a chunk of the heatmap points a plan listed."""
    serializer = HeatmapRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    providers = _providers()
    if isinstance(providers, Response):
        return providers
    _, weather = providers

    try:
        chunk = plan_heatmap(serializer.to_heatmap_request(), weather)
    except TripError as error:
        return _error(error.code, error.message, error.status, field=error.field)

    response = Response(heatmap_to_dict(chunk))
    response["Server-Timing"] = server_timing(chunk.timings_ms)
    return response


def _providers():
    try:
        return default_providers()
    except ProviderError as error:
        logger.error("Providers are not configured: %s", error.message)
        return _error("provider_unavailable", "The routing service is not configured.", 502)


def api_exception_handler(exc: Exception, context) -> Response | None:
    """Every API error has the same shape: {"error": {"code", "message", ...}}."""
    if isinstance(exc, exceptions.ValidationError):
        detail = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        fields = {
            name: [str(message) for message in messages] if isinstance(messages, list) else [str(messages)]
            for name, messages in detail.items()
        }
        return _error("invalid_request", "Some fields are not valid.", 400, fields=fields)
    if isinstance(exc, exceptions.Throttled):
        message = "Too many requests. Please wait a minute and try again."
        response = _error("rate_limited", message, 429)
        if exc.wait:
            response["Retry-After"] = str(int(exc.wait))
        return response
    if isinstance(exc, exceptions.APIException):
        return _error(exc.default_code, str(exc.detail), exc.status_code)
    return None  # Unexpected errors: let Django return a 500 and log it.


def _error(code: str, message: str, http_status: int, **extra) -> Response:
    body = {"code": code, "message": message}
    body.update({key: value for key, value in extra.items() if value is not None})
    response = Response({"error": body}, status=http_status)
    if code == WEATHER_LIMIT:
        response["Retry-After"] = "60"  # the weather service's quota renews every minute
    return response
