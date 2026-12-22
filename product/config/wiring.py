"""Composition root: connects module ports at startup and verifies none are missing."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from accounts.api import AccountsService, configure_accounts
from escrow.api import DealService, EscrowWalletService
from messaging.api import MessagingService
from moderation.api import ModerationService
from listings.api import ListingService
from notifications.api import OutboxNotificationService
from scheduler.api import configure_scheduler
from shared_kernel.clock import Clock, SystemClock
from shared_kernel.errors import PortNotConnectedError
from shared_kernel.ports import (
    PORT_CLOCK,
    PORT_NOTIFICATIONS,
    PORT_WALLET,
    REQUIRED_PORTS,
)


class PortRegistry:
    """Holds wired port implementations and enforces fail-fast startup checks."""

    def __init__(self) -> None:
        self._ports: dict[str, Any] = {}

    def register(self, name: str, implementation: Any) -> None:
        if implementation is None:
            raise PortNotConnectedError(f"Cannot register None for port '{name}'.")
        self._ports[name] = implementation

    def get(self, name: str) -> Any:
        if name not in self._ports:
            raise PortNotConnectedError(
                f"Required port '{name}' is not connected. "
                "Ensure config.wiring.wire_default_ports() ran at startup."
            )
        return self._ports[name]

    def clear(self) -> None:
        self._ports.clear()

    def connected_names(self) -> tuple[str, ...]:
        return tuple(sorted(self._ports.keys()))

    def verify_all_connected(
        self, required_ports: Iterable[str] = REQUIRED_PORTS
    ) -> None:
        missing = [name for name in required_ports if name not in self._ports]
        if missing:
            raise PortNotConnectedError(
                "Startup aborted: required port(s) not connected: "
                + ", ".join(missing)
            )


# Process-wide registry used by the running Django application
registry = PortRegistry()


def wire_default_ports(
    target: PortRegistry | None = None,
    *,
    clock: Clock | None = None,
    notifications: Any | None = None,
    wallet: Any | None = None,
    verify: bool = True,
) -> PortRegistry:
    """Wire all default CampusTrade ports and verify completeness."""
    reg = target if target is not None else registry
    clock_impl = clock if clock is not None else SystemClock()
    notif_impl = (
        notifications
        if notifications is not None
        else OutboxNotificationService(clock=clock_impl)
    )
    wallet_impl = (
        wallet if wallet is not None else EscrowWalletService(clock=clock_impl)
    )

    reg.register(PORT_CLOCK, clock_impl)
    reg.register(PORT_NOTIFICATIONS, notif_impl)
    reg.register(PORT_WALLET, wallet_impl)

    if reg is registry:
        configure_scheduler(clock=clock_impl, notifications=notif_impl)
        configure_accounts(
            clock=clock_impl,
            notifications=notif_impl,
            wallet_port=wallet_impl,
        )

    if verify:
        reg.verify_all_connected(REQUIRED_PORTS)
    return reg


def get_clock() -> Clock:
    """Convenience accessor for the wired Clock port."""
    return registry.get(PORT_CLOCK)


def get_notifications() -> Any:
    """Convenience accessor for the wired NotificationPort."""
    return registry.get(PORT_NOTIFICATIONS)


def get_wallet_service() -> Any:
    """Convenience accessor for the wired WalletPort / EscrowWalletService."""
    return registry.get(PORT_WALLET)


def get_accounts_service() -> AccountsService:
    """Construct AccountsService wired with the active Clock, Notifications, and Wallet ports."""
    return AccountsService(
        clock=get_clock(),
        notifications=get_notifications(),
        wallet_port=get_wallet_service(),
    )


def get_deal_service() -> DealService:
    """Construct DealService wired with Clock, Notifications, Listings and Accounts (S5)."""
    return DealService(
        clock=get_clock(),
        notifications=get_notifications(),
        listings=get_listing_service(),
        user_lookup=get_accounts_service(),
    )


def get_listing_service() -> ListingService:
    """Construct ListingService wired with the active Clock (S2)."""
    return ListingService(clock=get_clock())



def get_messaging_service() -> MessagingService:
    return MessagingService(clock=get_clock(), notifications=get_notifications(), listings=get_listing_service(), user_lookup=get_accounts_service())


def get_moderation_service() -> ModerationService:
    return ModerationService(clock=get_clock(), notifications=get_notifications(), listings=get_listing_service(), accounts=get_accounts_service())
