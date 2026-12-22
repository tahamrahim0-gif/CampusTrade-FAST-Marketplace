"""Persistence model for the transactional email outbox (ADR-006).

Private to the notifications module — other modules must never import this file
directly (Rule D-2 / X-1). All timestamps are supplied explicitly by the injected
Clock (Rule T-1); auto_now and auto_now_add are intentionally forbidden.
"""

from django.db import models


class EmailOutbox(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    to_email = models.EmailField(max_length=254)
    kind = models.CharField(max_length=64, db_index=True)
    subject = models.CharField(max_length=255)
    body = models.TextField()
    data = models.JSONField(default=dict, blank=True)

    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    last_error = models.TextField(blank=True, default="")

    # Rule T-1: timestamps come exclusively from the injected Clock.
    created_at = models.DateTimeField()
    next_attempt_at = models.DateTimeField(db_index=True)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notifications_email_outbox"
        ordering = ["id"]
        indexes = [
            models.Index(
                fields=["status", "next_attempt_at", "id"],
                name="notif_outbox_due_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"EmailOutbox(id={self.id}, kind={self.kind}, status={self.status})"
