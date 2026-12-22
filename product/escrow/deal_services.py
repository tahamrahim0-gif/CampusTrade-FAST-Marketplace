"""Deal / escrow money flow (S5: FR-09, FR-10 confirm, FR-15 top-up, BR-11, BR-15, BR-16, BR-21, NFR-04).

Every money move runs in ONE transaction.atomic() block with row locks
(select_for_update) on the Listing, the Deal and the Wallets, so a failure half-way
changes nothing and two Buyers cannot both win (ADR-003).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.db import transaction

from escrow.models import Deal, Dispute, LedgerEntry, Wallet
from listings.api import ListingService
from shared_kernel.access import require_marketplace_user
from shared_kernel.actor import Actor
from shared_kernel.clock import Clock
from shared_kernel.errors import (
    InsufficientFundsError,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
    ValidationError,
)
from shared_kernel.ports import NotificationPort

AUTO_RELEASE_AFTER = timedelta(days=7)  # FR-10
WARNING_BEFORE = timedelta(days=1)  # BR-25
MAX_TOP_UP_PKR = 1_000_000


@dataclass(frozen=True)
class DealDTO:
    id: int
    listing_id: int
    buyer_id: int
    seller_id: int
    price_pkr: int
    status: str
    held_at: datetime
    auto_release_at: datetime
    closed_at: datetime | None


def _deal_dto(d: Deal) -> DealDTO:
    return DealDTO(
        id=d.id,
        listing_id=d.listing_id,
        buyer_id=d.buyer_id,
        seller_id=d.seller_id,
        price_pkr=d.price_pkr,
        status=d.status,
        held_at=d.held_at,
        auto_release_at=d.auto_release_at,
        closed_at=d.closed_at,
    )


class DealService:
    def __init__(
        self,
        *,
        clock: Clock,
        notifications: NotificationPort,
        listings: ListingService,
        user_lookup: Any,
        fail_after_hold_for_test: bool = False,
    ) -> None:
        self._clock = clock
        self._notifications = notifications
        self._listings = listings
        self._users = user_lookup  # anything with get_user_by_id(user_id=...)
        self._fail_after_hold = fail_after_hold_for_test

    # ---- FR-09: start Deal --------------------------------------------------
    def start_deal(self, *, actor: Actor, listing_id: int) -> DealDTO:
        require_marketplace_user(actor)  # G-08: Admins cannot buy
        now = self._clock.now()
        with transaction.atomic():
            # Lock order: Listing first, then Wallet (same order everywhere -> no deadlock).
            seller_id, price = self._listings.mark_in_hold(listing_id=listing_id, buyer_id=actor.user_id)
            wallet = Wallet.objects.select_for_update().filter(user_id=actor.user_id).first()
            if wallet is None:
                raise NotFoundError("You do not have a wallet yet.")
            if wallet.available_pkr < price:
                raise InsufficientFundsError(
                    f"Your available balance (PKR {wallet.available_pkr:,}) is lower than the "
                    f"price (PKR {price:,}). Add test funds on your account page."
                )
            wallet.available_pkr -= price
            wallet.held_pkr += price
            wallet.updated_at = now
            wallet.save(update_fields=["available_pkr", "held_pkr", "updated_at"])
            deal = Deal.objects.create(
                listing_id=listing_id,
                buyer_id=actor.user_id,
                seller_id=seller_id,
                price_pkr=price,
                held_at=now,
                auto_release_at=now + AUTO_RELEASE_AFTER,
            )
            self._ledger(wallet, LedgerEntry.EntryType.HOLD, price, "deal hold", deal.id, now)
            if self._fail_after_hold:
                raise RuntimeError("Injected failure after hold (NFR-04 test).")
            self._notify(
                seller_id,
                kind="deal_started",
                subject="Someone bought your Listing",
                body=f"A Buyer started Deal #{deal.id} for PKR {price:,}. Arrange the handover on campus.",
                deal_id=deal.id,
            )
        return _deal_dto(deal)

    # ---- FR-10: Buyer confirms receipt -> Release ----------------------------
    def confirm_receipt(self, *, actor: Actor, deal_id: int) -> DealDTO:
        require_marketplace_user(actor)
        now = self._clock.now()
        with transaction.atomic():
            deal = Deal.objects.select_for_update().filter(id=deal_id).first()
            if deal is None:
                raise NotFoundError("Deal not found.")
            if deal.buyer_id != actor.user_id:
                raise PermissionDeniedError("Only the Buyer can confirm receipt.")
            if deal.status != Deal.Status.HOLD:
                raise StateTransitionError("This Deal is already closed.")
            if self._open_dispute(deal) is not None:
                raise StateTransitionError("A Dispute is open on this Deal; an Admin will decide it.")
            self._release(deal, now, reason="buyer confirmed receipt")
        return _deal_dto(deal)

    # ---- FR-16 / BR-22: Seller Declines -> Refund ------------------------------
    def decline(self, *, actor: Actor, deal_id: int, reason: str) -> DealDTO:
        require_marketplace_user(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("A reason is required to Decline.")
        if len(reason) > 200:
            raise ValidationError("Reason must be at most 200 characters.")
        now = self._clock.now()
        with transaction.atomic():
            deal = Deal.objects.select_for_update().filter(id=deal_id).first()
            if deal is None:
                raise NotFoundError("Deal not found.")
            if deal.seller_id != actor.user_id:
                raise PermissionDeniedError("Only the Seller can Decline this Deal.")
            if deal.status != Deal.Status.HOLD:
                raise StateTransitionError("This Deal is already closed.")
            if self._open_dispute(deal) is not None:
                raise StateTransitionError("A Dispute is open on this Deal; an Admin will decide it.")  # BR-22
            if now >= deal.auto_release_at:
                self._release(deal, now, reason="auto-release")  # AC-16c: time already passed
                auto_released = True
            else:
                self._refund(deal, now, reason=f"declined by Seller: {reason}", ledger_reason="declined by Seller", kind="deal_declined")
                auto_released = False
        if auto_released:
            raise StateTransitionError("This Deal was already Released automatically.")
        return _deal_dto(deal)

    # ---- S6b: Disputes (FR-11, BR-17, BR-24, BR-26) ---------------------------
    def raise_dispute(self, *, actor: Actor, deal_id: int, reason: str) -> DealDTO:
        require_marketplace_user(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("A reason is required to raise a Dispute.")
        if len(reason) > 500:
            raise ValidationError("Reason must be at most 500 characters.")
        now = self._clock.now()
        too_late = False
        with transaction.atomic():
            deal = Deal.objects.select_for_update().filter(id=deal_id).first()
            if deal is None or actor.user_id not in (deal.buyer_id, deal.seller_id):
                raise NotFoundError("Deal not found.")
            if deal.status != Deal.Status.HOLD:
                raise StateTransitionError("A Dispute is only possible while the Deal is in Hold.")
            if Dispute.objects.filter(deal=deal).exists():
                raise StateTransitionError("This Deal already has a Dispute.")
            if now >= deal.auto_release_at:
                self._release(deal, now, reason="auto-release")  # AC-11d
                too_late = True
            else:
                Dispute.objects.create(deal=deal, raised_by=actor.user_id, reason=reason, created_at=now)
                for uid in (deal.buyer_id, deal.seller_id):
                    self._notify(uid, kind="dispute_opened", subject=f"Dispute opened on Deal #{deal.id}",
                                 body="An Admin will review it and decide Release or Refund. Auto-release is stopped.",
                                 deal_id=deal.id)
        if too_late:
            raise StateTransitionError("Too late: the Auto-release time has passed, so the Deal is Released.")
        return _deal_dto(deal)

    def admin_decide(self, *, actor: Actor, deal_id: int, outcome: str) -> DealDTO:
        """AC-11a/e, AC-13c: Admin Releases or Refunds a Deal with an open Dispute or a blocked party."""
        from shared_kernel.access import require_admin

        require_admin(actor)
        if outcome not in ("release", "refund"):
            raise ValidationError("Outcome must be release or refund.")
        now = self._clock.now()
        with transaction.atomic():
            deal = Deal.objects.select_for_update().filter(id=deal_id).first()
            if deal is None:
                raise NotFoundError("Deal not found.")
            if deal.status != Deal.Status.HOLD:
                raise StateTransitionError("This Deal is already closed.")
            dispute = self._open_dispute(deal)
            if dispute is None and not self._party_blocked(deal):
                raise PermissionDeniedError("Admins decide only Disputed Deals or Deals of suspended/banned Users.")
            if outcome == "release":
                self._release(deal, now, reason="admin decided release")
            else:
                self._refund(deal, now, reason="admin decided refund", ledger_reason="admin refund")
            if dispute is not None:
                dispute.status = Dispute.Status.RESOLVED
                dispute.outcome = outcome
                dispute.decided_by = actor.user_id
                dispute.resolved_at = now
                dispute.save(update_fields=["status", "outcome", "decided_by", "resolved_at"])
        return _deal_dto(deal)

    def list_admin_queue(self, *, actor: Actor) -> list[dict]:
        """Deals an Admin must decide: open Disputes, plus Holds of suspended/banned Users (AC-13c)."""
        from shared_kernel.access import require_admin

        from accounts.api import blocked_user_ids

        require_admin(actor)
        blocked = set(blocked_user_ids())
        rows = []
        for deal in Deal.objects.filter(status=Deal.Status.HOLD).order_by("id"):
            dispute = self._open_dispute(deal)
            party_blocked = deal.buyer_id in blocked or deal.seller_id in blocked
            if dispute or party_blocked:
                rows.append({
                    "deal": _deal_dto(deal),
                    "dispute_reason": dispute.reason if dispute else "",
                    "why": "Dispute open" if dispute else "User suspended or banned",
                })
        return rows

    def get_dispute_status(self, *, deal_id: int) -> str:
        d = Dispute.objects.filter(deal_id=deal_id).first()
        return "" if d is None else (d.status if d.status == "open" else f"resolved ({d.outcome})")

    # ---- S6c: Auto-release and day-6 warning (FR-10, BR-17, BR-25) -------------
    def run_auto_release(self) -> int:
        """Release every Deal in Hold at or past auto_release_at with no open Dispute. Idempotent."""
        now = self._clock.now()
        released = 0
        for deal_id in Deal.objects.filter(status=Deal.Status.HOLD, auto_release_at__lte=now).values_list("id", flat=True):
            with transaction.atomic():
                deal = Deal.objects.select_for_update().get(id=deal_id)
                if deal.status != Deal.Status.HOLD or self._open_dispute(deal) is not None:
                    continue
                self._release(deal, now, reason="auto-release")
                released += 1
        return released

    def send_release_warnings(self) -> int:
        """BR-25: email the Buyer once, 1 day before Auto-release, unless a Dispute is open."""
        now = self._clock.now()
        sent = 0
        due = Deal.objects.filter(
            status=Deal.Status.HOLD, warning_sent_at__isnull=True,
            auto_release_at__gt=now, auto_release_at__lte=now + WARNING_BEFORE,
        )
        for deal in due:
            if self._open_dispute(deal) is not None:
                continue
            self._notify(deal.buyer_id, kind="auto_release_warning",
                         subject=f"Deal #{deal.id} will be released tomorrow",
                         body="Confirm receipt, or raise a Dispute before the Auto-release time if something is wrong.",
                         deal_id=deal.id)
            Deal.objects.filter(id=deal.id).update(warning_sent_at=now)
            sent += 1
        return sent

    # ---- FR-15: add test funds -------------------------------------------------
    def top_up(self, *, actor: Actor, amount_pkr: int) -> int:
        require_marketplace_user(actor)
        if isinstance(amount_pkr, bool) or not isinstance(amount_pkr, int) or not 1 <= amount_pkr <= MAX_TOP_UP_PKR:
            raise ValidationError(f"Top-up must be a whole amount from 1 to {MAX_TOP_UP_PKR:,} PKR.")
        now = self._clock.now()
        with transaction.atomic():
            wallet = Wallet.objects.select_for_update().filter(user_id=actor.user_id).first()
            if wallet is None:
                raise NotFoundError("You do not have a wallet yet.")
            wallet.available_pkr += amount_pkr
            wallet.updated_at = now
            wallet.save(update_fields=["available_pkr", "updated_at"])
            self._ledger(wallet, LedgerEntry.EntryType.TOP_UP, amount_pkr, "test funds", None, now)
        return wallet.available_pkr

    # ---- queries ------------------------------------------------------------------
    def get_deal(self, *, actor: Actor, deal_id: int) -> DealDTO:
        deal = Deal.objects.filter(id=deal_id).first()
        if deal is None or actor.user_id not in (deal.buyer_id, deal.seller_id):
            raise NotFoundError("Deal not found.")
        return _deal_dto(deal)

    def list_my_deals(self, *, actor: Actor) -> list[DealDTO]:
        from django.db.models import Q

        qs = Deal.objects.filter(Q(buyer_id=actor.user_id) | Q(seller_id=actor.user_id))
        return [_deal_dto(d) for d in qs]

    # ---- helpers ---------------------------------------------------------------------
    @staticmethod
    def _open_dispute(deal: Deal):
        return Dispute.objects.filter(deal=deal, status=Dispute.Status.OPEN).first()

    @staticmethod
    def _party_blocked(deal: Deal) -> bool:
        from accounts.api import blocked_user_ids

        blocked = set(blocked_user_ids())
        return deal.buyer_id in blocked or deal.seller_id in blocked

    def _refund(self, deal: Deal, now: datetime, *, reason: str, ledger_reason: str, kind: str = "deal_refunded") -> None:
        """Buyer held -> Buyer available (BR-21); Listing back to Active with BR-23 expiry."""
        self._listings.return_to_active_after_refund(listing_id=deal.listing_id)
        buyer = Wallet.objects.select_for_update().get(user_id=deal.buyer_id)
        buyer.held_pkr -= deal.price_pkr
        buyer.available_pkr += deal.price_pkr
        buyer.updated_at = now
        buyer.save(update_fields=["available_pkr", "held_pkr", "updated_at"])
        self._ledger(buyer, LedgerEntry.EntryType.REFUND, deal.price_pkr, ledger_reason, deal.id, now)
        deal.status = Deal.Status.REFUNDED
        deal.closed_at = now
        deal.close_reason = reason[:255]
        deal.save(update_fields=["status", "closed_at", "close_reason"])
        for uid in (deal.buyer_id, deal.seller_id):
            self._notify(uid, kind=kind, subject=f"Deal #{deal.id} was refunded",
                         body=f"{reason}. PKR {deal.price_pkr:,} is back in the Buyer's available balance.",
                         deal_id=deal.id)
    def _release(self, deal: Deal, now: datetime, *, reason: str) -> None:
        """Buyer held -> Seller available (BR-21). Caller holds the Deal lock."""
        # Lock wallets in id order to avoid deadlocks between opposite Deals.
        wallets = {
            w.user_id: w
            for w in Wallet.objects.select_for_update()
            .filter(user_id__in=[deal.buyer_id, deal.seller_id])
            .order_by("id")
        }
        buyer, seller = wallets[deal.buyer_id], wallets[deal.seller_id]
        buyer.held_pkr -= deal.price_pkr
        seller.available_pkr += deal.price_pkr
        for w in (buyer, seller):
            w.updated_at = now
            w.save(update_fields=["available_pkr", "held_pkr", "updated_at"])
        self._ledger(seller, LedgerEntry.EntryType.RELEASE, deal.price_pkr, reason, deal.id, now)
        deal.status = Deal.Status.RELEASED
        deal.closed_at = now
        deal.close_reason = reason
        deal.save(update_fields=["status", "closed_at", "close_reason"])
        self._listings.mark_sold_from_deal(listing_id=deal.listing_id)
        for uid in (deal.buyer_id, deal.seller_id):
            self._notify(
                uid,
                kind="deal_released",
                subject=f"Deal #{deal.id} completed",
                body=f"PKR {deal.price_pkr:,} was released to the Seller. The Listing is now Sold.",
                deal_id=deal.id,
            )

    @staticmethod
    def _ledger(wallet: Wallet, kind: str, amount: int, reason: str, ref: int | None, now: datetime) -> None:
        LedgerEntry.objects.create(
            wallet=wallet,
            user_id=wallet.user_id,
            entry_type=kind,
            amount_pkr=amount,
            reason=reason,
            reference_id=ref,
            balance_after_available_pkr=wallet.available_pkr,
            balance_after_held_pkr=wallet.held_pkr,
            created_at=now,
        )

    def _notify(self, user_id: int, *, kind: str, subject: str, body: str, deal_id: int) -> None:
        user = self._users.get_user_by_id(user_id=user_id)
        if user is None:
            return
        self._notifications.enqueue(
            to_email=user.email, kind=kind, subject=subject, body=body, data={"deal_id": deal_id}
        )
