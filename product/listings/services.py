"""Listing business logic (S2: FR-02, FR-03, BR-03, BR-05, BR-06, G-08)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.db.models import Q

from accounts.api import blocked_user_ids
from listings.models import Listing, ListingPhoto
from shared_kernel.access import require_marketplace_user
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
    ValidationError,
)

LISTING_LIFETIME = timedelta(days=14)  # BR-06
MIN_RESUME_AFTER_REFUND = timedelta(days=3)  # BR-23
REMINDER_BEFORE = timedelta(days=2)  # FR-06 Reminder time, OQ-07 default
MIN_PHOTOS, MAX_PHOTOS = 1, 5  # BR-03
MAX_PHOTO_BYTES = 5 * 1024 * 1024  # BR-03: at most 5 MB
MIN_PRICE_PKR, MAX_PRICE_PKR = 1, 10_000_000
CATEGORIES = {c.value: c.label for c in Listing.Category}
CONDITIONS = {c.value: c.label for c in Listing.Condition}


class ListingValidationError(ValidationError):
    """Carries a per-field error map so the form can highlight fields (AC-02b)."""

    def __init__(self, field_errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in field_errors.items()))
        self.field_errors = field_errors


@dataclass(frozen=True)
class ListingDTO:
    id: int
    seller_id: int
    title: str
    description: str
    category: str
    category_label: str
    condition: str
    condition_label: str
    price_pkr: int
    status: str
    created_at: datetime
    expires_at: datetime
    photo_ids: tuple[int, ...]

    @property
    def is_active(self) -> bool:
        return self.status == Listing.Status.ACTIVE


def _to_dto(listing: Listing) -> ListingDTO:
    return ListingDTO(
        id=listing.id,
        seller_id=listing.seller_id,
        title=listing.title,
        description=listing.description,
        category=listing.category,
        category_label=CATEGORIES[listing.category],
        condition=listing.condition,
        condition_label=CONDITIONS[listing.condition],
        price_pkr=listing.price_pkr,
        status=listing.status,
        created_at=listing.created_at,
        expires_at=listing.expires_at,
        photo_ids=tuple(p.id for p in listing.photos.all()),
    )


def _detect_image_type(head: bytes) -> str | None:
    """Check real file bytes, not the name, so a renamed PDF is refused."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def validate_fields(data: dict) -> dict:
    errors: dict[str, str] = {}
    clean: dict = {}
    for name, limit in (("title", 120), ("description", 2000)):
        value = str(data.get(name) or "").strip()
        if not value:
            errors[name] = "This field is required."
        elif len(value) > limit:
            errors[name] = f"Must be at most {limit} characters."
        clean[name] = value
    category = str(data.get("category") or "")
    if category not in CATEGORIES:
        errors["category"] = "Choose one of Books, Electronics, Hostel, Other."
    clean["category"] = category
    condition = str(data.get("condition") or "")
    if condition not in CONDITIONS:
        errors["condition"] = "Choose one of New, Like New, Used, Needs Repair."
    clean["condition"] = condition
    raw_price = data.get("price_pkr")
    raw_price = "" if raw_price is None else str(raw_price).strip()
    if not raw_price:
        errors["price_pkr"] = "This field is required."
    elif not raw_price.isdigit():
        errors["price_pkr"] = "Price must be a whole number of PKR."
    else:
        price = int(raw_price)
        if not MIN_PRICE_PKR <= price <= MAX_PRICE_PKR:
            errors["price_pkr"] = (
                f"Price must be between {MIN_PRICE_PKR:,} and {MAX_PRICE_PKR:,} PKR."
            )
        clean["price_pkr"] = price
    if errors:
        raise ListingValidationError(errors)
    return clean


def validate_photos(photos: list[UploadedFile]) -> list[tuple[UploadedFile, str]]:
    if not MIN_PHOTOS <= len(photos) <= MAX_PHOTOS:
        raise ListingValidationError(
            {"photos": f"Add between {MIN_PHOTOS} and {MAX_PHOTOS} photos (got {len(photos)})."}
        )
    checked = []
    for f in photos:
        if f.size > MAX_PHOTO_BYTES:
            raise ListingValidationError({"photos": f"'{f.name}' is larger than 5 MB."})
        f.seek(0)
        kind = _detect_image_type(f.read(8))
        f.seek(0)
        if kind is None:
            raise ListingValidationError({"photos": f"'{f.name}' is not a JPG or PNG image."})
        checked.append((f, kind))
    return checked


