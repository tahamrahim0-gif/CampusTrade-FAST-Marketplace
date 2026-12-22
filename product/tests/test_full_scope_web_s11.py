"""S11 web smoke tests: every new page renders and the main buttons work through HTTP."""

from django.test import TestCase

from config.wiring import wire_default_ports
from shared_kernel import SYSTEM_ACTOR
from tests.test_deals_s5 import DealFixture


class FullScopeWebTests(DealFixture, TestCase):
    def setUp(self):
        self.build()
        wire_default_ports(clock=self.clock, notifications=self.notifications, wallet=self.wallets)
        self.accounts.create_admin(actor=SYSTEM_ACTOR, email="admin.web@nu.edu.pk", password="password123", full_name="Admin")

    def tearDown(self):
        wire_default_ports()

    def login(self, email):
        self.client.post("/accounts/logout/")
        r = self.client.post("/accounts/login/", {"email": email, "password": "password123"})
        self.assertEqual(r.status_code, 302, email)

    def test_message_report_dispute_and_admin_flow(self):
        lst = self.listing()
        self.login("buyer@nu.edu.pk")
        page = self.client.get(f"/listings/{lst.id}/")
        self.assertContains(page, "Message Seller")
        self.assertContains(page, "Report this Listing")
        r = self.client.post(f"/listings/{lst.id}/message/")
        self.assertEqual(r.status_code, 302)
        thread_url = r["Location"]
        self.client.post(thread_url, {"body": "Hi, still available?"})
        self.assertContains(self.client.get(thread_url), "Hi, still available?")
        self.assertContains(self.client.get("/messages/"), lst.title)
        self.client.post(f"/listings/{lst.id}/report/", {"reason": "Suspicious price"})
        self.client.post(f"/listings/{lst.id}/buy/")
        deal_id = self.deals.list_my_deals(actor=self.buyer)[0].id
        self.assertContains(self.client.get(f"/deals/{deal_id}/"), "Raise a Dispute")
        self.client.post(f"/deals/{deal_id}/dispute/", {"reason": "Not as described"})
        self.assertContains(self.client.get(f"/deals/{deal_id}/"), "Dispute open")

        self.login("admin.web@nu.edu.pk")
        panel = self.client.get("/admin-panel/")
        self.assertContains(panel, "CampusTrade Moderation Panel")
        self.assertContains(panel, "Suspicious price")
        self.assertContains(panel, "Not as described")
        self.client.post("/admin-panel/action/", {"action": "refund", "deal_id": deal_id})
        self.assertEqual(self.bal(self.buyer), (100_000, 0))
        self.client.post("/admin-panel/action/", {"action": "ban", "email": "seller@nu.edu.pk"})
        self.assertContains(self.client.get("/admin-panel/"), "No Disputes")

        self.login("buyer@nu.edu.pk")
        self.assertEqual(self.client.get("/admin-panel/").status_code, 403)  # AC-13d
