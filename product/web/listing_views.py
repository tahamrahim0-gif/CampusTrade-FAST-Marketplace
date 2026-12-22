"""S2 Listing views: create, detail, edit, withdraw, my listings, photo, JSON API."""

from __future__ import annotations

from django.contrib import messages
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from config.wiring import get_listing_service
from listings.api import CATEGORIES, CONDITIONS, ListingDTO, ListingValidationError
from shared_kernel.errors import (
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
)
from web.auth import (
    get_request_actor,
    render_forbidden,
    require_authenticated_view,
    require_marketplace_user_view,
)


def _form_context(values: dict, errors: dict | None = None, **extra) -> dict:
    return {
        "values": values,
        "errors": errors or {},
        "categories": CATEGORIES.items(),
        "conditions": CONDITIONS.items(),
        **extra,
    }


def _listing_json(dto: ListingDTO) -> dict:
    return {
        "id": dto.id,
        "title": dto.title,
        "description": dto.description,
        "category": dto.category,
        "condition": dto.condition,
        "price_pkr": dto.price_pkr,
        "status": dto.status,
        "expires_at": dto.expires_at.isoformat(),
        "photo_urls": [f"/listings/photos/{pid}/" for pid in dto.photo_ids],
    }


@require_marketplace_user_view
def listing_create_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        try:
            dto = get_listing_service().create_listing(
                actor=get_request_actor(request),
                data=request.POST,
                photos=request.FILES.getlist("photos"),
            )
        except ListingValidationError as exc:
            return render(
                request,
                "web/listings/form.html",
                _form_context(request.POST, exc.field_errors, mode="create"),
                status=400,
            )
        messages.success(request, "Your Listing is live for 14 days.")
        return redirect("web:listing_detail", listing_id=dto.id)
    return render(request, "web/listings/form.html", _form_context({}, mode="create"))


@require_authenticated_view
def listing_detail_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    actor = get_request_actor(request)
    try:
        dto = get_listing_service().get_listing(actor=actor, listing_id=listing_id)
    except NotFoundError as exc:
        return render(request, "web/listings/unavailable.html", {"message": exc.message}, status=404)
    return render(
        request,
        "web/listings/detail.html",
        {"listing": dto, "is_owner": dto.seller_id == actor.user_id},
    )


@require_marketplace_user_view
def listing_edit_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    actor = get_request_actor(request)
    service = get_listing_service()
    try:
        current = service.get_listing(actor=actor, listing_id=listing_id)
    except NotFoundError as exc:
        return render(request, "web/listings/unavailable.html", {"message": exc.message}, status=404)
    if current.seller_id != actor.user_id:
        return render_forbidden(request, message="You can only edit your own Listings.")
    if request.method == "POST":
        try:
            service.edit_listing(
                actor=actor,
                listing_id=listing_id,
                data=request.POST,
                photos=request.FILES.getlist("photos") or None,
            )
        except ListingValidationError as exc:
            return render(
                request,
                "web/listings/form.html",
                _form_context(request.POST, exc.field_errors, mode="edit", listing=current),
                status=400,
            )
        except (StateTransitionError, PermissionDeniedError) as exc:
            messages.error(request, exc.message)
            return redirect("web:listing_detail", listing_id=listing_id)
        messages.success(request, "Listing updated.")
        return redirect("web:listing_detail", listing_id=listing_id)
    values = {
        "title": current.title,
        "description": current.description,
        "category": current.category,
        "condition": current.condition,
        "price_pkr": current.price_pkr,
    }
    return render(request, "web/listings/form.html", _form_context(values, mode="edit", listing=current))


@require_POST
@require_marketplace_user_view
def listing_withdraw_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    try:
        get_listing_service().withdraw_listing(actor=get_request_actor(request), listing_id=listing_id)
    except PermissionDeniedError as exc:
        return render_forbidden(request, message=exc.message)
    except (StateTransitionError, NotFoundError) as exc:
        messages.error(request, exc.message)
        return redirect("web:my_listings")
    messages.success(request, "Listing withdrawn.")
    return redirect("web:my_listings")


def _owner_action(request: HttpRequest, listing_id: int, method_name: str, ok: str) -> HttpResponse:
    try:
        getattr(get_listing_service(), method_name)(actor=get_request_actor(request), listing_id=listing_id)
        messages.success(request, ok)
    except PermissionDeniedError as exc:
        return render_forbidden(request, message=exc.message)
    except (StateTransitionError, NotFoundError) as exc:
        messages.error(request, exc.message)
    return redirect("web:my_listings")


@require_POST
@require_marketplace_user_view
def listing_mark_sold_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    return _owner_action(request, listing_id, "mark_sold", "Listing marked Sold.")


@require_POST
@require_marketplace_user_view
def listing_renew_view(request: HttpRequest, listing_id: int) -> HttpResponse:
    return _owner_action(request, listing_id, "renew", "Listing renewed for 14 days.")


@require_marketplace_user_view
def my_listings_view(request: HttpRequest) -> HttpResponse:
    items = get_listing_service().list_seller_listings(actor=get_request_actor(request))
    return render(request, "web/listings/mine.html", {"listings": items})


@require_authenticated_view
def listing_photo_view(request: HttpRequest, photo_id: int) -> HttpResponse:
    """G-12: photos are served only through this authenticated view."""
    try:
        image, content_type = get_listing_service().get_photo_file(
            actor=get_request_actor(request), photo_id=photo_id
        )
    except NotFoundError:
        return HttpResponse(status=404)
    return FileResponse(image.open("rb"), content_type=content_type)


def _run_search(request: HttpRequest):
    query = request.GET.get("q", "")
    category = request.GET.get("category", "")
    try:
        results = get_listing_service().search_listings(query=query, category=category)
        error = ""
    except ListingValidationError as exc:
        results, error = [], next(iter(exc.field_errors.values()), exc.message)
    return query, category, results, error


@require_authenticated_view
def search_view(request: HttpRequest) -> HttpResponse:
    """S3 / FR-04: keyword + Category search over Active Listings."""
    query, category, results, error = _run_search(request)
    return render(
        request,
        "web/listings/search.html",
        {
            "query": query,
            "category": category,
            "categories": CATEGORIES.items(),
            "results": results,
            "error": error,
            "searched": "q" in request.GET or "category" in request.GET,
        },
    )


@require_authenticated_view
def api_search(request: HttpRequest) -> JsonResponse:
    """JSON search endpoint for a frontend client."""
    _, _, results, error = _run_search(request)
    if error:
        return JsonResponse({"error": error}, status=400)
    return JsonResponse({"count": len(results), "results": [_listing_json(r) for r in results]})


@require_authenticated_view
def api_listing_detail(request: HttpRequest, listing_id: int) -> JsonResponse:
    """JSON endpoint so a frontend can read a Listing."""
    try:
        dto = get_listing_service().get_listing(actor=get_request_actor(request), listing_id=listing_id)
    except NotFoundError as exc:
        return JsonResponse({"error": exc.message}, status=404)
    return JsonResponse(_listing_json(dto))
