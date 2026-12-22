"""Persistence models for CampusTrade Accounts (G-03, G-04, ADR-005).

Private to the accounts module — other modules must never import this file (Rule D-2).
Uses AbstractBaseUser for password hashing only (G-04); last_login is disabled (G-03).
All timestamps come exclusively from the injected Clock (Rule T-1).
"""

from django.contrib.auth.base_user import AbstractBaseUser
from django.db import models


class User(AbstractBaseUser):
    class Role(models.TextChoices):
        USER = "user", "User"
        ADMIN = "admin", "Admin"

    class Status(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        BANNED = "banned", "Banned"

    # G-03: last_login is not used (avoids Django wall-clock updates).
    last_login = None

    email = models.EmailField(max_length=254, unique=True)
    full_name = models.CharField(max_length=100, blank=True, default="")
    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.USER,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.UNVERIFIED,
        db_index=True,
    )
    # Incremented on password reset, ban, or suspension to terminate active sessions immediately.
    session_version = models.PositiveIntegerField(default=1)

    # Rule T-1: all timestamps provided explicitly by injected Clock.
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    suspended_until = models.DateTimeField(null=True, blank=True)
    banned_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        db_table = "accounts_user"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"User(id={self.id}, email={self.email}, status={self.status})"


class VerificationToken(models.Model):
    """Single-use email verification token stored as SHA-256 hash (ADR-005, G-03, G-07)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="verification_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    invalidated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_verification_token"
        ordering = ["id"]
        indexes = [
            models.Index(
                fields=["user", "used_at", "invalidated_at"],
                name="acct_vtok_active_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"VerificationToken(id={self.id}, user_id={self.user_id})"


class PasswordResetToken(models.Model):
    """Single-use password reset token stored as SHA-256 hash (ADR-005, G-03, G-07)."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    invalidated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_password_reset_token"
        ordering = ["id"]
        indexes = [
            models.Index(
                fields=["user", "used_at", "invalidated_at"],
                name="acct_rtok_active_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"PasswordResetToken(id={self.id}, user_id={self.user_id})"
