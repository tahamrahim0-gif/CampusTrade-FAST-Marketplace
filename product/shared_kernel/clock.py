"""Injectable Clock abstraction (Rule T-1).

This file is the ONLY place in our application modules permitted to read
the system wall clock (via SystemClock). All business logic receives a Clock
and uses clock.now().
"""

from datetime import datetime, timedelta, timezone
from typing import Protocol, runtime_checkable

from shared_kernel.errors import ValidationError


@runtime_checkable
class Clock(Protocol):
    """Provides the current timezone-aware UTC timestamp."""

    def now(self) -> datetime:
        ...


class SystemClock:
    """Production clock returning current UTC time."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FixedClock:
    """Deterministic, settable clock for tests and boundary verification."""

    def __init__(self, initial: datetime | None = None) -> None:
        if initial is None:
            self._current = datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc)
        else:
            self._current = self._normalize(initial)

    @staticmethod
    def _normalize(dt: datetime) -> datetime:
        if not isinstance(dt, datetime):
            raise ValidationError("Clock timestamp must be a datetime instance.")
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValidationError("Clock timestamp must be timezone-aware (UTC).")
        return dt.astimezone(timezone.utc)

    def now(self) -> datetime:
        return self._current

    def set(self, dt: datetime) -> datetime:
        """Set the clock to an exact timezone-aware instant."""
        self._current = self._normalize(dt)
        return self._current

    def advance(
        self,
        delta: timedelta | None = None,
        *,
        days: int = 0,
        hours: int = 0,
        minutes: int = 0,
        seconds: int = 0,
    ) -> datetime:
        """Move the clock forward (or backward with negative delta) deterministically."""
        step = delta if delta is not None else timedelta(
            days=days, hours=hours, minutes=minutes, seconds=seconds
        )
        self._current = self._current + step
        return self._current
