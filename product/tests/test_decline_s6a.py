"""S6a-lite tests: Seller Decline -> Refund (FR-16, BR-21, BR-22, BR-23, AC-05c/d, AC-16a/b)."""

from datetime import timedelta

from django.test import TestCase

from shared_kernel import PermissionDeniedError, StateTransitionError, ValidationError
from tests.test_deals_s5 import DealFixture


class DeclineS6aTests(DealFixture, TestCase):
    def setUp(self):
        self.build()

    def test_ac16a_decline_refunds_full_amount_and_listing_active(self):
        total = self.wallets.total_system_pkr()
        lst = self.listing(4500)
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        done = self.deals.decline(actor=self.seller, deal_id=deal.id, reason="Item broke")
        self.assertEqual(done.status, "refunded")
        self.assertEqual(self.bal(self.buyer), (100_000, 0))
        self.assertEqual(self.wallets.total_system_pkr(), total)
        lst.refresh_from_db()
        self.assertEqual(lst.status, "active")
        self.assertIn("deal_declined", [r.kind for r in self.notifications.list_records()])

    def test_ac05c_remaining_9_days_resumes_9_days_after_refund(self):
        lst = self.listing()  # expires in 9 days
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        self.clock.advance(days=3)
        self.deals.decline(actor=self.seller, deal_id=deal.id, reason="no")
        lst.refresh_from_db()
        self.assertEqual(lst.expires_at, self.clock.now() + timedelta(days=9))

    def test_ac05d_remaining_1_day_resumes_3_days_after_refund(self):
        lst = self.listing()
        lst.expires_at = self.now + timedelta(days=1)
        lst.save()
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        self.clock.advance(days=2)
        self.deals.decline(actor=self.seller, deal_id=deal.id, reason="no")
        lst.refresh_from_db()
        self.assertEqual(lst.expires_at, self.clock.now() + timedelta(days=3))

    def test_ac16b_refusals_leave_deal_unchanged(self):
        lst = self.listing()
        deal = self.deals.start_deal(actor=self.buyer, listing_id=lst.id)
        for bad_reason in ("", "   ", "x" * 201):
            with self.assertRaises(ValidationError, msg=repr(bad_reason)):
                self.deals.decline(actor=self.seller, deal_id=deal.id, reason=bad_reason)
        with self.assertRaises(PermissionDeniedError):
            self.deals.decline(actor=self.buyer, deal_id=deal.id, reason="mine")
        self.assertEqual(self.bal(self.buyer), (95_500, 4_500))
        self.deals.confirm_receipt(actor=self.buyer, deal_id=deal.id)
        with self.assertRaises(StateTransitionError):  # already Released
            self.deals.decline(actor=self.seller, deal_id=deal.id, reason="late")
