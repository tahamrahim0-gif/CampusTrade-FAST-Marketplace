"""Centralized authorization helpers shared by domain services."""

from collections.abc import Iterable

from shared_kernel.actor import Actor, ActorRole, ActorStatus
from shared_kernel.errors import AuthenticationRequiredError, PermissionDeniedError


def require_authenticated(actor: Actor) -> None:
    """Require a logged-in User or Admin with ACTIVE status."""
    if not actor.is_authenticated:
        raise AuthenticationRequiredError("Authentication is required for this action.")
    if actor.status != ActorStatus.ACTIVE:
        raise PermissionDeniedError(
            f"Account status '{actor.status.value}' does not permit this action."
        )


def require_role(actor: Actor, allowed_roles: Iterable[ActorRole]) -> None:
    """Require actor to hold one of allowed_roles (and be active if user/admin)."""
    allowed = set(allowed_roles)
    if actor.role == ActorRole.VISITOR and ActorRole.VISITOR not in allowed:
        raise AuthenticationRequiredError("Authentication is required for this action.")
    if actor.role not in allowed:
        raise PermissionDeniedError(
            f"Role '{actor.role.value}' is not permitted to perform this action."
        )
    if actor.is_authenticated and actor.status != ActorStatus.ACTIVE:
        raise PermissionDeniedError(
            f"Account status '{actor.status.value}' does not permit this action."
        )


def require_active_user(actor: Actor) -> None:
    """Require an active standard student User account."""
    require_role(actor, {ActorRole.USER})


def require_marketplace_user(actor: Actor) -> None:
    """Enforce G-08: Admins moderate only and cannot create Listings or start Deals."""
    if actor.is_admin:
        raise PermissionDeniedError(
            "Admin accounts moderate only and cannot create Listings or start Deals."
        )
    require_active_user(actor)


def require_admin(actor: Actor) -> None:
    """Require an active Admin account."""
    require_role(actor, {ActorRole.ADMIN})


def require_system(actor: Actor) -> None:
    """Require the internal SYSTEM actor (used by Scheduler jobs)."""
    require_role(actor, {ActorRole.SYSTEM})


def require_owner_or_admin(actor: Actor, owner_id: int) -> None:
    """Allow either the resource owner (active user) or an active Admin."""
    require_authenticated(actor)
    if actor.is_admin:
        return
    if actor.user_id != owner_id:
        raise PermissionDeniedError("You do not have permission to access this resource.")
