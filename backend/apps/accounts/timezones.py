"""IANA time-zone helpers for `User.timezone` (e.g. "Asia/Dhaka").

An empty value means "not chosen": the project time zone (settings.TIME_ZONE) is used instead. A name is valid only if
it is a real IANA key known to the system's tz database (`zoneinfo.available_timezones`), so a client can never store
a path-like or made-up string.
"""
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from django.conf import settings


@lru_cache(maxsize=1)
def _known() -> frozenset[str]:
    return frozenset(available_timezones())


def is_valid_timezone(name: str) -> bool:
    return bool(name) and name in _known()


def zone_for(user) -> ZoneInfo:
    """The user's own zone, else the project zone. Never raises for a bad stored value: it falls back."""
    name = (getattr(user, "timezone", "") or "").strip()
    if name and is_valid_timezone(name):
        return ZoneInfo(name)
    return ZoneInfo(settings.TIME_ZONE)