class ListingService:
    def __init__(self, *, clock: Clock) -> None:
        self._clock = clock

    # ---- commands -------------------------------------------------------
    def create_listing(self, *, actor: Actor, data: dict, photos: list[UploadedFile]) -> ListingDTO:
        require_marketplace_user(actor)  # G-08: Admins cannot sell
        field_errors: dict[str, str] = {}
        clean: dict = {}
        try:
            clean = validate_fields(data)
        except ListingValidationError as exc:
            field_errors.update(exc.field_errors)
        try:
            checked = validate_photos(photos)
        except ListingValidationError as exc:
            field_errors.update(exc.field_errors)
        if field_errors:
            raise ListingValidationError(field_errors)

        now = self._clock.now()
        with transaction.atomic():
            listing = Listing.objects.create(
                seller_id=actor.user_id,
                created_at=now,
                updated_at=now,
                expires_at=now + LISTING_LIFETIME,
                status=Listing.Status.ACTIVE,
                **clean,
            )
            self._save_photos(listing, checked)
        return _to_dto(listing)

    def edit_listing(
        self,
        *,
        actor: Actor,
        listing_id: int,
        data: dict,
        photos: list[UploadedFile] | None = None,
    ) -> ListingDTO:
        require_marketplace_user(actor)
        clean = validate_fields(data)
        checked = validate_photos(photos) if photos else None
        with transaction.atomic():
            listing = self._lock_owned_editable(actor, listing_id)
            for key, value in clean.items():
                setattr(listing, key, value)
            listing.updated_at = self._clock.now()
            listing.save()
            if checked is not None:
                listing.photos.all().delete()
                self._save_photos(listing, checked)
        return _to_dto(listing)

    def withdraw_listing(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        require_marketplace_user(actor)
        with transaction.atomic():
            listing = self._lock_owned_editable(actor, listing_id)
            listing.status = Listing.Status.WITHDRAWN
            listing.updated_at = self._clock.now()
            listing.save(update_fields=["status", "updated_at"])
        return _to_dto(listing)

    def expire_if_due(self, *, listing_id: int) -> bool:
        """Expire an Active Listing once now >= expires_at. Idempotent. In Hold never expires (BR-07)."""
        now = self._clock.now()
        updated = Listing.objects.filter(
            id=listing_id, status=Listing.Status.ACTIVE, expires_at__lte=now
        ).update(status=Listing.Status.EXPIRED, updated_at=now)
        return updated == 1

    # ---- S4-lite: expiry job, Mark Sold, Renew --------------------------
    def expire_due_listings(self) -> int:
        """FR-05 / BR-06: Active and now >= expires_at -> Expired. In Hold is untouched (BR-07).
        Idempotent: a second run at the same time changes nothing."""
        now = self._clock.now()
        return Listing.objects.filter(status=Listing.Status.ACTIVE, expires_at__lte=now).update(
            status=Listing.Status.EXPIRED, updated_at=now
        )

    def mark_sold(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        """FR-07 / BR-10: Seller sold it outside the system; only without a Deal in Hold."""
        require_marketplace_user(actor)
        with transaction.atomic():
            listing = self._lock_owned_editable(actor, listing_id)
            listing.status = Listing.Status.SOLD
            listing.updated_at = self._clock.now()
            listing.save(update_fields=["status", "updated_at"])
        return _to_dto(listing)

    def renew(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        """FR-06 / AC-06b: expiry moves to 14 days from now. Active only."""
        require_marketplace_user(actor)
        now = self._clock.now()
        with transaction.atomic():
            listing = self._lock_owned_editable(actor, listing_id)
            if listing.expires_at <= now:
                raise StateTransitionError("This Listing has already expired.")
            listing.expires_at = now + LISTING_LIFETIME
            listing.reminder_sent_at = None
            listing.updated_at = now
            listing.save(update_fields=["expires_at", "reminder_sent_at", "updated_at"])
        return _to_dto(listing)

    # ---- S4b: Relist and expiry Reminder (FR-06) -------------------------
    def relist(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        """AC-06c: an Expired Listing becomes Active for 14 days from now."""
        require_marketplace_user(actor)
        now = self._clock.now()
        with transaction.atomic():
            listing = Listing.objects.select_for_update().filter(id=listing_id).first()
            if listing is None:
                raise NotFoundError("This Listing does not exist.")
            if listing.seller_id != actor.user_id:
                raise PermissionDeniedError("You can only relist your own Listings.")
            if listing.status != Listing.Status.EXPIRED:
                raise StateTransitionError("Only Expired Listings can be relisted.")
            listing.status = Listing.Status.ACTIVE
            listing.expires_at = now + LISTING_LIFETIME
            listing.reminder_sent_at = None
            listing.updated_at = now
            listing.save(update_fields=["status", "expires_at", "reminder_sent_at", "updated_at"])
        return _to_dto(listing)

    def send_expiry_reminders(self, *, notifications, user_lookup) -> int:
        """FR-06 / AC-06a: email the Seller once when an Active Listing is within
        REMINDER_BEFORE of expiry (OQ-07 default: 2 days). Idempotent."""
        now = self._clock.now()
        due = Listing.objects.filter(
            status=Listing.Status.ACTIVE,
            reminder_sent_at__isnull=True,
            expires_at__gt=now,
            expires_at__lte=now + REMINDER_BEFORE,
        )
        sent = 0
        for listing in due:
            user = user_lookup.get_user_by_id(user_id=listing.seller_id)
            if user is not None:
                notifications.enqueue(
                    to_email=user.email,
                    kind="listing_expiry_reminder",
                    subject=f"Your Listing '{listing.title}' expires soon",
                    body=f"It expires on {listing.expires_at:%d %b %Y %H:%M} UTC. Renew it from your Listing page to keep it visible.",
                    data={"listing_id": listing.id},
                )
            Listing.objects.filter(id=listing.id).update(reminder_sent_at=now)
            sent += 1
        return sent

    # ---- S7b: Admin removal (FR-13) ----------------------------------------
    def remove_listing(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        """AC-13a: Admin removes a Listing; it is hidden from search. A Listing In Hold
        must have its Deal decided first."""
        from shared_kernel.access import require_admin

        require_admin(actor)
        now = self._clock.now()
        with transaction.atomic():
            listing = Listing.objects.select_for_update().filter(id=listing_id).first()
            if listing is None:
                raise NotFoundError("This Listing does not exist.")
            if listing.status == Listing.Status.IN_HOLD:
                raise StateTransitionError("Decide the Deal on this Listing before removing it.")
            if listing.status in (Listing.Status.SOLD, Listing.Status.REMOVED):
                raise StateTransitionError("This Listing is already closed.")
            listing.status = Listing.Status.REMOVED
            listing.updated_at = now
            listing.save(update_fields=["status", "updated_at"])
        return _to_dto(listing)

    def get_listing_summary(self, *, listing_id: int) -> ListingDTO | None:
        """Internal read for other modules (messaging, moderation); no visibility filter."""
        listing = Listing.objects.prefetch_related("photos").filter(id=listing_id).first()
        return _to_dto(listing) if listing else None

    # ---- deal hooks (called by escrow inside its transaction, ADR-003) ----
    def mark_in_hold(self, *, listing_id: int, buyer_id: int) -> tuple[int, int]:
        """Lock the Listing row and move Active -> In Hold. Returns (seller_id, price_pkr).

        Must run inside the caller's transaction.atomic(). The row lock makes a
        second concurrent Buyer wait, then see the Listing as no longer available (BR-16).
        """
        now = self._clock.now()
        listing = Listing.objects.select_for_update().filter(id=listing_id).first()
        if listing is None:
            raise NotFoundError("This Listing does not exist.")
        if listing.seller_id == buyer_id:
            raise PermissionDeniedError("You cannot buy your own Listing.")  # BR-15
        if listing.status != Listing.Status.ACTIVE or listing.expires_at <= now:
            raise ConflictError("This Listing is no longer available.")  # BR-09 / BR-16
        listing.status = Listing.Status.IN_HOLD
        listing.remaining_seconds = int((listing.expires_at - now).total_seconds())  # BR-07
        listing.updated_at = now
        listing.save(update_fields=["status", "remaining_seconds", "updated_at"])
        return listing.seller_id, listing.price_pkr

    def return_to_active_after_refund(self, *, listing_id: int) -> None:
        """BR-23: new expiry = now + Remaining period, but at least 3 days."""
        now = self._clock.now()
        listing = Listing.objects.select_for_update().filter(id=listing_id).first()
        if listing is None or listing.status != Listing.Status.IN_HOLD:
            raise StateTransitionError("Listing is not In Hold.")
        remaining = timedelta(seconds=listing.remaining_seconds or 0)
        listing.expires_at = now + max(remaining, MIN_RESUME_AFTER_REFUND)
        listing.status = Listing.Status.ACTIVE
        listing.remaining_seconds = None
        listing.updated_at = now
        listing.save(update_fields=["expires_at", "status", "remaining_seconds", "updated_at"])

    def mark_sold_from_deal(self, *, listing_id: int) -> None:
        now = self._clock.now()
        updated = Listing.objects.filter(id=listing_id, status=Listing.Status.IN_HOLD).update(
            status=Listing.Status.SOLD, updated_at=now
        )
        if updated != 1:
            raise StateTransitionError("Listing is not In Hold.")

    # ---- queries --------------------------------------------------------
    def get_listing(self, *, actor: Actor, listing_id: int) -> ListingDTO:
        """Return a listing. Non-owners only see Active, unexpired ones (BR-09)."""
        listing = Listing.objects.prefetch_related("photos").filter(id=listing_id).first()
        if listing is None:
            raise NotFoundError("This Listing does not exist.")
        self.expire_if_due(listing_id=listing.id)
        listing.refresh_from_db()
        if listing.seller_id != actor.user_id and (
            listing.status != Listing.Status.ACTIVE or listing.seller_id in blocked_user_ids()  # BR-19
        ):
            raise NotFoundError("This Listing is no longer available.")
        return _to_dto(listing)

    def search_listings(
        self, *, query: str = "", category: str = "", limit: int = 50
    ) -> list[ListingDTO]:
        """FR-04 / BR-09: only Active, unexpired Listings. Keyword matches title,
        description or Category name (case-insensitive)."""
        now = self._clock.now()
        qs = Listing.objects.filter(status=Listing.Status.ACTIVE, expires_at__gt=now).exclude(
            seller_id__in=blocked_user_ids()  # BR-19
        )
        if category:
            if category not in CATEGORIES:
                raise ListingValidationError({"category": "Unknown Category."})
            qs = qs.filter(category=category)
        query = (query or "").strip()
        if len(query) > 100:
            raise ListingValidationError({"q": "Search text must be at most 100 characters."})
        if query:
            match = Q(title__icontains=query) | Q(description__icontains=query)
            cat_hits = [k for k, label in CATEGORIES.items() if query.lower() in label.lower()]
            if cat_hits:
                match |= Q(category__in=cat_hits)
            qs = qs.filter(match)
        qs = qs.prefetch_related("photos")[:limit]
        return [_to_dto(item) for item in qs]

    def list_seller_listings(self, *, actor: Actor) -> list[ListingDTO]:
        require_marketplace_user(actor)
        qs = Listing.objects.filter(seller_id=actor.user_id).prefetch_related("photos")
        return [_to_dto(item) for item in qs]

    def get_photo_file(self, *, actor: Actor, photo_id: int):
        photo = ListingPhoto.objects.select_related("listing").filter(id=photo_id).first()
        if photo is None:
            raise NotFoundError("Photo not found.")
        self.get_listing(actor=actor, listing_id=photo.listing_id)  # same visibility rule
        return photo.image, photo.content_type

    # ---- helpers --------------------------------------------------------
    def _lock_owned_editable(self, actor: Actor, listing_id: int) -> Listing:
        listing = Listing.objects.select_for_update().filter(id=listing_id).first()
        if listing is None:
            raise NotFoundError("This Listing does not exist.")
        if listing.seller_id != actor.user_id:
            raise PermissionDeniedError("You can only change your own Listings.")
        if listing.status == Listing.Status.IN_HOLD:
            raise StateTransitionError("A Listing In Hold cannot be changed while its Deal is open.")
        if listing.status != Listing.Status.ACTIVE:
            raise StateTransitionError("Only Active Listings can be changed.")
        return listing

    @staticmethod
    def _save_photos(listing: Listing, checked: list[tuple[UploadedFile, str]]) -> None:
        for position, (upload, kind) in enumerate(checked):
            ListingPhoto.objects.create(
                listing=listing,
                image=upload,
                content_type=kind,
                size_bytes=upload.size,
                position=position,
            )
