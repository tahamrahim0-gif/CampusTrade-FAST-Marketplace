"""Session management and view-layer access guards for CampusTrade (S1b / BR-14 / G-08)."""

from __future__ import annotations

from functools import wraps
from urllib.parse import urlencode

from django.http import HttpRequest, HttpResponse
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from shared_kernel.actor import VISITOR_ACTOR, Actor

SESSION_USER_ID_KEY = "campustrade_user_id"
SESSION_VERSION_KEY = "campustrade_session_version"


def get_request_actor(request: HttpRequest) -> Actor:
    """Return the Actor attached by CampusTradeAuthMiddleware."""
    return getattr(request, "actor", VISITOR_ACTOR)


def login_session(
    request: HttpRequest,
    *,
    user_id: int,
    session_version: int,
) -> None:
    """Bind an authenticated user to the Django session safely.

    Defends against session fixation by flushing when switching users or
    rotating the session key on anonymous-to-authenticated login, and rotates
    the CSRF token across the auth boundary.
    """
    existing_user_id = request.session.get(SESSION_USER_ID_KEY)
    if existing_user_id is not None and existing_user_id != user_id:
        request.session.flush()
    else:
        request.session.cycle_key()

    request.session[SESSION_USER_ID_KEY] = user_id
    request.session[SESSION_VERSION_KEY] = session_version
    rotate_token(request)


def logout_session(request: HttpRequest) -> None:
    """Destroy the current session and its cookie."""
    request.session.flush()


def build_login_redirect_url(request: HttpRequest) -> str:
    login_url = reverse("web:login")
    next_target = request.get_full_path()
    if next_target and next_target != login_url:
        return f"{login_url}?{urlencode({'next': next_target})}"
    return login_url


def resolve_safe_next_url(request: HttpRequest, raw_next: str | None) -> str:
    """Return raw_next only if it is a safe local path on this host."""
    if raw_next and url_has_allowed_host_and_scheme(
        url=raw_next,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw_next
    return reverse("web:home")


def render_forbidden(
    request: HttpRequest,
    *,
    message: str = "You do not have permission to access this page.",
) -> HttpResponse:
    return render(
        request,
        "web/403.html",
        {"error_message": message},
        status=403,
    )


def require_authenticated_view(view_func):
    """Redirect unauthenticated Visitors to Login (BR-14)."""

    @wraps(view_func)
    def _wrapped(request: HttpRequest, *args, **kwargs):
        actor = get_request_actor(request)
        if not actor.is_authenticated:
            return redirect(build_login_redirect_url(request))
        return view_func(request, *args, **kwargs)

    return _wrapped


def require_admin_view(view_func):
    """Require an active Admin account; return 403 to standard student Users (BR-18)."""

    @wraps(view_func)
    def _wrapped(request: HttpRequest, *args, **kwargs):
        actor = get_request_actor(request)
        if not actor.is_authenticated:
            return redirect(build_login_redirect_url(request))
        if not actor.is_admin:
            return render_forbidden(
                request,
                message="Admin privileges are required to view this page.",
            )
        return view_func(request, *args, **kwargs)

    return _wrapped


def require_marketplace_user_view(view_func):
    """Require an active standard student User (G-08: Admins moderate only)."""

    @wraps(view_func)
    def _wrapped(request: HttpRequest, *args, **kwargs):
        actor = get_request_actor(request)
        if not actor.is_authenticated:
            return redirect(build_login_redirect_url(request))
        if actor.is_admin:
            return render_forbidden(
                request,
                message="Admin accounts moderate only and cannot create Listings or start Deals.",
            )
        return view_func(request, *args, **kwargs)

    return _wrapped
