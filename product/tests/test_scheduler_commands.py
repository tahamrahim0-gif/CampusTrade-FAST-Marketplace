"""Tests for S0b scheduler facade and Django management commands (G-11, T-4)."""

from datetime import datetime, timezone
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings

from config.wiring import wire_default_ports
from notifications.api import OutboxNotificationService
from scheduler.api import run_jobs_once
from shared_kernel import SYSTEM_ACTOR, Actor, ActorRole, FixedClock, PermissionDeniedError


class SchedulerCommandTests(TestCase):
    def setUp(self) -> None:
        self.clock = FixedClock(datetime(2026, 11, 26, 10, 0, 0, tzinfo=timezone.utc))
        self.notifications = OutboxNotificationService(clock=self.clock)
        wire_default_ports(clock=self.clock, notifications=self.notifications)

    def tearDown(self) -> None:
        wire_default_ports()

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_run_jobs_once_command_sends_pending_and_is_idempotent(self) -> None:
        self.notifications.enqueue(
            to_email="cmd@nu.edu.pk",
            kind="account_verification",
            subject="Verify account",
            body="Welcome to CampusTrade.",
        )

        out1 = StringIO()
        call_command("run_jobs_once", stdout=out1)
        self.assertIn("notifications.send_pending_emails: OK", out1.getvalue())
        self.assertIn("sent=1", out1.getvalue())
        self.assertEqual(len(mail.outbox), 1)

        out2 = StringIO()
        call_command("run_jobs_once", stdout=out2)
        self.assertIn("sent=0", out2.getvalue())
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_run_scheduler_command_executes_bounded_cycles(self) -> None:
        self.notifications.enqueue(
            to_email="loop@nu.edu.pk",
            kind="listing_reminder",
            subject="Reminder",
            body="2 days left.",
        )

        out = StringIO()
        call_command("run_scheduler", "--interval", "0", "--max-cycles", "2", stdout=out)
        output = out.getvalue()
        self.assertIn("cycle=1", output)
        self.assertIn("cycle=2", output)
        self.assertEqual(len(mail.outbox), 1)

    def test_run_jobs_once_rejects_non_system_actor(self) -> None:
        admin = Actor(user_id=1, role=ActorRole.ADMIN, email="admin@nu.edu.pk")
        with self.assertRaises(PermissionDeniedError):
            run_jobs_once(actor=admin, clock=self.clock)
