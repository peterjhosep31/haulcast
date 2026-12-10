"""JSON GET with retries and errors that never leak the request URL.

TomTom takes its API key as a query parameter, so an httpx error message or
a chained traceback would print the key. Every failure here is turned into
a ProviderError with a plain message, raised `from None`.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx

from .base import ProviderError

RETRY_STATUSES = {429, 500, 502, 503, 504}


def get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any],
    *,
    provider: str,
    retries: int = 2,
    backoff_s: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    for attempt in range(retries + 1):
        is_last = attempt == retries
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError:
            if is_last:
                raise ProviderError(
                    f"{provider} could not be reached. Please try again in a minute."
                ) from None
            sleep(backoff_s * 2**attempt)
            continue

        status = response.status_code
        if status in RETRY_STATUSES and not is_last:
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
