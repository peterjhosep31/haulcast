"""Run one call per key at a time: concurrent callers share the first one's answer."""

import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any


class SingleFlight:
    """Two requests for the same place at once cost one provider call, not two.

    The preview and the plan of one trip geocode the same two places in
    parallel; without this each place would be looked up twice.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._calls: dict[str, Future[Any]] = {}

    def run(self, key: str, call: Callable[[], Any]) -> Any:
        with self._lock:
            flight = self._calls.get(key)
            leader = flight is None
            if flight is None:
                flight = self._calls[key] = Future()

        if not leader:
            return flight.result()

        try:
            result = call()
        except BaseException as error:
            flight.set_exception(error)
            raise
        else:
            flight.set_result(result)
            return result
        finally:
            with self._lock:
                del self._calls[key]
