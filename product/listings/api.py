"""Public API facade for the listings module.

Other modules may only interact with listings through this facade or wired ports
(never by importing listings.models directly - Rule X-1 / D-2).
"""

from listings.services import (
    CATEGORIES,
    CONDITIONS,
    LISTING_LIFETIME,
    MAX_PHOTO_BYTES,
    MAX_PHOTOS,
    ListingDTO,
    ListingService,
    ListingValidationError,
)

__all__ = [
    "CATEGORIES",
    "CONDITIONS",
    "LISTING_LIFETIME",
    "MAX_PHOTO_BYTES",
    "MAX_PHOTOS",
    "ListingDTO",
    "ListingService",
    "ListingValidationError",
]


def send_expiry_reminders(*, clock, notifications) -> int:
    "Scheduler entry point for FR-06 Reminders."
    from accounts.api import get_configured_accounts_service

    return ListingService(clock=clock).send_expiry_reminders(notifications=notifications, user_lookup=get_configured_accounts_service())
