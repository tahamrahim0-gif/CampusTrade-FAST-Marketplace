"""Integration tests for Slice S0b: Transactional Email Outbox (ADR-006, N-1, T-4)."""

from datetime import datetime, timezone

from django.core import mail
from django.db import transaction
from django.test import TestCase, override_settings

from notifications.api import OutboxNotificationService
from shared_kernel import (
    SYSTEM_ACTOR,
    Actor,
    ActorRole,
    FixedClock,
    PermissionDeniedError,
    ValidationError,
)


class EmailOutboxTests(TestCase):
    def setUp(self) -> None:
        self.clock = FixedClock(datetime(2026, 11, 26, 9, 0, 0, tzinfo=timezone.utc))
        self.service = OutboxNotificationService(clock=self.clock)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_enqueue_and_send_happy_path(self) -> None:
        outbox_id = self.service.enqueue(
            to_email="student@nu.edu.pk",
            kind="account_verification",
            subject="Verify your CampusTrade account",
            body="Click the link to verify.",
            data={"token": "demo-token-123"},
        )

        record = self.service.get_record(outbox_id)
        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record.status, "pending")
        self.assertEqual(record.attempts, 0)
        self.assertEqual(record.created_at, self.clock.now())

        summary = self.service.process_pending(actor=SYSTEM_ACTOR)
        self.assertEqual(summary.checked, 1)
        self.assertEqual(summary.sent, 1)
        self.assertEqual(summary.retried, 0)
        self.assertEqual(summary.failed, 0)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["student@nu.edu.pk"])
        self.assertEqual(mail.outbox[0].subject, "Verify your CampusTrade account")

        updated = self.service.get_record(outbox_id)
        assert updated is not None
        self.assertEqual(updated.status, "sent")
        self.assertEqual(updated.attempts, 1)
        self.assertEqual(updated.sent_at, self.clock.now())
        self.assertEqual(updated.last_error, "")

    def test_rolled_back_transaction_leaves_no_outbox_row(self) -> None:
        """ADR-006: outbox row commits/rolls back atomically with the domain write."""
        created_id: int | None = None
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                created_id = self.service.enqueue(
                    to_email="rollback@nu.edu.pk",
                    kind="deal_started",
                    subject="Deal started",
                    body="Should never persist.",
                )
                raise RuntimeError("Simulated mid-action failure")

        self.assertIsNotNone(created_id)
        assert created_id is not None
        self.assertIsNone(self.service.get_record(created_id))
        self.assertEqual(self.service.list_records(), [])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_running_sender_twice_sends_once_idempotent_t4(self) -> None:
        """Rule T-4: running the sender twice sends the email exactly once."""
        self.service.enqueue(
            to_email="once@nu.edu.pk",
            kind="listing_reminder",
            subject="Listing expiring soon",
            body="Renew within 2 days.",
        )

        first = self.service.process_pending(actor=SYSTEM_ACTOR)
        second = self.service.process_pending(actor=SYSTEM_ACTOR)

        self.assertEqual((first.checked, first.sent), (1, 1))
        self.assertEqual((second.checked, second.sent), (0, 0))
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(
        EMAIL_OUTBOX_MAX_ATTEMPTS=3,
        EMAIL_OUTBOX_RETRY_BASE_SECONDS=60,
    )
    def test_failed_send_retries_with_backoff_and_records_failed_n1(self) -> None:
        """Rule N-1: failed SMTP never raises out of the batch; retries then marks failed."""

        def broken_smtp(*args, **kwargs):
            raise ConnectionRefusedError("SMTP server unreachable")

        outbox_id = self.service.enqueue(
            to_email="retry@nu.edu.pk",
            kind="password_reset",
            subject="Reset password",
            body="Reset link inside.",
        )

        # Attempt 1 at t=0 -> pending, next_attempt_at = t + 60s
        s1 = self.service.process_pending(actor=SYSTEM_ACTOR, mail_sender=broken_smtp)
        self.assertEqual((s1.checked, s1.retried, s1.failed), (1, 1, 0))
        r1 = self.service.get_record(outbox_id)
        assert r1 is not None
        self.assertEqual(r1.status, "pending")
        self.assertEqual(r1.attempts, 1)
        self.assertIn("ConnectionRefusedError", r1.last_error)

        # At t+59s: not due yet -> skipped
        self.clock.advance(seconds=59)
        s_early = self.service.process_pending(
            actor=SYSTEM_ACTOR, mail_sender=broken_smtp
        )
        self.assertEqual(s_early.checked, 0)

        # At t+60s: Attempt 2 -> pending, next_attempt_at = t+60s + 120s
        self.clock.advance(seconds=1)
        s2 = self.service.process_pending(actor=SYSTEM_ACTOR, mail_sender=broken_smtp)
        self.assertEqual((s2.checked, s2.retried, s2.failed), (1, 1, 0))
        r2 = self.service.get_record(outbox_id)
        assert r2 is not None
        self.assertEqual(r2.status, "pending")
        self.assertEqual(r2.attempts, 2)

        # At t+180s: Attempt 3 (max_attempts) -> permanently failed
        self.clock.advance(seconds=120)
        s3 = self.service.process_pending(actor=SYSTEM_ACTOR, mail_sender=broken_smtp)
        self.assertEqual((s3.checked, s3.retried, s3.failed), (1, 0, 1))
        r3 = self.service.get_record(outbox_id)
        assert r3 is not None
        self.assertEqual(r3.status, "failed")
        self.assertEqual(r3.attempts, 3)
        self.assertIsNone(r3.sent_at)
        self.assertIn("SMTP server unreachable", r3.last_error)

        # Subsequent runs do not re-attempt permanently failed rows
        self.clock.advance(hours=24)
        s4 = self.service.process_pending(actor=SYSTEM_ACTOR, mail_sender=broken_smtp)
        self.assertEqual(s4.checked, 0)

    @override_settings(
        EMAIL_OUTBOX_MAX_ATTEMPTS=3,
        EMAIL_OUTBOX_RETRY_BASE_SECONDS=60,
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    )
    def test_transient_failure_recovers_on_retry(self) -> None:
        outbox_id = self.service.enqueue(
            to_email="recover@nu.edu.pk",
            kind="deal_confirmed",
            subject="Deal confirmed",
            body="Funds released.",
        )

        def flaky_once(*args, **kwargs):
            raise TimeoutError("Temporary SMTP timeout")

        s1 = self.service.process_pending(actor=SYSTEM_ACTOR, mail_sender=flaky_once)
        self.assertEqual(s1.retried, 1)

        self.clock.advance(seconds=60)
        s2 = self.service.process_pending(actor=SYSTEM_ACTOR)
        self.assertEqual(s2.sent, 1)
        self.assertEqual(len(mail.outbox), 1)
        rec = self.service.get_record(outbox_id)
        assert rec is not None
        self.assertEqual(rec.status, "sent")
        self.assertEqual(rec.attempts, 2)
        self.assertEqual(rec.last_error, "")

    def test_process_pending_requires_system_actor(self) -> None:
        student = Actor(user_id=7, role=ActorRole.USER, email="u@nu.edu.pk")
        with self.assertRaises(PermissionDeniedError):
            self.service.process_pending(actor=student)

    def test_enqueue_validates_required_fields(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.enqueue(
                to_email="not-an-email",
                kind="test",
                subject="Hi",
                body="Body",
            )
