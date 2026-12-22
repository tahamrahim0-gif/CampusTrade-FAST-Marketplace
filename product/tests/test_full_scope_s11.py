"""S11 tests: messaging (FR-08), reports and admin moderation (FR-12, FR-13), disputes (FR-11),
Decline Dispute check (FR-16), Auto-release and warning (FR-10, BR-17, BR-24, BR-25),
expiry Reminder and Relist (FR-06), and emails for these events (FR-14)."""

from datetime import timedelta

from django.test import TestCase

from listings.models import Listing  # test-only fixture setup
from messaging.api import MessagingService
from moderation.api import ModerationService
from shared_kernel import (
    SYSTEM_ACTOR,
    Actor,
    ActorRole,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
    ValidationError,
)
from tests.test_deals_s5 import DealFixture


class FullScopeFixture(DealFixture):
    def build(self):
        super().build()
        admin = self.accounts.create_admin(actor=SYSTEM_ACTOR, email="admin.s11@nu.edu.pk", password="password123", full_name="Admin")
        self.admin = Actor(user_id=admin.id, role=ActorRole.ADMIN)
        self.msg = MessagingService(clock=self.clock, notifications=self.notifications, listings=self.listings, user_lookup=self.accounts)
        self.mod = ModerationService(clock=self.clock, notifications=self.notifications, listings=self.listings, accounts=self.accounts)

    def kinds_to(self, email):
        return [r.kind for r in self.notifications.list_records() if r.to_email == email]


class MessagingS8Tests(FullScopeFixture, TestCase):
    def setUp(self):
        self.build()

    def test_ac08a_buyer_message_shows_in_seller_thread_and_emails_seller(self):
        lst = self.listing()
        t = self.msg.start_thread(actor=self.buyer, listing_id=lst.id)
        self.msg.send_message(actor=self.buyer, thread_id=t.id, body="Is it still available?")
        seller_view = self.msg.get_thread(actor=self.seller, thread_id=t.id)
        self.assertEqual([m.body for m in seller_view.messages], ["Is it still available?"])
        self.assertIn("new_message", self.kinds_to("seller@nu.edu.pk"))
        self.msg.send_message(actor=self.seller, thread_id=t.id, body="Yes, library at 3?")
        self.assertIn("new_message", self.kinds_to("buyer@nu.edu.pk"))
        self.assertEqual(self.msg.start_thread(actor=self.buyer, listing_id=lst.id).id, t.id)  # one thread per buyer

    def test_message_rules(self):
        lst = self.listing()
        with self.assertRaises(PermissionDeniedError):
            self.msg.start_thread(actor=self.seller, listing_id=lst.id)
        t = self.msg.start_thread(actor=self.buyer, listing_id=lst.id)
        for bad in ("", "   ", "x" * 1001):
            with self.assertRaises(ValidationError):
                self.msg.send_message(actor=self.buyer, thread_id=t.id, body=bad)
        self.msg.send_message(actor=self.buyer, thread_id=t.id, body="x" * 1000)
        outsider = self.user("out@nu.edu.pk")
        with self.assertRaises(NotFoundError):
            self.msg.get_thread(actor=outsider, thread_id=t.id)
        Listing.objects.filter(id=lst.id).update(status="sold")
        with self.assertRaises(StateTransitionError):
            self.msg.send_message(actor=self.buyer, thread_id=t.id, body="still there?")


