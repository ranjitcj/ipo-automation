
from datetime import datetime, timezone


def utc_now() -> datetime:
    """
    Return the current timezone-aware UTC datetime.

    This function is the single source of time
    for backend application operations.
    """

    return datetime.now(timezone.utc)
