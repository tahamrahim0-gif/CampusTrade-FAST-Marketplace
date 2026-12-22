"""Django integration tests for S0a walking skeleton + S1b BR-14 guest guard."""

from django.conf import settings
from django.test import TestCase
from django.urls import reverse


class WalkingSkeletonWebTests(TestCase):
    def test_admin_is_not_installed_per_g04(self) -> None:
        self.assertNotIn("django.contrib.admin", settings.INSTALLED_APPS)

    def test_database_engine_is_postgresql_per_adr002(self) -> None:
        self.assertEqual(
            settings.DATABASES["default"]["ENGINE"],
            "django.db.backends.postgresql",
        )

    def test_open_question_defaults_exist_in_settings(self) -> None:
        self.assertEqual(settings.ACCEPTED_EMAIL_DOMAINS[0], "nu.edu.pk")
        self.assertEqual(settings.REPORT_MAX_OPEN_PER_USER_PER_LISTING, 1)
        self.assertEqual(settings.REMINDER_DAYS_BEFORE_EXPIRY, 2)
        self.assertIsNone(settings.RENEW_LIMIT)
        self.assertIsNone(settings.RELIST_LIMIT)
        self.assertEqual(settings.MESSAGING_BLOCKED_LISTING_STATUSES, {"sold", "removed"})
        self.assertEqual(settings.SUSPENSION_DAYS, 7)
        self.assertEqual(settings.DISPUTE_HIGHLIGHT_DAYS, 3)

    def test_visitor_is_redirected_from_home_and_login_renders_dark_theme(self) -> None:
        home_resp = self.client.get(reverse("web:home"))
        self.assertEqual(home_resp.status_code, 302)
        self.assertIn(reverse("web:login"), home_resp["Location"])

        login_resp = self.client.get(reverse("web:login"))
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, "CampusTrade")
        self.assertContains(login_resp, "Simulated Escrow Notice")
        self.assertContains(login_resp, "web/css/theme.css")

    def test_health_endpoint_confirms_postgresql_and_ports(self) -> None:
        response = self.client.get(reverse("web:health"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database_vendor"], "postgresql")
        self.assertIn("clock", payload["ports"])
        self.assertIn("notifications", payload["ports"])
        self.assertIn("wallet", payload["ports"])
