"""Public API facade for the accounts module (Rule X-1 / D-2).

Wired at startup by config/wiring.py via configure_accounts() so accounts
management commands never import config directly.
"""

from __future__ import annotations

from accounts.services import (
    AccountsService,
    AdminAccountSummaryDTO,
    LoginResultDTO,
    PasswordResetRequestDTO,
    RegistrationResultDTO,
    UserDTO,
    VerificationResultDTO,
    blocked_user_ids,
)
from accounts.validators import (
    normalize_and_validate_email,
    normalize_full_name,
    validate_password,
)
from shared_kernel.clock import Clock
from shared_kernel.errors import PortNotConnectedError
from shared_kernel.ports import NotificationPort, WalletPort

_wired_clock: Clock | None = None
_wired_notifications: NotificationPort | None = None
_wired_wallet_port: WalletPort | None = None


def configure_accounts(
    *,
    clock: Clock,
    notifications: NotificationPort,
    wallet_port: WalletPort,
) -> None:
    """Called by config/wiring.py at startup to inject runtime ports into accounts."""
    global _wired_clock, _wired_notifications, _wired_wallet_port
    _wired_clock = clock
    _wired_notifications = notifications
    _wired_wallet_port = wallet_port


def get_configured_accounts_service() -> AccountsService:
    """Return an AccountsService built from the startup-wired ports."""
    if (
        _wired_clock is None
        or _wired_notifications is None
        or _wired_wallet_port is None
    ):
        raise PortNotConnectedError(
            "Accounts ports are not wired. Ensure config.wiring.wire_default_ports() ran."
        )
    return AccountsService(
        clock=_wired_clock,
        notifications=_wired_notifications,
        wallet_port=_wired_wallet_port,
    )


__all__ = [
    "AccountsService",
    "AdminAccountSummaryDTO",
    "LoginResultDTO",
    "PasswordResetRequestDTO",
    "RegistrationResultDTO",
    "UserDTO",
    "VerificationResultDTO",
    "blocked_user_ids",
    "configure_accounts",
    "get_configured_accounts_service",
    "normalize_and_validate_email",
    "normalize_full_name",
    "validate_password",
]
