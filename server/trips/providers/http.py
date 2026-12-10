"""JSON GET with retries and errors that never leak the request URL.

TomTom takes its API key as a query parameter, so an httpx error message or
a chained traceback would print the key. Every failure here is turned into
a ProviderError with a plain message, raised `from None`.
"""

import logging
import time
from collections.abc import Callable, Collection
from typing import Any

import httpx

from .base import ProviderError

logger = logging.getLogger(__name__)

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
# For a provider whose quota renews every minute: waiting half a second cannot help.
RETRY_SERVER_ERRORS_ONLY = RETRY_STATUSES - {429}


def _reason(response: httpx.Response) -> str | None:
    """The `reason` a provider gives for refusing a request, when its answer has one."""
    try:
        reason = response.json().get("reason")
    except (ValueError, AttributeError):
        return None
    return reason[:200] if isinstance(reason, str) else None


def get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any],
    *,
    provider: str,
    retries: int = 2,
    backoff_s: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
    timeout: float | None = None,
    retry_statuses: Collection[int] = RETRY_STATUSES,
) -> Any:
    """GET `url` and parse the JSON answer.

    A timeout is not retried: the provider is slow, and asking again would
    only make the user wait for the same thing twice. Other connection
    failures and the statuses in `retry_statuses` are retried with backoff.
    """
    options = {} if timeout is None else {"timeout": timeout}
    for attempt in range(retries + 1):
        is_last = attempt == retries
        try:
            response = client.get(url, params=params, **options)
        except httpx.TimeoutException:
            raise ProviderError(f"{provider} took too long to answer. Please try again in a minute.") from None
        except httpx.HTTPError:
            if is_last:
                raise ProviderError(
                    f"{provider} could not be reached. Please try again in a minute."
                ) from None
            sleep(backoff_s * 2**attempt)
            continue

        status = response.status_code
        if status >= 400 and (reason := _reason(response)):
            # Why a provider refuses is worth a log line (Open-Meteo says which of its limits was
            # reached). Only its own `reason` text is logged: never the URL, which can hold a key.
            logger.warning("%s answered HTTP %s: %s", provider, status, reason)
        if status in retry_statuses and not is_last:
            sleep(backoff_s * 2**attempt)
            continue
        if status in (401, 403):
            raise ProviderError(f"{provider} rejected the API key.", status)
        if status in RETRY_STATUSES:
            raise ProviderError(
                f"{provider} is unavailable right now. Please try again in a minute.", status
            )
        if status >= 400:
            raise ProviderError(f"{provider} returned an error (HTTP {status}).", status)
        try:
            return response.json()
        except ValueError:
            raise ProviderError(f"{provider} returned an invalid response.", status) from None

    raise AssertionError("unreachable")
