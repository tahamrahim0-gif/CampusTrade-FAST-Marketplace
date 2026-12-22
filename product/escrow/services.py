"""Escrow wallet provisioning and ledger services (S1a: FR-15, BR-20, G-14, E-3)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shared_kernel.clock import Clock
from shared_kernel.errors import ConflictError, ValidationError
from shared_kernel.money import Money

INITIAL_BALANCE_LEDGER_REASON = "initial balance"


@dataclass(frozen=True)
class WalletDTO:
    id: int
    user_id: int
    available_pkr: int
    held_pkr: int
    created_at: datetime
    updated_at: datetime

    @property
    def total_pkr(self) -> int:
        return self.available_pkr + self.held_pkr


@dataclass(frozen=True)
class LedgerEntryDTO:
    id: int
    wallet_id: int
    user_id: int
    entry_type: str
    amount_pkr: int
    reason: str
    reference_id: int | None
    balance_after_available_pkr: int
    balance_after_held_pkr: int
    created_at: datetime


def _wallet_to_dto(row: Any) -> WalletDTO:
    return WalletDTO(
        id=row.id,
        user_id=row.user_id,
        available_pkr=row.available_pkr,
        held_pkr=row.held_pkr,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _ledger_to_dto(row: Any) -> LedgerEntryDTO:
    return LedgerEntryDTO(
        id=row.id,
        wallet_id=row.wallet_id,
        user_id=row.user_id,
        entry_type=row.entry_type,
        amount_pkr=row.amount_pkr,
        reason=row.reason,
        reference_id=row.reference_id,
        balance_after_available_pkr=row.balance_after_available_pkr,
        balance_after_held_pkr=row.balance_after_held_pkr,
        created_at=row.created_at,
    )


class EscrowWalletService:
    """PostgreSQL-backed WalletPort implementation owned by the escrow module."""

    def __init__(self, *, clock: Clock) -> None:
        self._clock = clock

    def create_initial_wallet(self, *, user_id: int) -> WalletDTO:
        """Create a PKR 100,000 simulated wallet and opening 'initial balance' ledger entry.

        Runs inside the caller's active transaction (or its own atomic block) so
        email verification and wallet provisioning succeed or roll back together.
        """
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ValidationError("A positive integer user_id is required.")

        from django.conf import settings
        from django.db import IntegrityError, transaction
        from escrow.models import LedgerEntry, Wallet

        initial_amount = Money(int(getattr(settings, "INITIAL_WALLET_PKR", 100_000)))
        if initial_amount.amount <= 0:
            raise ValidationError("Initial wallet balance must be positive.")

        now = self._clock.now()
        try:
            with transaction.atomic():
                if Wallet.objects.filter(user_id=user_id).exists():
                    raise ConflictError(
                        f"Wallet already exists for user_id={user_id}."
                    )
                wallet = Wallet.objects.create(
                    user_id=user_id,
                    available_pkr=initial_amount.amount,
                    held_pkr=0,
                    created_at=now,
                    updated_at=now,
                )
                LedgerEntry.objects.create(
                    wallet=wallet,
                    user_id=user_id,
                    entry_type=LedgerEntry.EntryType.CREDIT,
                    amount_pkr=initial_amount.amount,
                    reason=INITIAL_BALANCE_LEDGER_REASON,
                    reference_id=None,
                    balance_after_available_pkr=initial_amount.amount,
                    balance_after_held_pkr=0,
                    created_at=now,
                )
        except IntegrityError as exc:
            raise ConflictError(
                f"Wallet already exists for user_id={user_id}."
            ) from exc

        return _wallet_to_dto(wallet)

    def get_wallet(self, *, user_id: int) -> WalletDTO | None:
        from escrow.models import Wallet

        row = Wallet.objects.filter(user_id=user_id).first()
        return _wallet_to_dto(row) if row is not None else None

    def list_ledger_entries(self, *, user_id: int) -> list[LedgerEntryDTO]:
        from escrow.models import LedgerEntry

        rows = LedgerEntry.objects.filter(user_id=user_id).order_by("id")
        return [_ledger_to_dto(row) for row in rows]

    def total_system_pkr(self) -> int:
        from django.db.models import Sum
        from escrow.models import Wallet

        agg = Wallet.objects.aggregate(
            avail=Sum("available_pkr"),
            held=Sum("held_pkr"),
        )
        return int(agg["avail"] or 0) + int(agg["held"] or 0)
