"""Actor and Role value objects used for authorization across all modules."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from shared_kernel.errors import ValidationError


class ActorRole(str, Enum):
    VISITOR = "visitor"
    USER = "user"
    ADMIN = "admin"
    SYSTEM = "system"


class ActorStatus(str, Enum):
    UNVERIFIED = "unverified"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    BANNED = "banned"


@dataclass(frozen=True)
class Actor:
    user_id: int | None
    role: ActorRole
    status: ActorStatus = ActorStatus.ACTIVE
    email: str = ""

    def __post_init__(self) -> None:
        if self.role in (ActorRole.USER, ActorRole.ADMIN) and self.user_id is None:
            raise ValidationError(f"{self.role.value} actor must have a user_id.")
        if self.role in (ActorRole.VISITOR, ActorRole.SYSTEM) and self.user_id is not None:
            raise ValidationError(f"{self.role.value} actor must not have a user_id.")

    @property
    def is_authenticated(self) -> bool:
        return self.role in (ActorRole.USER, ActorRole.ADMIN)

    @property
    def is_user(self) -> bool:
        return self.role == ActorRole.USER

    @property
    def is_admin(self) -> bool:
        return self.role == ActorRole.ADMIN

    @property
    def is_system(self) -> bool:
        return self.role == ActorRole.SYSTEM

    @property
    def is_active(self) -> bool:
        return self.status == ActorStatus.ACTIVE


SYSTEM_ACTOR = Actor(
    user_id=None,
    role=ActorRole.SYSTEM,
    status=ActorStatus.ACTIVE,
    email="system@campustrade.local",
)

VISITOR_ACTOR = Actor(
    user_id=None,
    role=ActorRole.VISITOR,
    status=ActorStatus.ACTIVE,
    email="",
)
