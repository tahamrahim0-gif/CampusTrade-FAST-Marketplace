"""Public API facade for the scheduler module (Rule X-1 / D-2).

Wired at startup by config/wiring.py via configure_scheduler() so scheduler
never imports config directly.
"""

from __future__ import annotations

from typing import Any

from scheduler.jobs import JobRunReport, SchedulerRunResult, run_all_jobs_once
from shared_kernel.actor import SYSTEM_ACTOR, Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import PortNotConnectedError

_wired_clock: Clock | None = None
_wired_notifications: Any | None = None


def configure_scheduler(
    *,
    clock: Clock,
    notifications: Any | None = None,
) -> None:
    """Called by config/wiring.py during Django startup to inject runtime ports."""
    global _wired_clock, _wired_notifications
    _wired_clock = clock
    _wired_notifications = notifications


def run_jobs_once(
    *,
    actor: Actor = SYSTEM_ACTOR,
    clock: Clock | None = None,
    notifications: Any | None = None,
) -> SchedulerRunResult:
    """Execute one idempotent pass of all scheduled jobs."""
    effective_clock = clock if clock is not None else _wired_clock
    if effective_clock is None:
        raise PortNotConnectedError(
            "Scheduler clock is not wired. Ensure config.wiring.wire_default_ports() ran."
        )
    effective_notifications = (
        notifications if notifications is not None else _wired_notifications
    )
    return run_all_jobs_once(
        actor=actor,
        clock=effective_clock,
        notifications_service=effective_notifications,
    )


__all__ = [
    "JobRunReport",
    "SchedulerRunResult",
    "configure_scheduler",
    "run_jobs_once",
]
