"""S3 tests: Search + Category filter + listing details (FR-04, BR-09, NFR-03, AC-04a/b, AC-NFR03)."""

import time
from datetime import datetime, timedelta, timezone

from django.test import TestCase

from accounts.api import AccountsService
from config.wiring import wire_default_ports
from escrow.api import EscrowWalletService
from listings.api import ListingService, ListingValidationError
from listings.management.commands.seed_listings import seed
from listings.models import Listing  # test-only fixture setup
from notifications.api import OutboxNotificationService
from shared_kernel import FixedClock


def make(now, title, description="plain item", category="other", status="active", expires_in_days=14):
    return Listing.objects.create(
        seller_id=1,
        title=title,
        description=description,
        category=category,
        condition="used",
        price_pkr=500,
        status=status,
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(days=expires_in_days),
    )


class SearchServiceS3Tests(TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 28, 9, 0, tzinfo=timezone.utc)
        self.svc = ListingService(clock=FixedClock(self.now))

    def ids(self, **kw):
        return {d.id for d in self.svc.search_listings(**kw)}

    def test_ac04a_keyword_matches_title_description_and_category_only_active(self):
        in_title = make(self.now, "Casio calculator")
        in_desc = make(self.now, "Maths kit", description="includes a calculator")
        books = make(self.now, "Old novel", category="books")
        make(self.now, "Sold calculator", status="sold")
        make(self.now, "Held calculator", status="in_hold")
        make(self.now, "Withdrawn calculator", status="withdrawn")
        make(self.now, "Expired calculator", status="expired")
        make(self.now, "Overdue calculator", expires_in_days=0)  # past expires_at, job not yet run
        self.assertEqual(self.ids(query="calculator"), {in_title.id, in_desc.id})
        self.assertEqual(self.ids(query="CALCULATOR"), {in_title.id, in_desc.id})
        self.assertEqual(self.ids(query="books"), {books.id})  # Category name match

    def test_ac04b_category_filter(self):
        e1 = make(self.now, "Laptop", category="electronics")
        make(self.now, "Kettle", category="hostel")
        self.assertEqual(self.ids(category="electronics"), {e1.id})

    def test_unknown_category_refused(self):
        with self.assertRaises(ListingValidationError):
            self.svc.search_listings(category="furniture")

    def test_query_length_boundary(self):
        self.svc.search_listings(query="a" * 100)
        with self.assertRaises(ListingValidationError):
            self.svc.search_listings(query="a" * 101)

    def test_no_results(self):
        make(self.now, "Lamp")
        self.assertEqual(self.ids(query="zzzz-nothing"), set())


class SearchWebS3Tests(TestCase):
    def setUp(self):
        clock = FixedClock(datetime(2026, 11, 28, 9, 0, tzinfo=timezone.utc))
        notifications = OutboxNotificationService(clock=clock)
        wallets = EscrowWalletService(clock=clock)
        wire_default_ports(clock=clock, notifications=notifications, wallet=wallets)
        self.clock = clock
        accounts = AccountsService(clock=clock, notifications=notifications, wallet_port=wallets)
        reg = accounts.register(email="buyer@nu.edu.pk", password="password123", full_name="Buyer")
        token = str(notifications.get_record(reg.outbox_id).data["token"])
        accounts.verify_email(raw_token=token)
        resp = self.client.post("/accounts/login/", {"email": "buyer@nu.edu.pk", "password": "password123"})
        self.assertEqual(resp.status_code, 302)

    def tearDown(self):
        wire_default_ports()

    def test_no_results_message_and_unavailable_page(self):
        resp = self.client.get("/search/", {"q": "nothing-here"})
        self.assertContains(resp, "No results")
        sold = make(self.clock.now(), "Sold lamp", status="sold")
        resp = self.client.get(f"/listings/{sold.id}/")
        self.assertContains(resp, "no longer available", status_code=404)

    def test_json_search(self):
        make(self.clock.now(), "Casio calculator", category="electronics")
        data = self.client.get("/api/listings/", {"q": "casio"}).json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["results"][0]["title"], "Casio calculator")

    def test_ac_nfr03_ten_searches_over_1000_listings_under_2s(self):
        seed(1000, 999999, self.clock.now())
        queries = ["calculator", "laptop", "kettle", "notes", "", "desk", "fan", "lamp", "charger", "zzz"]
        timings = []
        for q in queries:
            start = time.perf_counter()
            resp = self.client.get("/search/", {"q": q})
            timings.append(time.perf_counter() - start)
            self.assertEqual(resp.status_code, 200)
        print(f"\n[NFR-03] 10 searches over 1,000 listings: max {max(timings):.3f}s, "
              f"avg {sum(timings) / len(timings):.3f}s")
        self.assertLess(max(timings), 2.0)
