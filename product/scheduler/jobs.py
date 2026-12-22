"""Periodic job orchestration for CampusTrade (G-11, T-4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from listings.api import ListingService
from notifications.api import OutboxSendSummary, send_pending_emails
from shared_kernel.access import require_system
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock


@dataclass(frozen=True)
class JobRunReport:
    job_name: str
    ok: bool
    detail: str
    error: str = ""


@dataclass(frozen=True)
class SchedulerRunResult:
    ran_at: datetime
    jobs: tuple[JobRunReport, ...]

    @property
    def all_ok(self) -> bool:
        return all(job.ok for job in self.jobs)


def run_all_jobs_once(
    *,
    actor: Actor,
    clock: Clock,
    notifications_service: Any | None = None,
) -> SchedulerRunResult:
    """Run one complete, idempotent pass of all registered background jobs.

    Slice hooks:
    - S0b: notifications.send_pending_emails
    - S4:  listings expiry & 2-day reminder job
    - S6a: escrow auto-release & 6-day buyer warning job
    - S7:  moderation 7-day suspension reinstatement (after ADR-008)
    """
    require_system(actor)
    ran_at = clock.now()
    reports: list[JobRunReport] = []

    # Job 1 (S0b): flush due transactional email outbox rows
    try:
        if notifications_service is not None and hasattr(
            notifications_service, "process_pending"
        ):
            summary: OutboxSendSummary = notifications_service.process_pending(
                actor=actor
            )
        else:
            summary = send_pending_emails(actor=actor, clock=clock)
        reports.append(
            JobRunReport(
                job_name="notifications.send_pending_emails",
                ok=True,
                detail=(
                    f"checked={summary.checked} sent={summary.sent} "
                    f"retried={summary.retried} failed={summary.failed}"
                ),
            )
        )
    except Exception as exc:  # noqa: BLE001 — isolate job failures from other jobs
        reports.append(
            JobRunReport(
                job_name="notifications.send_pending_emails",
                ok=False,
                detail="error",
                error=f"{type(exc).__name__}: {exc}",
            )
        )

    # Job 2 (S4-lite): expire Listings whose expires_at has passed (FR-05)
    try:
        expired = ListingService(clock=clock).expire_due_listings()
        reports.append(
            JobRunReport(job_name="listings.expire_due_listings", ok=True, detail=f"expired={expired}")
        )
    except Exception as exc:  # noqa: BLE001
        reports.append(
            JobRunReport(
                job_name="listings.expire_due_listings",
                ok=False,
                detail="error",
                error=f"{type(exc).__name__}: {exc}",
            )
        )

    # Jobs 3-5 (S4b, S6c): Reminders, Auto-release warnings, Auto-release
    from escrow.api import build_deal_service
    from listings.api import send_expiry_reminders
    from notifications.api import OutboxNotificationService

    notes = notifications_service if notifications_service is not None else OutboxNotificationService(clock=clock)
    for name, fn in (
        ("listings.send_expiry_reminders", lambda: send_expiry_reminders(clock=clock, notifications=notes)),
        ("escrow.send_release_warnings", lambda: build_deal_service(clock=clock, notifications=notes).send_release_warnings()),
        ("escrow.run_auto_release", lambda: build_deal_service(clock=clock, notifications=notes).run_auto_release()),
    ):
        try:
            reports.append(JobRunReport(job_name=name, ok=True, detail=f"count={fn()}"))
        except Exception as exc:  # noqa: BLE001
            reports.append(JobRunReport(job_name=name, ok=False, detail="error", error=f"{type(exc).__name__}: {exc}"))

    return SchedulerRunResult(ran_at=ran_at, jobs=tuple(reports))