class ModerationS7Tests(FullScopeFixture, TestCase):
    def setUp(self):
        self.build()

    def test_ac12a_ac13a_report_then_admin_removes(self):
        lst = self.listing()
        rep = self.mod.report_listing(actor=self.buyer, listing_id=lst.id, reason="Looks like a fake photo")
        self.assertEqual([r.id for r in self.mod.list_open_reports(actor=self.admin)], [rep.id])
        with self.assertRaises(ConflictError):
            self.mod.report_listing(actor=self.buyer, listing_id=lst.id, reason="again")
        with self.assertRaises(ValidationError):
            self.mod.report_listing(actor=self.user("x2@nu.edu.pk"), listing_id=lst.id, reason=" ")
        self.mod.remove_reported_listing(actor=self.admin, report_id=rep.id)
        lst.refresh_from_db()
        self.assertEqual(lst.status, "removed")
        self.assertEqual(self.listings.search_listings(query="calculator"), [])
        self.assertEqual(self.mod.list_open_reports(actor=self.admin), [])
        self.assertIn("report_outcome", self.kinds_to("buyer@nu.edu.pk"))

    def test_ac13d_non_admin_refused_and_own_listing_not_reportable(self):
        lst = self.listing()
        with self.assertRaises(PermissionDeniedError):
            self.mod.list_open_reports(actor=self.buyer)
        with self.assertRaises(PermissionDeniedError):
            self.mod.report_listing(actor=self.seller, listing_id=lst.id, reason="mine")
        with self.assertRaises(PermissionDeniedError):
            self.listings.remove_listing(actor=self.buyer, listing_id=lst.id)

    def test_ac13b_ban_blocks_login_ac13c_held_deal_goes_to_admin(self):
        lst = self.listing()
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        self.mod.ban_user(actor=self.admin, email="seller@nu.edu.pk")
        with self.assertRaises(Exception):
            self.accounts.authenticate(email="seller@nu.edu.pk", password="password123")
        queue = self.deals.list_admin_queue(actor=self.admin)
        self.assertEqual([row["deal"].id for row in queue], [deal.id])
        self.deals.admin_decide(actor=self.admin, deal_id=deal.id, outcome="refund")
        self.assertEqual(self.bal(self.buyer), (100_000, 0))
        self.assertEqual(self.listings.search_listings(query="calculator"), [])  # BR-19 still hidden


class DisputeS6bTests(FullScopeFixture, TestCase):
    def setUp(self):
        self.build()
        self.lst = self.listing(4500)
        self.deal = self.deals.start_deal(actor=self.buyer, listing_id=self.lst.id)

    def test_ac11a_ac11e_dispute_admin_refund(self):
        total = self.wallets.total_system_pkr()
        self.deals.raise_dispute(actor=self.buyer, deal_id=self.deal.id, reason="Item broken")
        with self.assertRaises(StateTransitionError):
            self.deals.raise_dispute(actor=self.seller, deal_id=self.deal.id, reason="me too")  # one per Deal
        with self.assertRaises(StateTransitionError):
            self.deals.decline(actor=self.seller, deal_id=self.deal.id, reason="no")  # FR-16 / BR-22
        with self.assertRaises(StateTransitionError):
            self.deals.confirm_receipt(actor=self.buyer, deal_id=self.deal.id)
        with self.assertRaises(PermissionDeniedError):
            self.deals.admin_decide(actor=self.buyer, deal_id=self.deal.id, outcome="refund")  # AC-11b
        self.deals.admin_decide(actor=self.admin, deal_id=self.deal.id, outcome="refund")
        self.assertEqual(self.bal(self.buyer), (100_000, 0))
        self.assertEqual(self.wallets.total_system_pkr(), total)
        self.lst.refresh_from_db()
        self.assertEqual(self.lst.status, "active")
        self.assertEqual(self.lst.expires_at, self.clock.now() + timedelta(days=9))  # BR-23
        self.assertIn("deal_refunded", self.kinds_to("seller@nu.edu.pk"))

    def test_admin_release(self):
        self.deals.raise_dispute(actor=self.seller, deal_id=self.deal.id, reason="Buyer has it")
        self.deals.admin_decide(actor=self.admin, deal_id=self.deal.id, outcome="release")
        self.assertEqual(self.bal(self.seller), (104_500, 0))

    def test_admin_cannot_decide_undisputed_deal(self):
        with self.assertRaises(PermissionDeniedError):
            self.deals.admin_decide(actor=self.admin, deal_id=self.deal.id, outcome="release")

    def test_ac11c_one_second_before_accepted_and_blocks_auto_release(self):
        self.clock.set(self.deal.auto_release_at - timedelta(seconds=1))
        self.deals.raise_dispute(actor=self.buyer, deal_id=self.deal.id, reason="late but valid")
        self.clock.set(self.deal.auto_release_at + timedelta(days=1))
        self.assertEqual(self.deals.run_auto_release(), 0)  # AC-10d
        self.assertEqual(self.bal(self.buyer), (95_500, 4_500))

    def test_ac11d_at_auto_release_time_refused_and_released(self):
        self.clock.set(self.deal.auto_release_at)
        with self.assertRaises(StateTransitionError):
            self.deals.raise_dispute(actor=self.buyer, deal_id=self.deal.id, reason="too late")
        self.lst.refresh_from_db()
        self.assertEqual(self.lst.status, "sold")
        self.assertEqual(self.bal(self.seller), (104_500, 0))

    def test_ac16c_decline_after_auto_release_time_refused(self):
        self.clock.set(self.deal.auto_release_at)
        with self.assertRaises(StateTransitionError):
            self.deals.decline(actor=self.seller, deal_id=self.deal.id, reason="changed mind")
        self.assertEqual(self.bal(self.seller), (104_500, 0))


