"""Whole-PKR Money value object (Rule E-3).

Strictly accepts non-negative Python int values only.
Rejects bool, float, Decimal, str, None, and negative amounts.
"""

from __future__ import annotations

from dataclasses import dataclass

from shared_kernel.errors import InsufficientFundsError, ValidationError


@dataclass(frozen=True, order=True)
class Money:
    amount: int  # Whole PKR (integer, >= 0)

    def __post_init__(self) -> None:
        # In Python, bool is a subclass of int — reject bool explicitly first.
        if isinstance(self.amount, bool) or not isinstance(self.amount, int):
            raise ValidationError(
                f"Money amount must be a whole integer (PKR), got {type(self.amount).__name__}."
            )
        if self.amount < 0:
            raise ValidationError(
                f"Money amount cannot be negative (got {self.amount})."
            )

    @classmethod
    def zero(cls) -> Money:
        return cls(0)

    @classmethod
    def pkr(cls, amount: int) -> Money:
        return cls(amount)

    @property
    def is_zero(self) -> bool:
        return self.amount == 0

    def __add__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.amount + other.amount)

    def __sub__(self, other: object) -> Money:
        if not isinstance(other, Money):
            return NotImplemented
        if other.amount > self.amount:
            raise InsufficientFundsError(
                f"Cannot subtract {other} from {self}: insufficient balance."
            )
        return Money(self.amount - other.amount)

    def __str__(self) -> str:
        return f"PKR {self.amount:,}"
