"""S5 Deal views: buy (confirm price), deal page, confirm receipt, my deals, add test funds."""

from __future__ import annotations

from django.contrib import messages
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from config.wiring import get_deal_service, get_listing_service, get_wallet_service
from shared_kernel.errors import DomainError, NotFoundError
from web.auth import get_request_actor, require_marketplace_user_view


@require_marketplace_user_view
def buy_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    actor = get_request_actor(request)
    try:
        listing = get_listing_service().get_listing(actor=actor, listing_id=listing_id)
    except NotFoundError as exc:
        return render(request, "web/listings/unavailable.html", {"message": exc.message}, status=404)
    if request.method == "POST":
        try:
            deal = get_deal_service().start_deal(actor=actor, listing_id=listing_id)
        except DomainError as exc:
            messages.error(request, exc.message)
            return redirect("web:buy", listing_id=listing_id)
        messages.success(request, f"PKR {deal.price_pkr:,} is now held. Meet the Seller, then confirm receipt here.")
        return redirect("web:deal_detail", deal_id=deal.id)
    wallet = get_wallet_service().get_wallet(user_id=actor.user_id)
    return render(
        request,
        "web/deals/buy.html",
        {"listing": listing, "wallet": wallet, "is_owner": listing.seller_id == actor.user_id},
    )


@require_marketplace_user_view
def deal_detail_view(request: HttpRequest, deal_id: int) -> HttpResponse:
    actor = get_request_actor(request)
    try:
        deal = get_deal_service().get_deal(actor=actor, deal_id=deal_id)
    except NotFoundError as exc:
        return render(request, "web/listings/unavailable.html", {"message": exc.message}, status=404)
    dispute_status = get_deal_service().get_dispute_status(deal_id=deal.id)
    return render(request, "web/deals/detail.html", {"deal": deal, "is_buyer": deal.buyer_id == actor.user_id, "dispute_status": dispute_status, "listing": get_listing_service().get_listing_summary(listing_id=deal.listing_id)})


@require_POST
@require_marketplace_user_view
def confirm_receipt_view(request: HttpRequest, deal_id: int) -> HttpResponse:
    try:
        get_deal_service().confirm_receipt(actor=get_request_actor(request), deal_id=deal_id)
        messages.success(request, "Receipt confirmed. Payment released to the Seller.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:deal_detail", deal_id=deal_id)


@require_POST
@require_marketplace_user_view
def decline_view(request: HttpRequest, deal_id: int) -> HttpResponse:
    try:
        get_deal_service().decline(
            actor=get_request_actor(request), deal_id=deal_id, reason=request.POST.get("reason", "")
        )
        messages.success(request, "Deal declined. The Buyer was refunded and your Listing is Active again.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:deal_detail", deal_id=deal_id)


@require_marketplace_user_view
def my_deals_view(request: HttpRequest) -> HttpResponse:
    actor = get_request_actor(request)
    return render(
        request,
        "web/deals/mine.html",
        {"deals": get_deal_service().list_my_deals(actor=actor), "me": actor.user_id},
    )


@require_POST
@require_marketplace_user_view
def top_up_view(request: HttpRequest) -> HttpResponse:
    raw = (request.POST.get("amount_pkr") or "").strip()
    try:
        amount = int(raw) if raw.isdigit() else -1
        get_deal_service().top_up(actor=get_request_actor(request), amount_pkr=amount)
        messages.success(request, f"Added PKR {amount:,} of test funds.")
    except DomainError as exc:
        messages.error(request, exc.message)
    return redirect("web:account_profile")


@require_marketplace_user_view
def api_wallet(request: HttpRequest) -> JsonResponse:
    w = get_wallet_service().get_wallet(user_id=get_request_actor(request).user_id)
    return JsonResponse({"available_pkr": w.available_pkr, "held_pkr": w.held_pkr} if w else {}, status=200 if w else 404)