class AutoReleaseS6cTests(FullScopeFixture, TestCase):
    def setUp(self):
        self.build()
        self.lst = self.listing(4500)
        self.deal = self.deals.start_deal(actor=self.buyer, listing_id=self.lst.id)

    def test_ac10b_ac10c_release_boundary_and_idempotent(self):
        self.clock.set(self.deal.auto_release_at - timedelta(seconds=1))
        self.assertEqual(self.deals.run_auto_release(), 0)
        self.clock.set(self.deal.auto_release_at)
        self.assertEqual(self.deals.run_auto_release(), 1)
        self.assertEqual(self.deals.run_auto_release(), 0)
        self.lst.refresh_from_db()
        self.assertEqual(self.lst.status, "sold")
        self.assertIn("deal_released", self.kinds_to("buyer@nu.edu.pk"))
        self.assertIn("deal_released", self.kinds_to("seller@nu.edu.pk"))

    def test_ac10e_warning_once_on_day_6_and_not_with_dispute(self):
        self.clock.set(self.deal.held_at + timedelta(days=6) - timedelta(seconds=1))
        self.assertEqual(self.deals.send_release_warnings(), 0)
        self.clock.set(self.deal.held_at + timedelta(days=6))
        self.assertEqual(self.deals.send_release_warnings(), 1)
        self.assertEqual(self.deals.send_release_warnings(), 0)
        self.assertIn("auto_release_warning", self.kinds_to("buyer@nu.edu.pk"))
        other = self.deals.start_deal(actor=self.user("b9@nu.edu.pk"), listing_id=self.listing().id)
        self.deals.raise_dispute(actor=self.seller, deal_id=other.id, reason="problem")
        self.clock.set(other.held_at + timedelta(days=6, hours=1))
        self.assertEqual(self.deals.send_release_warnings(), 0)


class ReminderRelistS4bTests(FullScopeFixture, TestCase):
    def setUp(self):
        self.build()

    def test_ac06a_reminder_two_days_before_once(self):
        lst = self.listing()  # expires in 9 days
        self.clock.set(lst.expires_at - timedelta(days=2, seconds=1))
        self.assertEqual(self.listings.send_expiry_reminders(notifications=self.notifications, user_lookup=self.accounts), 0)
        self.clock.set(lst.expires_at - timedelta(days=2))
        self.assertEqual(self.listings.send_expiry_reminders(notifications=self.notifications, user_lookup=self.accounts), 1)
        self.assertEqual(self.listings.send_expiry_reminders(notifications=self.notifications, user_lookup=self.accounts), 0)
        self.assertIn("listing_expiry_reminder", self.kinds_to("seller@nu.edu.pk"))

    def test_ac06c_relist_expired(self):
        lst = self.listing()
        with self.assertRaises(StateTransitionError):
            self.listings.relist(actor=self.seller, listing_id=lst.id)  # still Active
        self.clock.set(lst.expires_at)
        self.listings.expire_due_listings()
        with self.assertRaises(PermissionDeniedError):
            self.listings.relist(actor=self.buyer, listing_id=lst.id)
        dto = self.listings.relist(actor=self.seller, listing_id=lst.id)
        self.assertEqual(dto.status, "active")
        self.assertEqual(dto.expires_at, self.clock.now() + timedelta(days=14))
        self.assertEqual(len(self.listings.search_listings(query="calculator")), 1)
