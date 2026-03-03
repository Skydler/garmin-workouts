"""Parsers for duration, distance, and pace strings used in workout YAML definitions."""

import re

from .config import PACE_RANGE_SECONDS

_DURATION_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)min)?(?:(\d+)s)?$")
_DISTANCE_RE = re.compile(r"^(\d+(?:\.\d+)?)(m|km)$")
_PACE_RE = re.compile(r"^(\d+):(\d{2})$")
_PACE_RANGE_RE = re.compile(r"^(\d+):(\d{2})-(\d+):(\d{2})$")


def parse_duration(value: str) -> float:
    """Parse a duration string into seconds.

    Supported formats: 15s, 15min, 1min30s, 1h, 1h30min
    """
    value = value.strip()
    m = _DURATION_RE.match(value)
    if not m or not any(m.groups()):
        raise ValueError(
            f"Invalid duration: '{value}'. Use formats like 15s, 15min, 1min30s, 1h, 1h30min"
        )
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return float(hours * 3600 + minutes * 60 + seconds)


def parse_distance(value: str) -> float:
    """Parse a distance string into meters.

    Supported formats: 400m, 1km, 4.5km
    """
    value = value.strip()
    m = _DISTANCE_RE.match(value)
    if not m:
        raise ValueError(
            f"Invalid distance: '{value}'. Use formats like 400m, 1km, 4.5km"
        )
    num = float(m.group(1))
    unit = m.group(2)
    return num * 1000 if unit == "km" else num


def is_distance(value: str) -> bool:
    """Return True if the value string represents a distance (vs. a duration)."""
    return bool(_DISTANCE_RE.match(value.strip()))


def pace_to_ms(minutes: int, seconds: int) -> float:
    """Convert a min:sec/km pace to metres per second."""
    return 1000 / (minutes * 60 + seconds)


def parse_pace(value: str) -> tuple[float, float]:
    """Parse a pace string into (fast_ms, slow_ms).

    Formats:
        5:25      -> auto range +/-10s -> fast=5:15, slow=5:35
        3:40-4:30 -> explicit range
    """
    value = value.strip()

    m = _PACE_RANGE_RE.match(value)
    if m:
        fast_min, fast_sec = int(m.group(1)), int(m.group(2))
        slow_min, slow_sec = int(m.group(3)), int(m.group(4))
        return pace_to_ms(fast_min, fast_sec), pace_to_ms(slow_min, slow_sec)

    m = _PACE_RE.match(value)
    if m:
        mins, secs = int(m.group(1)), int(m.group(2))
        total = mins * 60 + secs
        fast_total = total - PACE_RANGE_SECONDS
        slow_total = total + PACE_RANGE_SECONDS
        return (
            pace_to_ms(fast_total // 60, fast_total % 60),
            pace_to_ms(slow_total // 60, slow_total % 60),
        )

    raise ValueError(f"Invalid pace: '{value}'. Use formats like 5:25 or 3:40-4:30")
