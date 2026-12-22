"""Buyer-Seller messaging about a Listing (S8: FR-08, AC-08a, FR-14 email on new message)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.conf import settings
from django.db import transaction

from listings.api import ListingService
from messaging.models import Message, Thread
from shared_kernel.access import require_marketplace_user
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import NotFoundError, PermissionDeniedError, StateTransitionError, ValidationError

MAX_MESSAGE_CHARS = 1000


@dataclass(frozen=True)
class MessageDTO:
    id: int
    sender_id: int
    body: str
    created_at: datetime


@dataclass(frozen=True)
class ThreadDTO:
    id: int
    listing_id: int
    listing_title: str
    buyer_id: int
    seller_id: int
    updated_at: datetime
    messages: tuple[MessageDTO, ...]


class MessagingService:
    def __init__(self, *, clock: Clock, notifications: Any, listings: ListingService, user_lookup: Any) -> None:
        self._clock = clock
        self._notifications = notifications
        self._listings = listings
        self._users = user_lookup

    def start_thread(self, *, actor: Actor, listing_id: int) -> ThreadDTO:
        """Open (or reuse) the Buyer's thread with the Seller of a Listing."""
        require_marketplace_user(actor)
        listing = self._listings.get_listing(actor=actor, listing_id=listing_id)  # visibility rules (BR-09, BR-19)
        if listing.seller_id == actor.user_id:
            raise PermissionDeniedError("You cannot message yourself about your own Listing.")
        if listing.status in getattr(settings, "MESSAGING_BLOCKED_LISTING_STATUSES", {"sold", "removed"}):
            raise StateTransitionError("Messaging is closed for this Listing.")
        now = self._clock.now()
        thread, _ = Thread.objects.get_or_create(
            listing_id=listing_id,
            buyer_id=actor.user_id,
            defaults={"seller_id": listing.seller_id, "created_at": now, "updated_at": now},
        )
        return self._dto(thread)

    def send_message(self, *, actor: Actor, thread_id: int, body: str) -> MessageDTO:
        require_marketplace_user(actor)
        body = (body or "").strip()
        if not body:
            raise ValidationError("Message cannot be empty.")
        if len(body) > MAX_MESSAGE_CHARS:
            raise ValidationError(f"Message must be at most {MAX_MESSAGE_CHARS} characters.")
        now = self._clock.now()
        with transaction.atomic():
            thread = Thread.objects.select_for_update().filter(id=thread_id).first()
            if thread is None or actor.user_id not in (thread.buyer_id, thread.seller_id):
                raise NotFoundError("Conversation not found.")
            listing = self._listings.get_listing_summary(listing_id=thread.listing_id)
            blocked = getattr(settings, "MESSAGING_BLOCKED_LISTING_STATUSES", {"sold", "removed"})
            if listing is None or listing.status in blocked:
                raise StateTransitionError("Messaging is closed for this Listing.")
            msg = Message.objects.create(thread=thread, sender_id=actor.user_id, body=body, created_at=now)
            thread.updated_at = now
            thread.save(update_fields=["updated_at"])
        recipient_id = thread.seller_id if actor.user_id == thread.buyer_id else thread.buyer_id
        recipient = self._users.get_user_by_id(user_id=recipient_id)
        if recipient is not None:
            self._notifications.enqueue(
                to_email=recipient.email,
                kind="new_message",
                subject=f"New message about '{listing.title}'",
                body=f"{body[:200]}\n\nReply on CampusTrade.",
                data={"thread_id": thread.id},
            )
        return MessageDTO(id=msg.id, sender_id=msg.sender_id, body=msg.body, created_at=msg.created_at)

    def get_thread(self, *, actor: Actor, thread_id: int) -> ThreadDTO:
        thread = Thread.objects.filter(id=thread_id).first()
        if thread is None or actor.user_id not in (thread.buyer_id, thread.seller_id):
            raise NotFoundError("Conversation not found.")
        return self._dto(thread)

    def list_threads(self, *, actor: Actor) -> list[ThreadDTO]:
        from django.db.models import Q

        qs = Thread.objects.filter(Q(buyer_id=actor.user_id) | Q(seller_id=actor.user_id))
        return [self._dto(t, with_messages=False) for t in qs]

    def _dto(self, thread: Thread, with_messages: bool = True) -> ThreadDTO:
        listing = self._listings.get_listing_summary(listing_id=thread.listing_id)
        msgs = tuple(
            MessageDTO(id=m.id, sender_id=m.sender_id, body=m.body, created_at=m.created_at)
            for m in thread.messages.all()
        ) if with_messages else ()
        return ThreadDTO(
            id=thread.id,
            listing_id=thread.listing_id,
            listing_title=listing.title if listing else "(deleted)",
            buyer_id=thread.buyer_id,
            seller_id=thread.seller_id,
            updated_at=thread.updated_at,
            messages=msgs,
        )
