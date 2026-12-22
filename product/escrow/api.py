"""Public API facade for the escrow module (Rule X-1 / D-2)."""

from escrow.deal_services import AUTO_RELEASE_AFTER, WARNING_BEFORE, DealDTO, DealService
from escrow.services import (
    INITIAL_BALANCE_LEDGER_REASON,
    EscrowWalletService,
    LedgerEntryDTO,
    WalletDTO,
)

__all__ = [
    "AUTO_RELEASE_AFTER",
    "DealDTO",
    "DealService",
    "EscrowWalletService",
    "INITIAL_BALANCE_LEDGER_REASON",
    "LedgerEntryDTO",
    "WalletDTO",
]


def build_deal_service(*, clock, notifications) -> DealService:
    "Factory for callers that may not import accounts (e.g. scheduler)."
    from accounts.api import get_configured_accounts_service
    from listings.api import ListingService

    return DealService(clock=clock, notifications=notifications, listings=ListingService(clock=clock), user_lookup=get_configured_accounts_service())
