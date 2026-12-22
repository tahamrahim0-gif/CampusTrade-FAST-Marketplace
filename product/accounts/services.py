"""Accounts domain services for S1a (Register/Verify) and S1b (Login/Reset/Admin/Guards)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import secrets
from typing import Any

from accounts.validators import (
    normalize_and_validate_email,
    normalize_full_name,
    validate_password,
)
from shared_kernel.access import (
    require_admin,
    require_authenticated,
    require_role,
    require_system,
)
from shared_kernel.actor import VISITOR_ACTOR, Actor, ActorRole, ActorStatus
from shared_kernel.clock import Clock
from shared_kernel.errors import (
    AuthenticationFailedError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
    TokenExpiredError,
    TokenInvalidError,
    TokenUsedError,
    ValidationError,
)
from shared_kernel.ports import NotificationPort, WalletPort


@dataclass(frozen=True)
class UserDTO:
    id: int
    email: str
    full_name: str
    role: str
    status: str
    created_at: datetime
    updated_at: datetime
    verified_at: datetime | None
    suspended_until: datetime | None = None
    banned_at: datetime | None = None
    session_version: int = 1


@dataclass(frozen=True)
class RegistrationResultDTO:
    user: UserDTO
    outbox_id: int
    verification_expires_at: datetime


@dataclass(frozen=True)
class VerificationResultDTO:
    user: UserDTO
    wallet: Any


@dataclass(frozen=True)
class LoginResultDTO:
    user: UserDTO
    session_version: int


@dataclass(frozen=True)
class PasswordResetRequestDTO:
    queued: bool
    outbox_id: int | None
    expires_at: datetime | None


@dataclass(frozen=True)
class AdminAccountSummaryDTO:
    total_users: int
    active_users: int
    unverified_users: int
    suspended_users: int
    banned_users: int
    admin_users: int


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _user_to_dto(user: Any) -> UserDTO:
    return UserDTO(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        status=user.status,
        created_at=user.created_at,
        updated_at=user.updated_at,
        verified_at=user.verified_at,
        suspended_until=user.suspended_until,
        banned_at=user.banned_at,
        session_version=user.session_version,
    )


class AccountsService:
    """Handles registration, verification, login, password reset, status guards, and admin creation."""

    def __init__(
        self,
        *,
        clock: Clock,
        notifications: NotificationPort,
        wallet_port: WalletPort,
    ) -> None:
        self._clock = clock
        self._notifications = notifications
        self._wallet_port = wallet_port

    # ------------------------------------------------------------------
    # S1a: Registration & Email Verification
    # ------------------------------------------------------------------
    def _issue_verification_token_and_enqueue(
        self,
        *,
        user: Any,
        now: datetime,
        verify_url_base: str = "",
    ) -> tuple[int, datetime]:
        from django.conf import settings
        from accounts.models import VerificationToken

        ttl_hours = int(getattr(settings, "VERIFICATION_TOKEN_HOURS", 24))
        expires_at = now + timedelta(hours=ttl_hours)

        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(raw_token)

        VerificationToken.objects.create(
            user=user,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
            used_at=None,
            invalidated_at=None,
        )

        verify_path = f"/accounts/verify/{raw_token}/"
        verify_link = (
            f"{verify_url_base.rstrip('/')}{verify_path}"
            if verify_url_base
            else verify_path
        )

        greeting = f"Hi {user.full_name}," if user.full_name else "Hi,"
        body = (
            f"{greeting}\n\n"
            "Welcome to CampusTrade! Please verify your FAST university email "
            f"within {ttl_hours} hours by visiting the link below:\n\n"
            f"  {verify_link}\n\n"
            "Once verified, your simulated CampusTrade wallet will be credited with "
            "PKR 100,000.\n"
        )

        outbox_id = self._notifications.enqueue(
            to_email=user.email,
            kind="account_verification",
            subject="Verify your CampusTrade account",
            body=body,
            data={
                "user_id": user.id,
                "token": raw_token,
                "verify_path": verify_path,
            },
        )
        return outbox_id, expires_at

    def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str = "",
        verify_url_base: str = "",
    ) -> RegistrationResultDTO:
        """Register an unverified FAST student account and enqueue verification email."""
        from django.conf import settings
        from django.db import IntegrityError, transaction
        from accounts.models import User

        accepted_domains = getattr(settings, "ACCEPTED_EMAIL_DOMAINS", ["nu.edu.pk"])
        min_pw_len = int(getattr(settings, "MIN_PASSWORD_LENGTH", 8))

        normalized_email = normalize_and_validate_email(
            email, accepted_domains=accepted_domains
        )
        valid_password = validate_password(password, min_length=min_pw_len)
        cleaned_name = normalize_full_name(full_name)

        now = self._clock.now()

        try:
            with transaction.atomic():
                if User.objects.filter(email__iexact=normalized_email).exists():
                    raise ConflictError(
                        "An account with this email address already exists."
                    )

                user = User(
                    email=normalized_email,
                    full_name=cleaned_name,
                    role=User.Role.USER,
                    status=User.Status.UNVERIFIED,
                    session_version=1,
                    created_at=now,
                    updated_at=now,
                    verified_at=None,
                )
                user.set_password(valid_password)
                user.save()

                outbox_id, expires_at = self._issue_verification_token_and_enqueue(
                    user=user,
                    now=now,
                    verify_url_base=verify_url_base,
                )
        except IntegrityError as exc:
            raise ConflictError(
                "An account with this email address already exists."
            ) from exc

        return RegistrationResultDTO(
            user=_user_to_dto(user),
            outbox_id=outbox_id,
            verification_expires_at=expires_at,
        )

    def verify_email(self, *, raw_token: str) -> VerificationResultDTO:
        """Verify a user's email and atomically provision their PKR 100,000 wallet.

        BVA at 24h: valid when now < expires_at; expired when now >= expires_at.
        """
        if not isinstance(raw_token, str) or not raw_token.strip():
            raise TokenInvalidError("Verification link is invalid.")

        from django.db import transaction
        from accounts.models import User, VerificationToken

        token_hash = _hash_token(raw_token.strip())
        now = self._clock.now()

        with transaction.atomic():
            token = (
                VerificationToken.objects.select_for_update()
                .select_related("user")
                .filter(token_hash=token_hash)
                .first()
            )
            if token is None:
                raise TokenInvalidError("Verification link is invalid or tampered.")

            if token.used_at is not None:
                raise TokenUsedError("This verification link has already been used.")

            if token.invalidated_at is not None:
                raise TokenInvalidError(
                    "This verification link has been replaced by a newer link."
                )

            if now >= token.expires_at:
                raise TokenExpiredError("This verification link has expired.")

            user = User.objects.select_for_update().get(id=token.user_id)
            if user.status != User.Status.UNVERIFIED or user.verified_at is not None:
                raise TokenUsedError("This account is already verified.")

            token.used_at = now
            token.save(update_fields=["used_at"])

            VerificationToken.objects.filter(
                user_id=user.id,
                used_at__isnull=True,
                invalidated_at__isnull=True,
            ).exclude(id=token.id).update(invalidated_at=now)

            user.status = User.Status.ACTIVE
            user.verified_at = now
            user.updated_at = now
            user.save(update_fields=["status", "verified_at", "updated_at"])

            wallet = self._wallet_port.create_initial_wallet(user_id=user.id)

        return VerificationResultDTO(
            user=_user_to_dto(user),
            wallet=wallet,
        )

    def resend_verification(
        self,
        *,
        email: str,
        verify_url_base: str = "",
    ) -> RegistrationResultDTO:
        """Invalidate any older unused verification links and enqueue a fresh link (G-07)."""
        from django.conf import settings
        from django.db import transaction
        from accounts.models import User, VerificationToken

        accepted_domains = getattr(settings, "ACCEPTED_EMAIL_DOMAINS", ["nu.edu.pk"])
        normalized_email = normalize_and_validate_email(
            email, accepted_domains=accepted_domains
        )
        now = self._clock.now()

        with transaction.atomic():
            user = (
                User.objects.select_for_update()
                .filter(email__iexact=normalized_email)
                .first()
            )
            if user is None:
                raise NotFoundError("No account found with that email address.")

            if user.status != User.Status.UNVERIFIED:
                raise ConflictError("This account is already verified.")

            VerificationToken.objects.filter(
                user_id=user.id,
                used_at__isnull=True,
                invalidated_at__isnull=True,
            ).update(invalidated_at=now)

            outbox_id, expires_at = self._issue_verification_token_and_enqueue(
                user=user,
                now=now,
                verify_url_base=verify_url_base,
            )

        return RegistrationResultDTO(
            user=_user_to_dto(user),
            outbox_id=outbox_id,
            verification_expires_at=expires_at,
        )

    # ------------------------------------------------------------------
    # S1b: Login, Session Validation, Password Reset, Admin & Status Ops
    # ------------------------------------------------------------------
    def authenticate(self, *, email: str, password: str) -> LoginResultDTO:
        """Authenticate a user by email & password and enforce account status (FR-01, AC-01c).

        Refuses unverified, suspended, and banned accounts with clear errors.
        """
        if not isinstance(email, str) or not email.strip():
            raise ValidationError("Email address is required.")
        if not isinstance(password, str) or not password:
            raise ValidationError("Password is required.")

        from accounts.models import User

        cleaned_email = email.strip().lower()
        user = User.objects.filter(email__iexact=cleaned_email).first()

        if user is None or not user.check_password(password):
            raise AuthenticationFailedError("Invalid email or password.")

        if user.status == User.Status.UNVERIFIED:
            raise PermissionDeniedError(
                "Please verify your FAST university email before logging in.",
                code="account_unverified",
            )
        if user.status == User.Status.SUSPENDED:
            if user.suspended_until is not None:
                until_str = user.suspended_until.strftime("%Y-%m-%d %H:%M UTC")
                raise PermissionDeniedError(
                    f"Your account is suspended until {until_str} and cannot log in.",
                    code="account_suspended",
                )
            raise PermissionDeniedError(
                "Your account is currently suspended and cannot log in.",
                code="account_suspended",
            )
        if user.status == User.Status.BANNED:
            raise PermissionDeniedError(
                "Your account has been permanently banned.",
                code="account_banned",
            )

        return LoginResultDTO(
            user=_user_to_dto(user),
            session_version=user.session_version,
        )

    def resolve_session_actor(
        self,
        *,
        user_id: int | None,
        session_version: int | None,
    ) -> tuple[Actor, str | None]:
        """Resolve an HTTP session's user_id into a live Actor.

        Immediately invalidates sessions when a user is banned, suspended,
        deleted, or has changed/reset their password (session_version mismatch).
        """
        if user_id is None:
            return VISITOR_ACTOR, None

        from accounts.models import User

        user = User.objects.filter(id=user_id).first()
        if user is None:
            return VISITOR_ACTOR, "Your session is no longer valid. Please log in again."

        if user.status == User.Status.BANNED:
            return (
                VISITOR_ACTOR,
                "Your account has been permanently banned. You have been signed out.",
            )
        if user.status == User.Status.SUSPENDED:
            return (
                VISITOR_ACTOR,
                "Your account is currently suspended. You have been signed out.",
            )
        if user.status != User.Status.ACTIVE:
            return (
                VISITOR_ACTOR,
                "Your account is not active. Please verify your email and log in again.",
            )
        if session_version is None or user.session_version != session_version:
            return (
                VISITOR_ACTOR,
                "Your session ended because your password or account security changed. Please log in again.",
            )

        actor = Actor(
            user_id=user.id,
            role=ActorRole(user.role),
            status=ActorStatus(user.status),
            email=user.email,
        )
        return actor, None

    def _issue_reset_token_and_enqueue(
        self,
        *,
        user: Any,
        now: datetime,
        reset_url_base: str = "",
    ) -> tuple[int, datetime]:
        from django.conf import settings
        from accounts.models import PasswordResetToken

        ttl_hours = int(getattr(settings, "RESET_TOKEN_HOURS", 1))
        expires_at = now + timedelta(hours=ttl_hours)

        raw_token = secrets.token_urlsafe(32)
        token_hash = _hash_token(raw_token)

        PasswordResetToken.objects.create(
            user=user,
            token_hash=token_hash,
            created_at=now,
            expires_at=expires_at,
            used_at=None,
            invalidated_at=None,
        )

        reset_path = f"/accounts/password-reset/confirm/{raw_token}/"
        reset_link = (
            f"{reset_url_base.rstrip('/')}{reset_path}"
            if reset_url_base
            else reset_path
        )

        greeting = f"Hi {user.full_name}," if user.full_name else "Hi,"
        body = (
            f"{greeting}\n\n"
            "We received a request to reset your CampusTrade password. "
            f"This single-use link expires in {ttl_hours} hour(s):\n\n"
            f"  {reset_link}\n\n"
            "If you did not request a password reset, you can safely ignore this email.\n"
        )

        outbox_id = self._notifications.enqueue(
            to_email=user.email,
            kind="password_reset",
            subject="Reset your CampusTrade password",
            body=body,
            data={
                "user_id": user.id,
                "token": raw_token,
                "reset_path": reset_path,
            },
        )
        return outbox_id, expires_at

    def request_password_reset(
        self,
        *,
        email: str,
        reset_url_base: str = "",
    ) -> PasswordResetRequestDTO:
        """Issue a single-use 1-hour password reset link for an ACTIVE account (FR-01, G-07).

        Invalidates older unused reset links. Silently no-ops (queued=False) for
        unknown, unverified, suspended, or banned emails to avoid account enumeration.
        """
        if not isinstance(email, str) or not email.strip() or "@" not in email.strip():
            raise ValidationError("Enter a valid email address.")

        from django.db import transaction
        from accounts.models import PasswordResetToken, User

        cleaned_email = email.strip().lower()
        now = self._clock.now()

        with transaction.atomic():
            user = (
                User.objects.select_for_update()
                .filter(email__iexact=cleaned_email)
                .first()
            )
            if user is None or user.status != User.Status.ACTIVE:
                return PasswordResetRequestDTO(
                    queued=False, outbox_id=None, expires_at=None
                )

            PasswordResetToken.objects.filter(
                user_id=user.id,
                used_at__isnull=True,
                invalidated_at__isnull=True,
            ).update(invalidated_at=now)

            outbox_id, expires_at = self._issue_reset_token_and_enqueue(
                user=user,
                now=now,
                reset_url_base=reset_url_base,
            )

        return PasswordResetRequestDTO(
            queued=True,
            outbox_id=outbox_id,
            expires_at=expires_at,
        )

    def _check_reset_token_state(self, *, token: Any, now: datetime) -> None:
        if token is None:
            raise TokenInvalidError("Password reset link is invalid or tampered.")
        if token.used_at is not None:
            raise TokenUsedError("This password reset link has already been used.")
        if token.invalidated_at is not None:
            raise TokenInvalidError(
                "This password reset link has been replaced by a newer link."
            )
        if now >= token.expires_at:
            raise TokenExpiredError("This password reset link has expired.")

    def validate_password_reset_token(self, *, raw_token: str) -> UserDTO:
        """Validate a password reset token without consuming it (for GET form rendering)."""
        if not isinstance(raw_token, str) or not raw_token.strip():
            raise TokenInvalidError("Password reset link is invalid.")

        from accounts.models import PasswordResetToken, User

        token_hash = _hash_token(raw_token.strip())
        now = self._clock.now()
        token = (
            PasswordResetToken.objects.select_related("user")
            .filter(token_hash=token_hash)
            .first()
        )
        self._check_reset_token_state(token=token, now=now)
        assert token is not None
        if token.user.status != User.Status.ACTIVE:
            raise PermissionDeniedError(
                "Password reset is not available for this account."
            )
        return _user_to_dto(token.user)

    def confirm_password_reset(
        self,
        *,
        raw_token: str,
        new_password: str,
    ) -> UserDTO:
        """Consume a single-use reset token, set the new password, and rotate session_version.

        BVA at 1h: valid when now < expires_at; expired when now >= expires_at.
        """
        if not isinstance(raw_token, str) or not raw_token.strip():
            raise TokenInvalidError("Password reset link is invalid.")

        from django.conf import settings
        from django.db import transaction
        from accounts.models import PasswordResetToken, User

        min_pw_len = int(getattr(settings, "MIN_PASSWORD_LENGTH", 8))
        valid_password = validate_password(new_password, min_length=min_pw_len)

        token_hash = _hash_token(raw_token.strip())
        now = self._clock.now()

        with transaction.atomic():
            token = (
                PasswordResetToken.objects.select_for_update()
                .select_related("user")
                .filter(token_hash=token_hash)
                .first()
            )
            self._check_reset_token_state(token=token, now=now)
            assert token is not None

            user = User.objects.select_for_update().get(id=token.user_id)
            if user.status != User.Status.ACTIVE:
                raise PermissionDeniedError(
                    "Password reset is not available for this account."
                )

            token.used_at = now
            token.save(update_fields=["used_at"])

            PasswordResetToken.objects.filter(
                user_id=user.id,
                used_at__isnull=True,
                invalidated_at__isnull=True,
            ).exclude(id=token.id).update(invalidated_at=now)

            user.set_password(valid_password)
            user.session_version += 1
            user.updated_at = now
            user.save(update_fields=["password", "session_version", "updated_at"])

        return _user_to_dto(user)

    def create_admin(
        self,
        *,
        actor: Actor,
        email: str,
        password: str,
        full_name: str = "",
    ) -> UserDTO:
        """Create an active Admin account (BR-18, G-04, G-08).

        Only callable by SYSTEM (via the create_admin management command).
        Admins moderate only and receive NO wallet (AA-4 / G-08).
        """
        require_system(actor)

        from django.conf import settings
        from django.db import IntegrityError, transaction
        from accounts.models import User

        accepted_domains = getattr(settings, "ACCEPTED_EMAIL_DOMAINS", ["nu.edu.pk"])
        min_pw_len = int(getattr(settings, "MIN_PASSWORD_LENGTH", 8))

        normalized_email = normalize_and_validate_email(
            email, accepted_domains=accepted_domains
        )
        valid_password = validate_password(password, min_length=min_pw_len)
        cleaned_name = normalize_full_name(full_name)
        now = self._clock.now()

        try:
            with transaction.atomic():
                if User.objects.filter(email__iexact=normalized_email).exists():
                    raise ConflictError(
                        "An account with this email address already exists."
                    )

                admin = User(
                    email=normalized_email,
                    full_name=cleaned_name,
                    role=User.Role.ADMIN,
                    status=User.Status.ACTIVE,
                    session_version=1,
                    created_at=now,
                    updated_at=now,
                    verified_at=now,
                )
                admin.set_password(valid_password)
                admin.save()
        except IntegrityError as exc:
            raise ConflictError(
                "An account with this email address already exists."
            ) from exc

        return _user_to_dto(admin)

    def suspend_user(
        self,
        *,
        actor: Actor,
        user_id: int,
        days: int | None = None,
    ) -> UserDTO:
        """Suspend a standard user for SUSPENSION_DAYS and invalidate active sessions."""
        require_admin(actor)

        from django.conf import settings
        from django.db import transaction
        from accounts.models import User

        suspension_days = (
            int(days)
            if days is not None
            else int(getattr(settings, "SUSPENSION_DAYS", 7))
        )
        if suspension_days <= 0:
            raise ValidationError("Suspension duration must be at least 1 day.")

        now = self._clock.now()

        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            if user is None:
                raise NotFoundError(f"User {user_id} not found.")
            if user.role == User.Role.ADMIN or user.id == actor.user_id:
                raise PermissionDeniedError("Admin accounts cannot be suspended.")
            if user.status == User.Status.BANNED:
                raise StateTransitionError("Cannot suspend a permanently banned user.")

            user.status = User.Status.SUSPENDED
            user.suspended_until = now + timedelta(days=suspension_days)
            user.session_version += 1
            user.updated_at = now
            user.save(
                update_fields=[
                    "status",
                    "suspended_until",
                    "session_version",
                    "updated_at",
                ]
            )

        return _user_to_dto(user)

    def ban_user(self, *, actor: Actor, user_id: int) -> UserDTO:
        """Permanently ban a standard user and invalidate active sessions immediately."""
        require_admin(actor)

        from django.db import transaction
        from accounts.models import User

        now = self._clock.now()

        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            if user is None:
                raise NotFoundError(f"User {user_id} not found.")
            if user.role == User.Role.ADMIN or user.id == actor.user_id:
                raise PermissionDeniedError("Admin accounts cannot be banned.")

            user.status = User.Status.BANNED
            user.banned_at = now
            user.suspended_until = None
            user.session_version += 1
            user.updated_at = now
            user.save(
                update_fields=[
                    "status",
                    "banned_at",
                    "suspended_until",
                    "session_version",
                    "updated_at",
                ]
            )

        return _user_to_dto(user)

    def reinstate_user(self, *, actor: Actor, user_id: int) -> UserDTO:
        """Reinstate a suspended user back to ACTIVE (bans are permanent per OQ-15)."""
        require_role(actor, {ActorRole.ADMIN, ActorRole.SYSTEM})

        from django.db import transaction
        from accounts.models import User

        now = self._clock.now()

        with transaction.atomic():
            user = User.objects.select_for_update().filter(id=user_id).first()
            if user is None:
                raise NotFoundError(f"User {user_id} not found.")
            if user.status == User.Status.BANNED:
                raise StateTransitionError(
                    "Banned accounts cannot be reinstated (ban is permanent)."
                )
            if user.status != User.Status.SUSPENDED:
                raise StateTransitionError("Only suspended accounts can be reinstated.")

            user.status = User.Status.ACTIVE
            user.suspended_until = None
            user.updated_at = now
            user.save(update_fields=["status", "suspended_until", "updated_at"])

        return _user_to_dto(user)

    def get_account_profile(self, *, actor: Actor) -> UserDTO:
        """Return the authenticated actor's profile (enforces active auth)."""
        require_authenticated(actor)
        assert actor.user_id is not None
        user = self.get_user_by_id(user_id=actor.user_id)
        if user is None:
            raise NotFoundError("Account not found.")
        return user

    def get_admin_summary(self, *, actor: Actor) -> AdminAccountSummaryDTO:
        """Return account counts for the Admin panel (enforces ADMIN role)."""
        require_admin(actor)

        from accounts.models import User

        return AdminAccountSummaryDTO(
            total_users=User.objects.count(),
            active_users=User.objects.filter(
                role=User.Role.USER, status=User.Status.ACTIVE
            ).count(),
            unverified_users=User.objects.filter(
                status=User.Status.UNVERIFIED
            ).count(),
            suspended_users=User.objects.filter(
                status=User.Status.SUSPENDED
            ).count(),
            banned_users=User.objects.filter(status=User.Status.BANNED).count(),
            admin_users=User.objects.filter(role=User.Role.ADMIN).count(),
        )

    def get_user_by_email(self, *, email: str) -> UserDTO | None:
        from accounts.models import User

        cleaned = (email or "").strip().lower()
        if not cleaned:
            return None
        user = User.objects.filter(email__iexact=cleaned).first()
        return _user_to_dto(user) if user is not None else None

    def get_user_by_id(self, *, user_id: int) -> UserDTO | None:
        from accounts.models import User

        user = User.objects.filter(id=user_id).first()
        return _user_to_dto(user) if user is not None else None


def blocked_user_ids() -> list[int]:
    "BR-19: ids of suspended or banned Users, whose Listings must be hidden from search."
    from accounts.models import User

    return list(User.objects.filter(status__in=[User.Status.SUSPENDED, User.Status.BANNED]).values_list("id", flat=True))
