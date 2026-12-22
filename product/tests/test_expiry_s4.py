"""S4-lite tests: expiry job, Mark Sold, Renew (FR-05, FR-06 renew, FR-07, BR-06, BR-07, BR-10, AC-05a/b, AC-06b, AC-07a)."""

from datetime import datetime, timedelta, timezone

from django.test import TestCase

from listings.api import ListingService
from listings.models import Listing  # test-only fixture setup
from scheduler.api import run_jobs_once
from shared_kernel import Actor, ActorRole, FixedClock, PermissionDeniedError, StateTransitionError


class ExpiryS4Tests(TestCase):
    def setUp(self):
        self.t0 = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
        self.clock = FixedClock(self.t0)
        self.svc = ListingService(clock=self.clock)
        self.seller = Actor(user_id=11, role=ActorRole.USER)
        self.other = Actor(user_id=22, role=ActorRole.USER)

    def make(self, status="active"):
        return Listing.objects.create(
            seller_id=11, title="Desk lamp", description="LED", category="hostel", condition="used",
            price_pkr=900, status=status, created_at=self.t0, updated_at=self.t0,
            expires_at=self.t0 + timedelta(days=14),
        )

    def status(self, lst):
        lst.refresh_from_db()
        return lst.status

    def test_ac05a_expiry_boundary_and_idempotent_job(self):
        lst = self.make()
        self.clock.set(lst.expires_at - timedelta(seconds=1))
        run_jobs_once(clock=self.clock)
        self.assertEqual(self.status(lst), "active")
        self.clock.set(lst.expires_at)  # now == expires_at -> expired
        first = run_jobs_once(clock=self.clock)
        self.assertTrue(first.all_ok)
        self.assertEqual(self.status(lst), "expired")
        second = run_jobs_once(clock=self.clock)
        self.assertIn("expired=0", [j.detail for j in second.jobs if j.job_name.startswith("listings")][0])
        self.assertEqual(self.svc.search_listings(query="lamp"), [])

    def test_ac05b_in_hold_does_not_expire(self):
        lst = self.make(status="in_hold")
        self.clock.set(lst.expires_at + timedelta(days=1))
        run_jobs_once(clock=self.clock)
        self.assertEqual(self.status(lst), "in_hold")

    def test_ac06b_renew_moves_expiry_to_14_days_from_now(self):
        lst = self.make()
        self.clock.advance(days=10)
        dto = self.svc.renew(actor=self.seller, listing_id=lst.id)
        self.assertEqual(dto.expires_at, self.clock.now() + timedelta(days=14))

    def test_renew_refused_for_non_owner_in_hold_or_already_expired(self):
        lst = self.make()
        with self.assertRaises(PermissionDeniedError):
            self.svc.renew(actor=self.other, listing_id=lst.id)
        self.clock.set(lst.expires_at)  # job has not run yet, but it is past due
        with self.assertRaises(StateTransitionError):
            self.svc.renew(actor=self.seller, listing_id=lst.id)
        held = self.make(status="in_hold")
        with self.assertRaises(StateTransitionError):
            self.svc.renew(actor=self.seller, listing_id=held.id)

    def test_ac07a_mark_sold_hides_from_search(self):
        lst = self.make()
        self.svc.mark_sold(actor=self.seller, listing_id=lst.id)
        self.assertEqual(self.status(lst), "sold")
        self.assertEqual(self.svc.search_listings(query="lamp"), [])

    def test_mark_sold_refused_in_hold_and_for_non_owner(self):
        held = self.make(status="in_hold")
        with self.assertRaises(StateTransitionError):
            self.svc.mark_sold(actor=self.seller, listing_id=held.id)
        with self.assertRaises(PermissionDeniedError):
            self.svc.mark_sold(actor=self.other, listing_id=self.make().id)
