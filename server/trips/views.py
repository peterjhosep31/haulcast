"""The HTTP layer: validates a request, hands it to the planner and shapes the answer.

Each endpoint is a class so what they share is written once: the per-endpoint rate
limit, the providers, and one error shape. Errors are raised, not returned; the
exception handler at the bottom turns them into `{"error": {"code", "message", ...}}`.
"""

import logging

from django.utils import timezone
from rest_framework import exceptions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .providers.base import PlaceNotFound, ProviderError
from .serializers import (
    HeatmapRequestSerializer,
    ReverseQuerySerializer,
    TripRequestSerializer,
    heatmap_to_dict,
    plan_to_dict,
    preview_to_dict,
    server_timing,
)
from .services import TripError, TripPlanner, default_providers

logger = logging.getLogger(__name__)

WEATHER_LIMIT = "weather_limit"
MAX_SUGGEST_QUERY = 100


class ApiView(APIView):
    """What every endpoint has: its own rate limit per client, set by `throttle_scope`."""

    throttle_classes = [ScopedRateThrottle]


class Health(ApiView):
    throttle_classes = []  # polled by the uptime check

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class Suggest(ApiView):
    """Cities that match what the user has typed so far, for the origin and destination fields."""

    throttle_scope = "suggest"

    def get(self, request: Request) -> Response:
        query = " ".join(request.query_params.get("q", "").split())[:MAX_SUGGEST_QUERY]
        router, _ = _providers()
        try:
            places = router.suggest(query)
        except ProviderError as error:
            raise TripError("suggest_unavailable", error.message, 502) from None
        return Response({"suggestions": [{"label": p.name, "lat": p.lat, "lon": p.lon} for p in places]})


class Reverse(ApiView):
    """The town a point picked on the map belongs to, so the form can show a name for it."""

    throttle_scope = "reverse"

    def get(self, request: Request) -> Response:
        query = ReverseQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        router, _ = _providers()
        try:
            place = router.reverse(query.validated_data["lat"], query.validated_data["lon"])
        except PlaceNotFound as error:
            raise TripError("place_not_found", error.message, 422) from None
        except ProviderError as error:
            raise TripError("reverse_unavailable", error.message, 502) from None
        return Response({"label": place.name, "lat": place.lat, "lon": place.lon})


class TripEndpoint(ApiView):
    """A POST that validates its body, runs the planner and answers with timings.

    A subclass names its serializer and says what to run and how to show the result.
    """

    serializer_class: type[Serializer]

    def post(self, request: Request) -> Response:
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        router, weather = _providers()
        result = self.run(TripPlanner(router, weather), serializer)

        response = Response(self.present(result))
        response["Server-Timing"] = server_timing(result.timings_ms)
        return response

    def run(self, planner: TripPlanner, serializer: Serializer):
        raise NotImplementedError

    def present(self, result) -> dict:
        raise NotImplementedError


class Preview(TripEndpoint):
    """The provider's best route, quickly: the map shows it while `Plan` is still working."""

    throttle_scope = "preview"
    serializer_class = TripRequestSerializer

    def run(self, planner, serializer):
        return planner.preview(serializer.to_trip_request())

    def present(self, result):
        return preview_to_dict(result)


class Plan(TripEndpoint):
    throttle_scope = "plan"
    serializer_class = TripRequestSerializer

    def run(self, planner, serializer):
        return planner.plan(serializer.to_trip_request(), now=timezone.now())

    def present(self, result):
        return plan_to_dict(result)


class Heatmap(TripEndpoint):
    """The 0-48 h risk of a chunk of the heatmap points a plan listed."""

    throttle_scope = "heatmap"
    serializer_class = HeatmapRequestSerializer

    def run(self, planner, serializer):
        return planner.heatmap(serializer.to_heatmap_request())

    def present(self, result):
        return heatmap_to_dict(result)


def _providers():
    try:
        return default_providers()
    except ProviderError as error:
        logger.error("Providers are not configured: %s", error.message)
        raise TripError("provider_unavailable", "The routing service is not configured.", 502) from None


def api_exception_handler(exc: Exception, context) -> Response | None:
    """Every API error has the same shape: {"error": {"code", "message", ...}}."""
    if isinstance(exc, TripError):
        return _error(exc.code, exc.message, exc.status, field=exc.field)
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
