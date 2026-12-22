"""Public API facade for the notifications module (ADR-006, Rule D-2)."""

from __future__ import annotations

from notifications.services import (
    MailSenderFn,
    OutboxNotificationService,
    OutboxRecordDTO,
    OutboxSendSummary,
)
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock


def send_pending_emails(
    *,
    actor: Actor,
    clock: Clock,
    batch_size: int | None = None,
    mail_sender: MailSenderFn | None = None,
) -> OutboxSendSummary:
    """Dispatch due outbox rows using the supplied Clock (called by Scheduler)."""
    service = OutboxNotificationService(clock=clock, mail_sender=mail_sender)
    return service.process_pending(actor=actor, batch_size=batch_size)


__all__ = [
    "MailSenderFn",
    "OutboxNotificationService",
    "OutboxRecordDTO",
    "OutboxSendSummary",
    "send_pending_emails",
]
