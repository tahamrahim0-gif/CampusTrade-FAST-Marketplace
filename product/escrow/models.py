"""Persistence models for simulated wallets and immutable ledger entries (S1a, S5-S6b).

Private to the escrow module — other modules must never import this file (Rule D-2).
Cross-module references use plain integer IDs (user_id, reference_id — Rule D-3 / G-05).
All timestamps come exclusively from the injected Clock (Rule T-1).
"""

from django.db import models


class Wallet(models.Model):
    user_id = models.BigIntegerField(unique=True)
    available_pkr = models.BigIntegerField()
    held_pkr = models.BigIntegerField(default=0)

    # Rule T-1: timestamps supplied explicitly by injected Clock.
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        db_table = "escrow_wallet"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(available_pkr__gte=0),
                name="escrow_wallet_avail_nonneg",
            ),
            models.CheckConstraint(
                condition=models.Q(held_pkr__gte=0),
                name="escrow_wallet_held_nonneg",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"Wallet(user_id={self.user_id}, available={self.available_pkr}, "
            f"held={self.held_pkr})"
        )


class LedgerEntry(models.Model):
    class EntryType(models.TextChoices):
        CREDIT = "credit", "Credit"
        HOLD = "hold", "Hold"
        RELEASE = "release", "Release"
        REFUND = "refund", "Refund"
        TOP_UP = "top_up", "Top Up"

    # Intra-module ForeignKey is permitted (G-05).
    wallet = models.ForeignKey(
        Wallet,
        on_delete=models.PROTECT,
        related_name="ledger_entries",
    )
    user_id = models.BigIntegerField(db_index=True)
    entry_type = models.CharField(
        max_length=32,
        choices=EntryType.choices,
        db_index=True,
    )
    amount_pkr = models.BigIntegerField()
    reason = models.CharField(max_length=255)
    reference_id = models.BigIntegerField(null=True, blank=True)
    balance_after_available_pkr = models.BigIntegerField()
    balance_after_held_pkr = models.BigIntegerField()
    created_at = models.DateTimeField()

    class Meta:
        db_table = "escrow_ledger_entry"
        ordering = ["id"]
        indexes = [
            models.Index(
                fields=["user_id", "created_at"],
                name="escrow_ledger_user_dt_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_pkr__gt=0),
                name="escrow_ledger_amt_pos",
            ),
            models.CheckConstraint(
                condition=models.Q(balance_after_available_pkr__gte=0),
                name="escrow_ledger_bal_avail_nonneg",
            ),
            models.CheckConstraint(
                condition=models.Q(balance_after_held_pkr__gte=0),
                name="escrow_ledger_bal_held_nonneg",
            ),
        ]

    def __str__(self) -> str:
        return (
            f"LedgerEntry(id={self.id}, user_id={self.user_id}, "
            f"type={self.entry_type}, amount={self.amount_pkr})"
        )


class Deal(models.Model):
    """A purchase of one Listing (S5: FR-09, FR-10). listing/buyer/seller are plain ids (G-05)."""

    class Status(models.TextChoices):
        HOLD = "hold", "In Hold"
        RELEASED = "released", "Released"
        REFUNDED = "refunded", "Refunded"

    listing_id = models.BigIntegerField(db_index=True)
    buyer_id = models.BigIntegerField(db_index=True)
    seller_id = models.BigIntegerField(db_index=True)
    price_pkr = models.BigIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.HOLD)
    held_at = models.DateTimeField()
    auto_release_at = models.DateTimeField()
    closed_at = models.DateTimeField(null=True, blank=True)
    close_reason = models.CharField(max_length=255, blank=True, default="")
    # BR-25: when the day-6 Auto-release warning was emailed to the Buyer.
    warning_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "escrow_deal"
        ordering = ["-id"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price_pkr__gt=0), name="escrow_deal_price_pos"),
            # BR-16: at most one Deal in Hold per Listing, enforced by the database too.
            models.UniqueConstraint(
                fields=["listing_id"],
                condition=models.Q(status="hold"),
                name="escrow_deal_one_hold_per_listing",
            ),
        ]


class Dispute(models.Model):
    """S6b (FR-11): one Dispute per Deal; stops Auto-release until an Admin decides (BR-17, BR-26)."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"

    deal = models.OneToOneField(Deal, on_delete=models.PROTECT, related_name="dispute")
    raised_by = models.BigIntegerField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    outcome = models.CharField(max_length=16, blank=True, default="")  # "release" or "refund"
    decided_by = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "escrow_dispute"
        ordering = ["-id"]