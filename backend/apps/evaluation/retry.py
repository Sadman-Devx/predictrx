"""Retry helper for eval runs: a provider outage is not a reading error. Pure Python (needs only httpx)."""
from __future__ import annotations

import time
from typing import Callable, Optional

import httpx

TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}
DEFAULT_DELAYS = (5.0, 15.0, 30.0)  # seconds before retry 1, 2, 3


class ProviderUnavailable(Exception):
    """The model service kept failing (overload, rate limit, timeout) after every retry."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def is_transient(exc: BaseException) -> Optional[str]:
    """A short reason if `exc` is a temporary provider problem, else None."""
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in TRANSIENT_STATUS:
        return f"http {exc.response.status_code}"
    if isinstance(exc, httpx.TransportError):  # timeouts, connection resets, DNS
        return exc.__class__.__name__
    return None


def call_with_retry(fn: Callable, *, delays=DEFAULT_DELAYS, sleep: Callable[[float], None] = time.sleep,
                    on_retry: Optional[Callable[[str, float], None]] = None):
    """Run fn(). Retry transient provider errors with a pause; anything else propagates unchanged.
    After the last retry a transient error becomes ProviderUnavailable."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 — classified right below, non-transient errors are re-raised
            reason = is_transient(exc)
            if reason is None:
                raise
            if attempt >= len(delays):
                raise ProviderUnavailable(reason) from exc
            if on_retry:
                on_retry(reason, delays[attempt])
            sleep(delays[attempt])
            attempt += 1