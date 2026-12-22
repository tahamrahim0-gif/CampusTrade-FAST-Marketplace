"""Transactional Email Outbox service and retryable sender (ADR-006, N-1, T-4)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from shared_kernel.access import require_system
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import ValidationError

MailSenderFn = Callable[[str, str, str, list[str]], int]


@dataclass(frozen=True)
class OutboxRecordDTO:
    """Read-only projection returned across module boundaries."""

    id: int
    to_email: str
    kind: str
    subject: str
    body: str
    data: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    last_error: str
    created_at: datetime
    next_attempt_at: datetime
    last_attempt_at: datetime | None
    sent_at: datetime | None


@dataclass(frozen=True)
class OutboxSendSummary:
    """Outcome counters for a single sender sweep."""

    checked: int
    sent: int
    retried: int
    failed: int


def _default_mail_sender(
    subject: str,
    body: str,
    from_email: str,
    recipient_list: list[str],
) -> int:
    from django.core.mail import send_mail

    return send_mail(
        subject=subject,
        message=body,
        from_email=from_email,
        recipient_list=recipient_list,
        fail_silently=False,
    )


def _to_dto(row: Any) -> OutboxRecordDTO:
    return OutboxRecordDTO(
        id=row.id,
        to_email=row.to_email,
        kind=row.kind,
        subject=row.subject,
        body=row.body,
        data=dict(row.data or {}),
        status=row.status,
        attempts=row.attempts,
        max_attempts=row.max_attempts,
        last_error=row.last_error,
        created_at=row.created_at,
        next_attempt_at=row.next_attempt_at,
        last_attempt_at=row.last_attempt_at,
        sent_at=row.sent_at,
    )


class OutboxNotificationService:
    """PostgreSQL-backed NotificationPort implementation (ADR-006)."""

    def __init__(
        self,
        *,
        clock: Clock,
        mail_sender: MailSenderFn | None = None,
    ) -> None:
        self._clock = clock
        self._mail_sender = mail_sender or _default_mail_sender

    def enqueue(
        self,
        *,
        to_email: str,
        kind: str,
        subject: str,
        body: str,
        data: dict[str, Any] | None = None,
    ) -> int:
        """Insert a pending outbox row inside the caller's active DB transaction.

        If the caller's transaction rolls back, this row rolls back with it.
        """
        cleaned_email = (to_email or "").strip()
        cleaned_kind = (kind or "").strip()
        cleaned_subject = (subject or "").strip()
        cleaned_body = (body or "").strip()

        if not cleaned_email or "@" not in cleaned_email:
            raise ValidationError("A valid recipient email address is required.")
        if not cleaned_kind:
            raise ValidationError("Notification kind is required.")
        if not cleaned_subject:
            raise ValidationError("Notification subject is required.")
        if not cleaned_body:
            raise ValidationError("Notification body is required.")

        from django.conf import settings
        from notifications.models import EmailOutbox

        now = self._clock.now()
        max_attempts = max(1, int(getattr(settings, "EMAIL_OUTBOX_MAX_ATTEMPTS", 3)))

        row = EmailOutbox.objects.create(
            to_email=cleaned_email,
            kind=cleaned_kind,
            subject=cleaned_subject,
            body=cleaned_body,
            data=dict(data) if data is not None else {},
            status=EmailOutbox.Status.PENDING,
            attempts=0,
            max_attempts=max_attempts,
            last_error="",
            created_at=now,
            next_attempt_at=now,
            last_attempt_at=None,
            sent_at=None,
        )
        return row.id

    def process_pending(
        self,
        *,
        actor: Actor,
        batch_size: int | None = None,
        mail_sender: MailSenderFn | None = None,
    ) -> OutboxSendSummary:
        """Dispatch due pending outbox rows idempotently (Rules N-1 and T-4).

        Each row is locked and finalized inside its own atomic block so a delivery
        failure never rolls back other emails or any triggering domain action.
        """
        require_system(actor)

        from django.conf import settings
        from django.db import transaction
        from notifications.models import EmailOutbox

        limit = (
            batch_size
            if batch_size is not None
            else int(getattr(settings, "EMAIL_OUTBOX_BATCH_SIZE", 50))
        )
        retry_base_seconds = max(
            1, int(getattr(settings, "EMAIL_OUTBOX_RETRY_BASE_SECONDS", 60))
        )
        from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@campustrade.local")
        sender = mail_sender or self._mail_sender

        now = self._clock.now()
        candidate_ids = list(
            EmailOutbox.objects.filter(
                status=EmailOutbox.Status.PENDING,
                next_attempt_at__lte=now,
            )
            .order_by("next_attempt_at", "id")
            .values_list("id", flat=True)[:limit]
        )

        checked = 0
        sent = 0
        retried = 0
        failed = 0

        for row_id in candidate_ids:
            with transaction.atomic():
                row = (
                    EmailOutbox.objects.select_for_update(skip_locked=True)
                    .filter(
                        id=row_id,
                        status=EmailOutbox.Status.PENDING,
                        next_attempt_at__lte=now,
                    )
                    .first()
                )
                if row is None:
                    # Already claimed/sent by another worker or no longer due (T-4)
                    continue

                checked += 1
                attempt_time = self._clock.now()
                row.attempts += 1
                row.last_attempt_at = attempt_time

                try:
                    sender(row.subject, row.body, from_email, [row.to_email])
                except Exception as exc:  # noqa: BLE001 — Rule N-1: catch any backend failure
                    row.last_error = f"{type(exc).__name__}: {exc}"[:1000]
                    if row.attempts >= row.max_attempts:
                        row.status = EmailOutbox.Status.FAILED
                        failed += 1
                    else:
                        backoff = timedelta(
                            seconds=retry_base_seconds * (2 ** (row.attempts - 1))
                        )
                        row.status = EmailOutbox.Status.PENDING
                        row.next_attempt_at = attempt_time + backoff
                        retried += 1
                    row.save(
                        update_fields=[
                            "attempts",
                            "last_attempt_at",
                            "last_error",
                            "status",
                            "next_attempt_at",
                        ]
                    )
                else:
                    row.status = EmailOutbox.Status.SENT
                    row.sent_at = attempt_time
                    row.last_error = ""
                    sent += 1
                    row.save(
                        update_fields=[
                            "attempts",
                            "last_attempt_at",
                            "status",
                            "sent_at",
                            "last_error",
                        ]
                    )

        return OutboxSendSummary(
            checked=checked,
            sent=sent,
            retried=retried,
            failed=failed,
        )

    def get_record(self, outbox_id: int) -> OutboxRecordDTO | None:
        from notifications.models import EmailOutbox

        row = EmailOutbox.objects.filter(id=outbox_id).first()
        return _to_dto(row) if row is not None else None

    def list_records(
        self,
        *,
        status: str | None = None,
        kind: str | None = None,
    ) -> list[OutboxRecordDTO]:
        from notifications.models import EmailOutbox

        qs = EmailOutbox.objects.all()
        if status is not None:
            qs = qs.filter(status=status)
        if kind is not None:
            qs = qs.filter(kind=kind)
        return [_to_dto(row) for row in qs]
