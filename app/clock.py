"""UTC timestamps for the database columns.

The DateTime columns are timezone-naive, so the helper returns naive UTC
instead of an aware datetime. This replaces ``datetime.utcnow()``, which is
deprecated in Python 3.12.
"""

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Current UTC time as a naive datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
