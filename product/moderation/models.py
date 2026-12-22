"""Moderation persistence (S7: FR-12, FR-13). Private to the moderation module (Rule D-2)."""

from django.db import models


class Report(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"

    listing_id = models.BigIntegerField(db_index=True)
    reporter_id = models.BigIntegerField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    outcome = models.CharField(max_length=32, blank=True, default="")  # "listing removed" / "dismissed"
    decided_by = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "moderation_report"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["listing_id", "reporter_id"],
                condition=models.Q(status="open"),
                name="moderation_one_open_report_per_user",
            ),
        ]
