"""Domain exception hierarchy shared across CampusTrade modules."""


class DomainError(Exception):
    """Base error for all CampusTrade business-rule violations."""

    code: str = "domain_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class ValidationError(DomainError):
    code = "validation_error"


class AuthenticationRequiredError(DomainError):
    code = "authentication_required"


class AuthenticationFailedError(DomainError):
    code = "authentication_failed"


class PermissionDeniedError(DomainError):
    code = "permission_denied"


class NotFoundError(DomainError):
    code = "not_found"


class ConflictError(DomainError):
    code = "conflict"


class StateTransitionError(DomainError):
    code = "invalid_state_transition"


class InsufficientFundsError(DomainError):
    code = "insufficient_funds"


class TokenError(DomainError):
    """Base error for single-use verification and reset token failures (G-07)."""

    code = "token_error"


class TokenInvalidError(TokenError):
    code = "token_invalid"


class TokenExpiredError(TokenError):
    code = "token_expired"


class TokenUsedError(TokenError):
    code = "token_used"


class PortNotConnectedError(RuntimeError):
    """Raised at startup or lookup when a required module port is not wired."""
