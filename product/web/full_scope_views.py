"""S7/S8/S6b/S4b views: messaging, reports, admin moderation, disputes, relist."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from config.wiring import (
    get_accounts_service,
    get_deal_service,
    get_listing_service,
    get_messaging_service,
    get_moderation_service,
)
from shared_kernel.errors import DomainError, NotFoundError
from web.auth import get_request_actor, require_admin_view, require_marketplace_user_view


# ---- S8 Messaging ---------------------------------------------------------
@require_POST
@require_marketplace_user_view
def message_seller_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    try:
        thread = get_messaging_service().start_thread(actor=get_request_actor(request), listing_id=listing_id)
    except DomainError as exc:
        messages.error(request, exc.message)
        return redirect("web:listing_detail", listing_id=listing_id)
    return redirect("web:thread_detail", thread_id=thread.id)


@require_marketplace_user_view
def inbox_view(request: HttpRequest) -> HttpResponse:
    actor = get_request_actor(request)
    return render(request, "web/messaging/inbox.html",
                  {"threads": get_messaging_service().list_threads(actor=actor), "me": actor.user_id})


@require_marketplace_user_view
def thread_detail_view(request: HttpRequest, thread_id: int) -> HttpResponse:
    actor = get_request_actor(request)
    service = get_messaging_service()
    if request.method == "POST":
        try:
            service.send_message(actor=actor, thread_id=thread_id, body=request.POST.get("body", ""))
        except DomainError as exc:
            messages.error(request, exc.message)
        return redirect("web:thread_detail", thread_id=thread_id)
    try:
        thread = service.get_thread(actor=actor, thread_id=thread_id)
    except NotFoundError as exc:
        return render(request, "web/listings/unavailable.html", {"message": exc.message}, status=404)
    return render(request, "web/messaging/thread.html", {"thread": thread, "me": actor.user_id})


# ---- S7a Report ---------------------------------------------------------------
@require_POST
@require_marketplace_user_view
def report_listing_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    try:
        get_moderation_service().report_listing(
            actor=get_request_actor(request), listing_id=listing_id, reason=request.POST.get("reason", "")
        )
        messages.success(request, "Thanks. An Admin will review your Report.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:listing_detail", listing_id=listing_id)


# ---- S4b Relist ------------------------------------------------------------------
@require_POST
@require_marketplace_user_view
def relist_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    try:
        get_listing_service().relist(actor=get_request_actor(request), listing_id=listing_id)
        messages.success(request, "Listing is Active again for 14 days.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:listing_detail", listing_id=listing_id)


# ---- S6b Dispute ------------------------------------------------------------------
@require_POST
@require_marketplace_user_view
def raise_dispute_view(request: HttpRequest, deal_id: int) -> HttpResponse:
    try:
        get_deal_service().raise_dispute(
            actor=get_request_actor(request), deal_id=deal_id, reason=request.POST.get("reason", "")
        )
        messages.success(request, "Dispute opened. Auto-release is stopped until an Admin decides.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:deal_detail", deal_id=deal_id)


# ---- S7b Admin moderation ------------------------------------------------------
@require_admin_view
def admin_panel_view(request: HttpRequest) -> HttpResponse:
    actor = get_request_actor(request)
    return render(
        request,
        "web/accounts/admin_panel.html",
        {
            "summary": get_accounts_service().get_admin_summary(actor=actor),
            "reports": get_moderation_service().list_open_reports(actor=actor),
            "deal_queue": get_deal_service().list_admin_queue(actor=actor),
        },
    )


@require_POST
@require_admin_view
def admin_action_view(request: HttpRequest) -> HttpResponse:
    actor = get_request_actor(request)
    action = request.POST.get("action", "")
    mod, deals = get_moderation_service(), get_deal_service()
    try:
        if action == "remove_listing":
            mod.remove_reported_listing(actor=actor, report_id=int(request.POST["report_id"]))
            msg = "Listing removed and Report resolved."
        elif action == "dismiss_report":
            mod.dismiss_report(actor=actor, report_id=int(request.POST["report_id"]))
            msg = "Report dismissed."
        elif action in ("release", "refund"):
            deals.admin_decide(actor=actor, deal_id=int(request.POST["deal_id"]), outcome=action)
            msg = f"Deal decided: {action}."
        elif action == "suspend":
            mod.suspend_user(actor=actor, email=request.POST.get("email", ""), days=7)
            msg = "User suspended for 7 days."
        elif action == "ban":
            mod.ban_user(actor=actor, email=request.POST.get("email", ""))
            msg = "User banned."
        elif action == "reinstate":
            mod.reinstate_user(actor=actor, email=request.POST.get("email", ""))
            msg = "User reinstated."
        else:
            msg = "Unknown action."
        messages.success(request, msg)
    except (DomainError, KeyError, ValueError) as exc:
        messages.error(request, getattr(exc, "message", "Invalid request."))
    return redirect("web:admin_panel")
