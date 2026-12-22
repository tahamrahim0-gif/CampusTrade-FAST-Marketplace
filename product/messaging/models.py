"""Messaging persistence (S8: FR-08). Private to the messaging module (Rule D-2)."""

from django.db import models


class Thread(models.Model):
    """One conversation per (Listing, Buyer). Ids are plain integers (G-05)."""

    listing_id = models.BigIntegerField(db_index=True)
    buyer_id = models.BigIntegerField(db_index=True)
    seller_id = models.BigIntegerField(db_index=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "messaging_thread"
        ordering = ["-updated_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["listing_id", "buyer_id"], name="messaging_one_thread_per_buyer"),
        ]


class Message(models.Model):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="messages")
    sender_id = models.BigIntegerField()
    body = models.TextField(max_length=1000)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "messaging_message"
        ordering = ["id"]
