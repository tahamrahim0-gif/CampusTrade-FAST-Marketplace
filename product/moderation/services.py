"""Reports and Admin moderation (S7a FR-12, S7b FR-13, FR-14 Report outcome email)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import transaction

from listings.api import ListingService
from moderation.models import Report
from shared_kernel.access import require_admin, require_marketplace_user
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import ConflictError, NotFoundError, PermissionDeniedError, StateTransitionError, ValidationError


@dataclass(frozen=True)
class ReportDTO:
    id: int
    listing_id: int
    listing_title: str
    listing_status: str
    reporter_id: int
    reason: str
    status: str
    outcome: str
    created_at: datetime


class ModerationService:
    def __init__(self, *, clock: Clock, notifications: Any, listings: ListingService, accounts: Any) -> None:
        self._clock = clock
        self._notifications = notifications
        self._listings = listings
        self._accounts = accounts

    # ---- FR-12: a User reports a Listing -----------------------------------
    def report_listing(self, *, actor: Actor, listing_id: int, reason: str) -> ReportDTO:
        require_marketplace_user(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("Please give a reason for the Report.")
        if len(reason) > 500:
            raise ValidationError("Reason must be at most 500 characters.")
        listing = self._listings.get_listing(actor=actor, listing_id=listing_id)
        if listing.seller_id == actor.user_id:
            raise PermissionDeniedError("You cannot report your own Listing.")
        if Report.objects.filter(listing_id=listing_id, reporter_id=actor.user_id, status=Report.Status.OPEN).exists():
            raise ConflictError("You have already reported this Listing.")
        report = Report.objects.create(
            listing_id=listing_id, reporter_id=actor.user_id, reason=reason, created_at=self._clock.now()
        )
        return self._dto(report)

    # ---- FR-13: Admin review ---------------------------------------------------
    def list_open_reports(self, *, actor: Actor) -> list[ReportDTO]:
        require_admin(actor)
        return [self._dto(r) for r in Report.objects.filter(status=Report.Status.OPEN)]

    def remove_reported_listing(self, *, actor: Actor, report_id: int) -> ReportDTO:
        """AC-13a: remove the Listing and resolve every open Report on it."""
        require_admin(actor)
        report = Report.objects.filter(id=report_id).first()
        if report is None:
            raise NotFoundError("Report not found.")
        if report.status != Report.Status.OPEN:
            raise StateTransitionError("This Report is already resolved.")
        with transaction.atomic():
            self._listings.remove_listing(actor=actor, listing_id=report.listing_id)
            return self._resolve_all(actor, report.listing_id, "listing removed", report_id)

    def dismiss_report(self, *, actor: Actor, report_id: int) -> ReportDTO:
        require_admin(actor)
        report = Report.objects.filter(id=report_id, status=Report.Status.OPEN).first()
        if report is None:
            raise NotFoundError("Open Report not found.")
        now = self._clock.now()
        report.status, report.outcome, report.decided_by, report.resolved_at = Report.Status.RESOLVED, "dismissed", actor.user_id, now
        report.save()
        self._email_reporter(report)
        return self._dto(report)

    def suspend_user(self, *, actor: Actor, email: str, days: int = 7):
        user = self._user_by_email(email)
        return self._accounts.suspend_user(actor=actor, user_id=user.id, days=days)

    def ban_user(self, *, actor: Actor, email: str):
        user = self._user_by_email(email)
        return self._accounts.ban_user(actor=actor, user_id=user.id)

    def reinstate_user(self, *, actor: Actor, email: str):
        user = self._user_by_email(email)
        return self._accounts.reinstate_user(actor=actor, user_id=user.id)

    # ---- helpers ------------------------------------------------------------------
    def _user_by_email(self, email: str):
        user = self._accounts.get_user_by_email(email=(email or "").strip())
        if user is None:
            raise NotFoundError("No account with that email.")
        return user

    def _resolve_all(self, actor: Actor, listing_id: int, outcome: str, report_id: int) -> ReportDTO:
        now = self._clock.now()
        for r in Report.objects.filter(listing_id=listing_id, status=Report.Status.OPEN):
            r.status, r.outcome, r.decided_by, r.resolved_at = Report.Status.RESOLVED, outcome, actor.user_id, now
            r.save()
            self._email_reporter(r)
        return self._dto(Report.objects.get(id=report_id))

    def _email_reporter(self, report: Report) -> None:
        user = self._accounts.get_user_by_id(user_id=report.reporter_id)
        if user is not None:
            self._notifications.enqueue(
                to_email=user.email,
                kind="report_outcome",
                subject="Your Report was reviewed",
                body=f"Outcome: {report.outcome}. Thank you for helping keep CampusTrade safe.",
                data={"report_id": report.id},
            )

    def _dto(self, r: Report) -> ReportDTO:
        listing = self._listings.get_listing_summary(listing_id=r.listing_id)
        return ReportDTO(
            id=r.id, listing_id=r.listing_id,
            listing_title=listing.title if listing else "(missing)",
            listing_status=listing.status if listing else "",
            reporter_id=r.reporter_id, reason=r.reason, status=r.status, outcome=r.outcome, created_at=r.created_at,
        )
