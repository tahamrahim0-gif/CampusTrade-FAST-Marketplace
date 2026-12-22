"""Pure validation helpers for FAST email domains (OQ-01) and passwords (G-07)."""

from __future__ import annotations

from collections.abc import Iterable
import re

from shared_kernel.errors import ValidationError

_LOCAL_PART_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def normalize_and_validate_email(
    raw_email: str,
    *,
    accepted_domains: Iterable[str],
) -> str:
    """Normalize (trim + lowercase) and validate email against accepted FAST domains.

    OQ-01 rule: accepted if domain equals an accepted domain OR ends with
    '.' + accepted domain (e.g. nu.edu.pk and isb.nu.edu.pk pass; evilnu.edu.pk
    and nu.edu.pk.evil.com fail).
    """
    if not isinstance(raw_email, str):
        raise ValidationError("A valid university email address is required.")

    cleaned = raw_email.strip().lower()
    if not cleaned or len(cleaned) > 254:
        raise ValidationError("A valid university email address is required.")

    if any(ch.isspace() for ch in cleaned):
        raise ValidationError("Email address must not contain spaces.")

    if cleaned.count("@") != 1:
        raise ValidationError("Enter a valid email address.")

    local_part, domain = cleaned.split("@", 1)
    if (
        not local_part
        or len(local_part) > 64
        or local_part.startswith(".")
        or local_part.endswith(".")
        or ".." in local_part
        or not _LOCAL_PART_RE.match(local_part)
    ):
        raise ValidationError("Enter a valid email address.")

    if not domain or domain.startswith(".") or domain.endswith(".") or ".." in domain:
        raise ValidationError("Enter a valid email domain.")

    labels = domain.split(".")
    if len(labels) < 2 or not all(_DOMAIN_LABEL_RE.match(lbl) for lbl in labels):
        raise ValidationError("Enter a valid email domain.")

    normalized_allowed = [
        d.strip().lower().lstrip(".")
        for d in accepted_domains
        if isinstance(d, str) and d.strip()
    ]
    if not normalized_allowed:
        raise ValidationError("No accepted email domains are configured.")

    domain_ok = any(
        domain == allowed or domain.endswith(f".{allowed}")
        for allowed in normalized_allowed
    )
    if not domain_ok:
        allowed_display = ", ".join(normalized_allowed)
        raise ValidationError(
            f"Only FAST university emails ({allowed_display} or its subdomains) are allowed."
        )

    return cleaned


def validate_password(raw_password: str, *, min_length: int = 8) -> str:
    """Validate password length per G-07 (minimum 8 characters by default)."""
    if not isinstance(raw_password, str) or not raw_password:
        raise ValidationError("Password is required.")
    if not raw_password.strip():
        raise ValidationError("Password cannot be blank spaces only.")
    if len(raw_password) < min_length:
        raise ValidationError(
            f"Password must be at least {min_length} characters long."
        )
    return raw_password


def normalize_full_name(raw_name: str | None, *, max_length: int = 100) -> str:
    if raw_name is None:
        return ""
    if not isinstance(raw_name, str):
        raise ValidationError("Full name must be text.")
    cleaned = raw_name.strip()
    if len(cleaned) > max_length:
        raise ValidationError(
            f"Full name must be at most {max_length} characters long."
        )
    return cleaned
