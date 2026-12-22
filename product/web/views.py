"""Thin presentation views for CampusTrade (S0a, S0b, S1a, S1b)."""

from django.conf import settings
from django.contrib import messages
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render

from config.wiring import (
    get_accounts_service,
    get_clock,
    get_wallet_service,
    registry,
)
from shared_kernel.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    TokenError,
)
from web.auth import (
    get_request_actor,
    login_session,
    logout_session,
    require_admin_view,
    require_authenticated_view,
    resolve_safe_next_url,
)


@require_authenticated_view
def home(request: HttpRequest) -> HttpResponse:
    """Render the authenticated CampusTrade home page (BR-14)."""
    actor = get_request_actor(request)
    now = get_clock().now()
    user_dto = get_accounts_service().get_account_profile(actor=actor)
    wallet = (
        get_wallet_service().get_wallet(user_id=user_dto.id)
        if not actor.is_admin
        else None
    )
    context = {
        "slice_label": "S1b — Login, Password Reset, Guards & Admin",
        "connected_ports": registry.connected_names(),
        "clock_utc": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "account": user_dto,
        "wallet": wallet,
    }
    return render(request, "web/home.html", context)


def health(request: HttpRequest) -> JsonResponse:
    """Verify PostgreSQL connectivity and wired ports."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        row = cursor.fetchone()
    return JsonResponse(
        {
            "status": "ok" if row == (1,) else "error",
            "database_vendor": connection.vendor,
            "ports": list(registry.connected_names()),
            "clock_utc": get_clock().now().isoformat(),
        }
    )


# ---------------------------------------------------------------------------
# S1a: Register & Email Verification
# ---------------------------------------------------------------------------
def register_view(request: HttpRequest) -> HttpResponse:
    """Student registration form (FR-01, BR-01, OQ-01, G-07)."""
    form_data = {"full_name": "", "email": ""}
    error_message: str | None = None

    if request.method == "POST":
        full_name = request.POST.get("full_name", "")
        email = request.POST.get("email", "")
        password = request.POST.get("password", "")
        confirm_password = request.POST.get("confirm_password", "")

        form_data = {"full_name": full_name.strip(), "email": email.strip()}

        if password != confirm_password:
            error_message = "Passwords do not match."
        else:
            verify_url_base = request.build_absolute_uri("/").rstrip("/")
            try:
                result = get_accounts_service().register(
                    email=email,
                    password=password,
                    full_name=full_name,
                    verify_url_base=verify_url_base,
                )
            except DomainError as exc:
                error_message = exc.message
            else:
                request.session["last_registered_email"] = result.user.email
                messages.success(
                    request,
                    "Account created! Check your FAST email to verify your address "
                    "and unlock your PKR 100,000 simulated wallet.",
                )
                return redirect("web:register_done")

    context = {
        "form_data": form_data,
        "error_message": error_message,
        "accepted_domains": getattr(settings, "ACCEPTED_EMAIL_DOMAINS", ["nu.edu.pk"]),
        "min_password_length": getattr(settings, "MIN_PASSWORD_LENGTH", 8),
        "initial_wallet_pkr": getattr(settings, "INITIAL_WALLET_PKR", 100_000),
    }
    return render(request, "web/accounts/register.html", context)


def register_done_view(request: HttpRequest) -> HttpResponse:
    """Post-registration confirmation screen."""
    context = {
        "registered_email": request.session.get("last_registered_email", ""),
        "token_hours": getattr(settings, "VERIFICATION_TOKEN_HOURS", 24),
    }
    return render(request, "web/accounts/register_done.html", context)


def verify_email_view(request: HttpRequest, token: str) -> HttpResponse:
    """Verify email token and provision PKR 100,000 simulated wallet (FR-01, FR-15)."""
    try:
        result = get_accounts_service().verify_email(raw_token=token)
    except (TokenError, DomainError) as exc:
        return render(
            request,
            "web/accounts/verify_result.html",
            {
                "verified": False,
                "error_code": exc.code,
                "error_message": exc.message,
            },
            status=400,
        )

    return render(
        request,
        "web/accounts/verify_result.html",
        {
            "verified": True,
            "user": result.user,
            "wallet": result.wallet,
        },
    )


def resend_verification_view(request: HttpRequest) -> HttpResponse:
    """Issue a fresh verification link and invalidate older ones (G-07)."""
    email_value = ""
    error_message: str | None = None
    sent_message: str | None = None

    if request.method == "POST":
        email_value = request.POST.get("email", "").strip()
        verify_url_base = request.build_absolute_uri("/").rstrip("/")
        try:
            get_accounts_service().resend_verification(
                email=email_value,
                verify_url_base=verify_url_base,
            )
        except NotFoundError:
            sent_message = (
                "If an unverified account exists for that FAST email, a new "
                "verification link has been queued and any older links were invalidated."
            )
        except ConflictError as exc:
            error_message = exc.message
        except DomainError as exc:
            error_message = exc.message
        else:
            sent_message = (
                "A new verification link has been queued for your FAST email. "
                "Any older verification links have been invalidated."
            )

    return render(
        request,
        "web/accounts/resend_verification.html",
        {
            "email_value": email_value,
            "error_message": error_message,
            "sent_message": sent_message,
            "accepted_domains": getattr(settings, "ACCEPTED_EMAIL_DOMAINS", ["nu.edu.pk"]),
        },
    )


# ---------------------------------------------------------------------------
# S1b: Login, Logout & Password Reset
# ---------------------------------------------------------------------------
def login_view(request: HttpRequest) -> HttpResponse:
    """Sign in with FAST email & password (FR-01, AC-01c)."""
    actor = get_request_actor(request)
    next_param = request.POST.get("next") or request.GET.get("next") or ""
    if actor.is_authenticated:
        return redirect(resolve_safe_next_url(request, next_param))

    email_value = ""
    error_message: str | None = None
    error_code: str | None = None

    if request.method == "POST":
        email_value = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        try:
            login_result = get_accounts_service().authenticate(
                email=email_value,
                password=password,
            )
        except DomainError as exc:
            error_message = exc.message
            error_code = exc.code
        else:
            login_session(
                request,
                user_id=login_result.user.id,
                session_version=login_result.session_version,
            )
            messages.success(request, f"Welcome back, {login_result.user.email}!")
            return redirect(resolve_safe_next_url(request, next_param))

    return render(
        request,
        "web/accounts/login.html",
        {
            "email_value": email_value,
            "next_url": next_param,
            "error_message": error_message,
            "error_code": error_code,
        },
    )


def logout_view(request: HttpRequest) -> HttpResponse:
    """Sign out and flush session (POST preferred for CSRF protection)."""
    if request.method == "POST":
        logout_session(request)
        messages.info(request, "You have been signed out.")
        return redirect("web:login")
    return redirect("web:login")


def password_reset_request_view(request: HttpRequest) -> HttpResponse:
    """Request a single-use 1-hour password reset email (FR-01, G-07)."""
    email_value = ""
    error_message: str | None = None

    if request.method == "POST":
        email_value = request.POST.get("email", "").strip()
        reset_url_base = request.build_absolute_uri("/").rstrip("/")
        try:
            get_accounts_service().request_password_reset(
                email=email_value,
                reset_url_base=reset_url_base,
            )
        except DomainError as exc:
            error_message = exc.message
        else:
            return redirect("web:password_reset_done")

    return render(
        request,
        "web/accounts/password_reset_request.html",
        {
            "email_value": email_value,
            "error_message": error_message,
            "reset_hours": getattr(settings, "RESET_TOKEN_HOURS", 1),
        },
    )


def password_reset_done_view(request: HttpRequest) -> HttpResponse:
    """Generic password reset submission confirmation (prevents account enumeration)."""
    return render(
        request,
        "web/accounts/password_reset_done.html",
        {
            "reset_hours": getattr(settings, "RESET_TOKEN_HOURS", 1),
        },
    )


def password_reset_confirm_view(request: HttpRequest, token: str) -> HttpResponse:
    """Validate reset token and set a new password (FR-01, AC-01e, G-07)."""
    service = get_accounts_service()
    min_pw_len = getattr(settings, "MIN_PASSWORD_LENGTH", 8)

    if request.method == "GET":
        try:
            user_dto = service.validate_password_reset_token(raw_token=token)
        except (TokenError, DomainError) as exc:
            return render(
                request,
                "web/accounts/password_reset_confirm.html",
                {
                    "token_valid": False,
                    "error_message": exc.message,
                },
                status=400,
            )
        return render(
            request,
            "web/accounts/password_reset_confirm.html",
            {
                "token_valid": True,
                "token": token,
                "account_email": user_dto.email,
                "min_password_length": min_pw_len,
            },
        )

    # POST: attempt to consume token and update password
    new_password = request.POST.get("new_password", "")
    confirm_password = request.POST.get("confirm_password", "")
    if new_password != confirm_password:
        try:
            user_dto = service.validate_password_reset_token(raw_token=token)
        except (TokenError, DomainError) as exc:
            return render(
                request,
                "web/accounts/password_reset_confirm.html",
                {
                    "token_valid": False,
                    "error_message": exc.message,
                },
                status=400,
            )
        return render(
            request,
            "web/accounts/password_reset_confirm.html",
            {
                "token_valid": True,
                "token": token,
                "account_email": user_dto.email,
                "min_password_length": min_pw_len,
                "form_error": "Passwords do not match.",
            },
            status=400,
        )

    try:
        service.confirm_password_reset(raw_token=token, new_password=new_password)
    except TokenError as exc:
        return render(
            request,
            "web/accounts/password_reset_confirm.html",
            {
                "token_valid": False,
                "error_message": exc.message,
            },
            status=400,
        )
    except DomainError as exc:
        try:
            user_dto = service.validate_password_reset_token(raw_token=token)
            return render(
                request,
                "web/accounts/password_reset_confirm.html",
                {
                    "token_valid": True,
                    "token": token,
                    "account_email": user_dto.email,
                    "min_password_length": min_pw_len,
                    "form_error": exc.message,
                },
                status=400,
            )
        except DomainError:
            return render(
                request,
                "web/accounts/password_reset_confirm.html",
                {
                    "token_valid": False,
                    "error_message": exc.message,
                },
                status=400,
            )

    messages.success(
        request,
        "Your password has been updated. Please sign in with your new password.",
    )
    return redirect("web:password_reset_complete")


def password_reset_complete_view(request: HttpRequest) -> HttpResponse:
    """Confirmation page after password reset."""
    return render(request, "web/accounts/password_reset_complete.html")


# ---------------------------------------------------------------------------
# S1b: Protected Authenticated & Role-Guarded Views
# ---------------------------------------------------------------------------
@require_authenticated_view
def account_profile_view(request: HttpRequest) -> HttpResponse:
    """Display the authenticated user's profile and simulated wallet status."""
    actor = get_request_actor(request)
    account = get_accounts_service().get_account_profile(actor=actor)
    wallet = (
        get_wallet_service().get_wallet(user_id=account.id)
        if not actor.is_admin
        else None
    )
    return render(
        request,
        "web/accounts/profile.html",
        {
            "account": account,
            "wallet": wallet,
        },
    )


@require_admin_view
def admin_panel_view(request: HttpRequest) -> HttpResponse:
    """Admin-only dashboard verifying BR-18 and G-08 role isolation."""
    actor = get_request_actor(request)
    summary = get_accounts_service().get_admin_summary(actor=actor)
    return render(
        request,
        "web/accounts/admin_panel.html",
        {
            "summary": summary,
        },
    )
