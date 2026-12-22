"""Default-deny session authentication middleware (BR-14, NFR-01, AC-NFR01).

Every page except the four public flows (Register, Verify/Resend, Login,
Password Reset) and the JSON health probe redirects a Visitor to /accounts/login/.
Also immediately terminates sessions when a user is banned, suspended, or
resets their password (session_version mismatch).
"""

from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import Resolver404, resolve

from config.wiring import get_accounts_service
from shared_kernel.actor import VISITOR_ACTOR
from web.auth import (
    SESSION_USER_ID_KEY,
    SESSION_VERSION_KEY,
    build_login_redirect_url,
    logout_session,
)

# The four public user flows (BR-14) + logout + technical health JSON endpoint.
PUBLIC_URL_NAMES: frozenset[str] = frozenset(
    {
        # 1. Register
        "web:register",
        "web:register_done",
        # 2. Email verification & resend
        "web:verify_email",
        "web:resend_verification",
        # 3. Login & Logout
        "web:login",
        "web:logout",
        # 4. Password reset
        "web:password_reset_request",
        "web:password_reset_done",
        "web:password_reset_confirm",
        "web:password_reset_complete",
        # Technical health probe
        "web:health",
    }
)


class CampusTradeAuthMiddleware:
    """Attach live request.actor and enforce login-required on all non-public pages."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        static_url = getattr(settings, "STATIC_URL", "/static/")
        if static_url and request.path_info.startswith(static_url):
            request.actor = VISITOR_ACTOR
            return self.get_response(request)

        user_id = request.session.get(SESSION_USER_ID_KEY)
        session_version = request.session.get(SESSION_VERSION_KEY)

        if user_id is not None:
            actor, notice = get_accounts_service().resolve_session_actor(
                user_id=user_id,
                session_version=session_version,
            )
            if not actor.is_authenticated:
                logout_session(request)
                if notice:
                    messages.error(request, notice)
            request.actor = actor
        else:
            request.actor = VISITOR_ACTOR

        try:
            match = resolve(request.path_info)
        except Resolver404:
            # Let Django handle unknown URLs cleanly as 404.
            return self.get_response(request)

        if match.view_name not in PUBLIC_URL_NAMES and not request.actor.is_authenticated:
            return redirect(build_login_redirect_url(request))

        return self.get_response(request)
