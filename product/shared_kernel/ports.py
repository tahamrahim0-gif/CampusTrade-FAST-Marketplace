"""Cross-module port Protocols wired by config/wiring.py at startup (ADR-007)."""

from typing import Any, Protocol, runtime_checkable

PORT_CLOCK = "clock"
PORT_NOTIFICATIONS = "notifications"
PORT_WALLET = "wallet"

# Required ports that MUST be connected at startup (verified in config/wiring.py).
REQUIRED_PORTS: tuple[str, ...] = (
    PORT_CLOCK,
    PORT_NOTIFICATIONS,
    PORT_WALLET,
)


@runtime_checkable
class NotificationPort(Protocol):
    """Port for queuing transactional emails (implemented by notifications outbox)."""

    def enqueue(
        self,
        *,
        to_email: str,
        kind: str,
        subject: str,
        body: str,
        data: dict[str, Any] | None = None,
    ) -> int:
        ...


@runtime_checkable
class WalletPort(Protocol):
    """Port for provisioning a user's initial wallet on verification (S1a / ADR-007).

    Implemented by escrow so accounts never imports escrow directly (Rule X-1).
    """

    def create_initial_wallet(self, *, user_id: int) -> Any:
        ...
