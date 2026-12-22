"""S11 per-feature web tests: each new feature exercised through HTTP pages and forms."""

from datetime import timedelta

from django.test import TestCase

from config.wiring import wire_default_ports
from listings.models import Listing  # test-only fixture setup
from shared_kernel import SYSTEM_ACTOR
from tests.test_deals_s5 import DealFixture


class S11WebBase(DealFixture):
    def setUp(self):
        self.build()
        wire_default_ports(clock=self.clock, notifications=self.notifications, wallet=self.wallets)
        self.accounts.create_admin(actor=SYSTEM_ACTOR, email="admin.f@nu.edu.pk", password="password123", full_name="Admin")
        self.lst = self.listing(4500)

    def tearDown(self):
        wire_default_ports()

    def login(self, email):
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.post("/accounts/login/", {"email": email, "password": "password123"}).status_code, 302)

    def kinds_to(self, email):
        return [r.kind for r in self.notifications.list_records() if r.to_email == email]


class MessagingWebTests(S11WebBase, TestCase):
    def test_messaging_pages(self):
        self.login("buyer@nu.edu.pk")
        self.assertContains(self.client.get("/messages/"), "No conversations yet")
        url = self.client.post(f"/listings/{self.lst.id}/message/")["Location"]
        self.client.post(url, {"body": ""})  # empty refused
        self.assertContains(self.client.get(url), "No messages yet")
        self.client.post(url, {"body": "Hello seller"})
        self.login("seller@nu.edu.pk")
        page = self.client.get(url)
        self.assertContains(page, "Hello seller")
        self.assertContains(page, "Buyer")
        self.assertIn("new_message", self.kinds_to("seller@nu.edu.pk"))

    def test_seller_has_no_message_button_on_own_listing(self):
        self.login("seller@nu.edu.pk")
        self.assertNotContains(self.client.get(f"/listings/{self.lst.id}/"), "Message Seller")


class ReportAndAdminWebTests(S11WebBase, TestCase):
    def test_report_remove_and_dismiss(self):
        self.login("buyer@nu.edu.pk")
        r = self.client.post(f"/listings/{self.lst.id}/report/", {"reason": "Fake"}, follow=True)
        self.assertContains(r, "Admin will review")
        other = self.listing(900)
        self.client.post(f"/listings/{other.id}/report/", {"reason": "Wrong category"})
        self.login("admin.f@nu.edu.pk")
        panel = self.client.get("/admin-panel/")
        self.assertContains(panel, "Fake")
        self.assertContains(panel, "Wrong category")
        reports = panel.context["reports"]
        fake = next(x for x in reports if x.reason == "Fake")
        wrong = next(x for x in reports if x.reason == "Wrong category")
        self.client.post("/admin-panel/action/", {"action": "remove_listing", "report_id": fake.id})
        self.client.post("/admin-panel/action/", {"action": "dismiss_report", "report_id": wrong.id})
        self.lst.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((self.lst.status, other.status), ("removed", "active"))
        self.assertContains(self.client.get("/admin-panel/"), "No open Reports")
        self.assertEqual(self.kinds_to("buyer@nu.edu.pk").count("report_outcome"), 2)

    def test_suspend_ban_reinstate_by_email(self):
        self.login("admin.f@nu.edu.pk")
        self.client.post("/admin-panel/action/", {"action": "suspend", "email": "seller@nu.edu.pk"})
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.post("/accounts/login/", {"email": "seller@nu.edu.pk", "password": "password123"}).status_code, 200)
        self.login("admin.f@nu.edu.pk")
        self.client.post("/admin-panel/action/", {"action": "reinstate", "email": "seller@nu.edu.pk"})
        self.client.post("/admin-panel/action/", {"action": "ban", "email": "seller@nu.edu.pk"})
        r = self.client.post("/admin-panel/action/", {"action": "ban", "email": "nobody@nu.edu.pk"}, follow=True)
        self.assertContains(r, "No account with that email")
        self.client.post("/accounts/logout/")
        self.assertEqual(self.client.post("/accounts/login/", {"email": "seller@nu.edu.pk", "password": "password123"}).status_code, 200)

    def test_student_cannot_post_admin_actions(self):
        self.login("buyer@nu.edu.pk")
        self.assertEqual(self.client.post("/admin-panel/action/", {"action": "ban", "email": "seller@nu.edu.pk"}).status_code, 403)


class DisputeAndAutoReleaseWebTests(S11WebBase, TestCase):
    def _buy(self):
        self.login("buyer@nu.edu.pk")
        self.client.post(f"/listings/{self.lst.id}/buy/")
        return self.deals.list_my_deals(actor=self.buyer)[0]

    def test_dispute_then_admin_release(self):
        deal = self._buy()
        self.client.post(f"/deals/{deal.id}/dispute/", {"reason": "Wrong item"})
        page = self.client.get(f"/deals/{deal.id}/")
        self.assertContains(page, "Dispute open")
        self.assertNotContains(page, "Raise Dispute")
        self.login("seller@nu.edu.pk")
        self.assertNotContains(self.client.get(f"/deals/{deal.id}/"), "Decline and refund")
        self.login("admin.f@nu.edu.pk")
        self.client.post("/admin-panel/action/", {"action": "release", "deal_id": deal.id})
        self.assertEqual(self.bal(self.seller), (104_500, 0))

    def test_auto_release_by_scheduler_job(self):
        from scheduler.api import run_jobs_once

        deal = self._buy()
        self.clock.set(deal.held_at + timedelta(days=6))
        run_jobs_once(clock=self.clock, notifications=self.notifications)
        self.assertIn("auto_release_warning", self.kinds_to("buyer@nu.edu.pk"))
        self.clock.set(deal.auto_release_at)
        result = run_jobs_once(clock=self.clock, notifications=self.notifications)
        self.assertTrue(result.all_ok)
        self.assertContains(self.client.get(f"/deals/{deal.id}/"), "released")


class RelistAndReminderWebTests(S11WebBase, TestCase):
    def test_relist_button_and_reminder_job(self):
        from scheduler.api import run_jobs_once

        self.clock.set(self.lst.expires_at - timedelta(days=2))
        run_jobs_once(clock=self.clock, notifications=self.notifications)
        self.assertIn("listing_expiry_reminder", self.kinds_to("seller@nu.edu.pk"))
        self.clock.set(self.lst.expires_at)
        run_jobs_once(clock=self.clock, notifications=self.notifications)
        self.login("seller@nu.edu.pk")
        self.assertContains(self.client.get(f"/listings/{self.lst.id}/"), "Relist for 14 days")
        self.client.post(f"/listings/{self.lst.id}/relist/")
        self.assertEqual(Listing.objects.get(id=self.lst.id).status, "active")
