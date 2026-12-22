"""Listing persistence models (S2). Only listings/services.py may import this module."""

from django.db import models


class Listing(models.Model):
    class Category(models.TextChoices):
        BOOKS = "books", "Books"
        ELECTRONICS = "electronics", "Electronics"
        HOSTEL = "hostel", "Hostel"
        OTHER = "other", "Other"

    class Condition(models.TextChoices):
        NEW = "new", "New"
        LIKE_NEW = "like_new", "Like New"
        USED = "used", "Used"
        NEEDS_REPAIR = "needs_repair", "Needs Repair"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        IN_HOLD = "in_hold", "In Hold"
        SOLD = "sold", "Sold"
        EXPIRED = "expired", "Expired"
        WITHDRAWN = "withdrawn", "Withdrawn"
        REMOVED = "removed", "Removed"

    seller_id = models.BigIntegerField(db_index=True)
    title = models.CharField(max_length=120)
    description = models.TextField(max_length=2000)
    category = models.CharField(max_length=20, choices=Category.choices)
    condition = models.CharField(max_length=20, choices=Condition.choices)
    price_pkr = models.PositiveIntegerField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True
    )
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    # BR-07: time left when a Hold starts (set by S5, used on Refund).
    remaining_seconds = models.PositiveIntegerField(null=True, blank=True)
    # FR-06: when the 2-day expiry Reminder was emailed (reset on Renew / Relist).
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "expires_at"])]


class ListingPhoto(models.Model):
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="photos")
    image = models.FileField(upload_to="listing_photos/%Y/%m/")
    content_type = models.CharField(max_length=20)
    size_bytes = models.PositiveIntegerField()
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]
