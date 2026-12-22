"""S5 tests: start Deal (Hold), confirm receipt (Release), top-up.

FR-09, FR-10, FR-15, BR-15, BR-16, BR-21, NFR-04, AC-09a/c/d/e/f, AC-10a, AC-15a.
"""

import threading
from datetime import datetime, timedelta, timezone

from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase

from accounts.api import AccountsService
from escrow.api import DealService, EscrowWalletService
from listings.api import ListingService
from listings.models import Listing  # test-only fixture setup
from notifications.api import OutboxNotificationService
from shared_kernel import (
    Actor,
    ActorRole,
    ConflictError,
    FixedClock,
    InsufficientFundsError,
    PermissionDeniedError,
    StateTransitionError,
)


class DealFixture:
    def build(self):
        self.now = datetime(2026, 11, 28, 9, 0, tzinfo=timezone.utc)
        self.clock = FixedClock(self.now)
        self.notifications = OutboxNotificationService(clock=self.clock)
        self.wallets = EscrowWalletService(clock=self.clock)
        self.accounts = AccountsService(clock=self.clock, notifications=self.notifications, wallet_port=self.wallets)
        self.listings = ListingService(clock=self.clock)
        self.deals = DealService(
            clock=self.clock, notifications=self.notifications, listings=self.listings, user_lookup=self.accounts
        )
        self.seller = self.user("seller@nu.edu.pk")
        self.buyer = self.user("buyer@nu.edu.pk")

    def user(self, email):
        reg = self.accounts.register(email=email, password="password123", full_name=email.split("@")[0])
        token = str(self.notifications.get_record(reg.outbox_id).data["token"])
        uid = self.accounts.verify_email(raw_token=token).user.id
        return Actor(user_id=uid, role=ActorRole.USER, email=email)

    def listing(self, price=4500, seller=None):
        return Listing.objects.create(
            seller_id=(seller or self.seller).user_id,
            title="Casio calculator",
            description="fx-991",
            category="electronics",
            condition="used",
            price_pkr=price,
            created_at=self.now,
            updated_at=self.now,
            expires_at=self.now + timedelta(days=9),
        )

    def bal(self, actor):
        w = self.wallets.get_wallet(user_id=actor.user_id)
        return w.available_pkr, w.held_pkr


class DealS5Tests(DealFixture, TestCase):
    def setUp(self):
        self.build()

    def test_ac09a_ac09e_hold_moves_exact_price_and_total_unchanged(self):
        total_before = self.wallets.total_system_pkr()
        lst = self.listing(4500)
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        self.assertEqual(deal.status, "hold")
        self.assertEqual(self.bal(self.buyer), (95_500, 4_500))
        self.assertEqual(self.wallets.total_system_pkr(), total_before)
        lst.refresh_from_db()
        self.assertEqual(lst.status, "in_hold")
        self.assertEqual(lst.remaining_seconds, 9 * 24 * 3600)  # BR-07 kept for Refund
        self.assertEqual(deal.auto_release_at, self.now + timedelta(days=7))
        kinds = [r.kind for r in self.notifications.list_records()]
        self.assertIn("deal_started", kinds)

    def test_ac09f_balance_boundary(self):
        # balance == price allowed; price - 1 below balance refused
        exact = self.listing(100_000)
        self.deals.start_deal(actor=self.buyer, listing_id=exact.id)
        self.assertEqual(self.bal(self.buyer), (0, 100_000))
        other_buyer = self.user("b2@nu.edu.pk")
        self.deals.top_up(actor=other_buyer, amount_pkr=1)  # 100,001
        lst = self.listing(100_002)
        with self.assertRaises(InsufficientFundsError) as ctx:
            self.deals.start_deal(actor=other_buyer, listing_id=lst.id)
        self.assertIn("Add test funds", ctx.exception.message)
        self.assertEqual(self.bal(other_buyer), (100_001, 0))
        lst.refresh_from_db()
        self.assertEqual(lst.status, "active")  # rolled back with the refusal

    def test_ac09d_cannot_buy_own_listing(self):
        lst = self.listing()
        with self.assertRaises(PermissionDeniedError):
            self.deals.start_deal(actor=self.seller, listing_id=lst.id)

    def test_ac09c_second_deal_refused_and_hidden_from_search(self):
        lst = self.listing()
        self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        with self.assertRaises(ConflictError):
            self.deals.start_deal(actor=self.user("b3@nu.edu.pk"), listing_id=lst.id)
        self.assertEqual(self.listings.search_listings(query="calculator"), [])

    def test_admin_cannot_buy(self):
        lst = self.listing()
        admin = Actor(user_id=self.seller.user_id + 1000, role=ActorRole.ADMIN)
        with self.assertRaises(PermissionDeniedError):
            self.deals.start_deal(actor=admin, listing_id=lst.id)

    def test_nfr04_injected_failure_rolls_back_everything(self):
        failing = DealService(
            clock=self.clock,
            notifications=self.notifications,
            listings=self.listings,
            user_lookup=self.accounts,
            fail_after_hold_for_test=True,
        )
        lst = self.listing()
        with self.assertRaises(RuntimeError):
            failing.start_deal(actor=self.buyer, listing_id=lst.id)
        self.assertEqual(self.bal(self.buyer), (100_000, 0))
        lst.refresh_from_db()
        self.assertEqual(lst.status, "active")

    def test_ac10a_confirm_receipt_releases_and_sells(self):
        total_before = self.wallets.total_system_pkr()
        lst = self.listing(4500)
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        with self.assertRaises(PermissionDeniedError):
            self.deals.confirm_receipt(actor=self.seller, deal_id=deal.id)  # only Buyer
        done = self.deals.confirm_receipt(actor=self.buyer, deal_id=deal.id)
        self.assertEqual(done.status, "released")
        self.assertEqual(self.bal(self.buyer), (95_500, 0))
        self.assertEqual(self.bal(self.seller), (104_500, 0))
        self.assertEqual(self.wallets.total_system_pkr(), total_before)
        lst.refresh_from_db()
        self.assertEqual(lst.status, "sold")
        with self.assertRaises(StateTransitionError):
            self.deals.confirm_receipt(actor=self.buyer, deal_id=deal.id)  # no double release

    def test_ac15a_top_up_and_boundaries(self):
        self.deals.top_up(actor=self.buyer, amount_pkr=5000)
        self.assertEqual(self.bal(self.buyer), (105_000, 0))
        for bad in (0, -1, 1_000_001, True):
            with self.assertRaises(Exception, msg=str(bad)):
                self.deals.top_up(actor=self.buyer, amount_pkr=bad)


class TwoBuyersRaceS5Tests(DealFixture, TransactionTestCase):
    """BR-16 under real concurrency: two threads, two DB connections, one Listing."""

    def setUp(self):
        self.build()

    def test_two_buyers_at_once_only_one_wins(self):
        lst = self.listing(4500)
        b2 = self.user("b2@nu.edu.pk")
        barrier = threading.Barrier(2)
        results = {}

        def attempt(actor):
            try:
                barrier.wait()
                self.deals.start_deal(actor=actor, listing_id=lst.id)
                results[actor.email] = "won"
            except ConflictError:
                results[actor.email] = "refused"
            finally:
                close_old_connections()

        threads = [threading.Thread(target=attempt, args=(a,)) for a in (self.buyer, b2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        print(f"\n[BR-16 race] {results}")
        self.assertEqual(sorted(results.values()), ["refused", "won"])
        held = sorted([self.bal(self.buyer)[1], self.bal(b2)[1]])
        self.assertEqual(held, [0, 4500])
