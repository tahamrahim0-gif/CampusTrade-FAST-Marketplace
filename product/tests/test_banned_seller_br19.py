"""BR-19 / AC-13c (search part): a suspended or banned Seller's Listings are hidden."""

from datetime import timedelta

from django.test import TestCase

from shared_kernel import Actor, ActorRole, NotFoundError
from tests.test_deals_s5 import DealFixture


class BannedSellerHiddenTests(DealFixture, TestCase):
    def setUp(self):
        self.build()
        from shared_kernel import SYSTEM_ACTOR

        self.admin = self.accounts.create_admin(
            actor=SYSTEM_ACTOR, email="admin.br19@nu.edu.pk", password="password123", full_name="Admin"
        )

    def _admin_actor(self):
        return Actor(user_id=self.admin.id, role=ActorRole.ADMIN)

    def test_banned_and_suspended_sellers_hidden_from_search_and_detail(self):
        lst = self.listing()
        self.assertEqual(len(self.listings.search_listings(query="calculator")), 1)
        self.accounts.ban_user(actor=self._admin_actor(), user_id=self.seller.user_id)
        self.assertEqual(self.listings.search_listings(query="calculator"), [])
        with self.assertRaises(NotFoundError):
            self.listings.get_listing(actor=self.buyer, listing_id=lst.id)

        other = self.user("s2@nu.edu.pk")
        self.listing(seller=other)
        self.accounts.suspend_user(actor=self._admin_actor(), user_id=other.user_id, days=7)
        self.assertEqual(self.listings.search_listings(query="calculator"), [])
