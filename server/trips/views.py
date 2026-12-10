import logging

from django.utils import timezone
from rest_framework import exceptions
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .providers.base import ProviderError
from .serializers import TripRequestSerializer, plan_to_dict, server_timing
from .services import TripError, default_providers, plan_trip

logger = logging.getLogger(__name__)


class PlanRateThrottle(AnonRateThrottle):
    scope = "plan"


@api_view(["GET"])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


@api_view(["POST"])
@throttle_classes([PlanRateThrottle])
def plan(request: Request) -> Response:
    serializer = TripRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    try:
        router, weather = default_providers()
    except ProviderError as error:
        logger.error("Providers are not configured: %s", error.message)
        return _error("provider_unavailable", "The routing service is not configured.", 502)

    try:
        trip_plan = plan_trip(serializer.to_trip_request(), router, weather, now=timezone.now())
    except TripError as error:
        return _error(error.code, error.message, error.status, field=error.field)

    response = Response(plan_to_dict(trip_plan))
    response["Server-Timing"] = server_timing(trip_plan)
    return response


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
        message = "Too many trip plans. Please wait a minute and try again."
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
    return Response({"error": body}, status=http_status)
