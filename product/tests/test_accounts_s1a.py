"""PostgreSQL integration tests for Slice S1a: Register, Verify & PKR 100,000 Wallet.

Covers FR-01, FR-15, BR-01, BR-20, AC-01a/b/d, AC-15a (start), OQ-01, G-03, G-07, G-14.
"""

from datetime import datetime, timedelta, timezone

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.api import AccountsService
from config.wiring import wire_default_ports
from escrow.api import INITIAL_BALANCE_LEDGER_REASON, EscrowWalletService
from notifications.api import OutboxNotificationService
from shared_kernel import (
    SYSTEM_ACTOR,
    ConflictError,
    FixedClock,
    TokenExpiredError,
    TokenInvalidError,
    TokenUsedError,
    ValidationError,
)


class AccountsRegistrationAndVerificationTests(TestCase):
    def setUp(self) -> None:
        self.t0 = datetime(2026, 11, 26, 8, 0, 0, tzinfo=timezone.utc)
        self.clock = FixedClock(self.t0)
        self.notifications = OutboxNotificationService(clock=self.clock)
        self.wallets = EscrowWalletService(clock=self.clock)
        self.accounts = AccountsService(
            clock=self.clock,
            notifications=self.notifications,
            wallet_port=self.wallets,
        )
        wire_default_ports(
            clock=self.clock,
            notifications=self.notifications,
            wallet=self.wallets,
        )

    def tearDown(self) -> None:
        wire_default_ports()

    def _extract_token(self, outbox_id: int) -> str:
        record = self.notifications.get_record(outbox_id)
        self.assertIsNotNone(record)
        assert record is not None
        token = record.data.get("token")
        self.assertTrue(token)
        return str(token)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_register_and_verify_provisions_wallet_and_initial_balance_ledger(self) -> None:
        reg = self.accounts.register(
            email="  Sample.Student@ISB.NU.EDU.PK  ",
            password="password123",
            full_name="Taham Rahim",
        )
        self.assertEqual(reg.user.email, "sample.student@isb.nu.edu.pk")
        self.assertEqual(reg.user.status, "unverified")
        self.assertEqual(reg.user.role, "user")
        self.assertIsNone(reg.user.verified_at)
        self.assertEqual(reg.verification_expires_at, self.t0 + timedelta(hours=24))

        # Wallet must NOT exist prior to verification
        self.assertIsNone(self.wallets.get_wallet(user_id=reg.user.id))

        # Outbox email exists and delivers via scheduler sender
        token = self._extract_token(reg.outbox_id)
        send_summary = self.notifications.process_pending(actor=SYSTEM_ACTOR)
        self.assertEqual(send_summary.sent, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(token, mail.outbox[0].body)

        # Verify at t0 + 1 hour
        self.clock.advance(hours=1)
        verified = self.accounts.verify_email(raw_token=token)
        self.assertEqual(verified.user.status, "active")
        self.assertEqual(verified.user.verified_at, self.clock.now())

        # Wallet has PKR 100,000 available, 0 held + 'initial balance' ledger entry (G-14)
        self.assertEqual(verified.wallet.available_pkr, 100_000)
        self.assertEqual(verified.wallet.held_pkr, 0)
        self.assertEqual(self.wallets.total_system_pkr(), 100_000)

        entries = self.wallets.list_ledger_entries(user_id=reg.user.id)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].entry_type, "credit")
        self.assertEqual(entries[0].amount_pkr, 100_000)
        self.assertEqual(entries[0].reason, INITIAL_BALANCE_LEDGER_REASON)
        self.assertEqual(entries[0].balance_after_available_pkr, 100_000)
        self.assertEqual(entries[0].balance_after_held_pkr, 0)
        self.assertEqual(entries[0].created_at, self.clock.now())

    def test_duplicate_email_different_case_rejected(self) -> None:
        self.accounts.register(email="ali@nu.edu.pk", password="password123")
        with self.assertRaises(ConflictError):
            self.accounts.register(email="ALI@NU.EDU.PK", password="password456")
        self.assertEqual(len(self.notifications.list_records()), 1)

    def test_invalid_domains_and_short_password_rejected_at_service_layer(self) -> None:
        for bad_email in (
            "student@gmail.com",
            "student@evilnu.edu.pk",
            "student@nu.edu.pk.evil.com",
        ):
            with self.subTest(bad_email=bad_email):
                with self.assertRaises(ValidationError):
                    self.accounts.register(email=bad_email, password="password123")

        with self.assertRaises(ValidationError):
            self.accounts.register(email="valid@nu.edu.pk", password="1234567")

        self.assertEqual(self.notifications.list_records(), [])

    def test_token_bva_valid_one_second_before_24h(self) -> None:
        reg = self.accounts.register(email="bva_ok@nu.edu.pk", password="password123")
        token = self._extract_token(reg.outbox_id)

        self.clock.advance(hours=23, minutes=59, seconds=59)
        result = self.accounts.verify_email(raw_token=token)
        self.assertEqual(result.user.status, "active")
        self.assertEqual(result.wallet.available_pkr, 100_000)

    def test_token_bva_expired_at_exact_24h(self) -> None:
        reg = self.accounts.register(email="bva_exp@nu.edu.pk", password="password123")
        token = self._extract_token(reg.outbox_id)

        self.clock.advance(hours=24)
        with self.assertRaises(TokenExpiredError):
            self.accounts.verify_email(raw_token=token)

        user = self.accounts.get_user_by_id(user_id=reg.user.id)
        assert user is not None
        self.assertEqual(user.status, "unverified")
        self.assertIsNone(self.wallets.get_wallet(user_id=reg.user.id))

    def test_used_and_tampered_tokens_rejected_and_wallet_not_duplicated(self) -> None:
        reg = self.accounts.register(email="reuse@nu.edu.pk", password="password123")
        token = self._extract_token(reg.outbox_id)

        # Tampered token rejected before verification
        with self.assertRaises(TokenInvalidError):
            self.accounts.verify_email(raw_token=token + "tampered")

        # First valid verification succeeds
        self.accounts.verify_email(raw_token=token)

        # Re-using the same token fails and does NOT double-credit wallet
        with self.assertRaises(TokenUsedError):
            self.accounts.verify_email(raw_token=token)

        wallet = self.wallets.get_wallet(user_id=reg.user.id)
        assert wallet is not None
        self.assertEqual(wallet.available_pkr, 100_000)
        self.assertEqual(len(self.wallets.list_ledger_entries(user_id=reg.user.id)), 1)

    def test_resend_verification_invalidates_older_links_g07(self) -> None:
        reg = self.accounts.register(email="resend@nu.edu.pk", password="password123")
        old_token = self._extract_token(reg.outbox_id)

        self.clock.advance(hours=2)
        resent = self.accounts.resend_verification(email="RESEND@NU.EDU.PK")
        new_token = self._extract_token(resent.outbox_id)
        self.assertNotEqual(old_token, new_token)

        # Old link must fail even though it is within 24 hours
        with self.assertRaises(TokenInvalidError):
            self.accounts.verify_email(raw_token=old_token)

        # New link succeeds
        verified = self.accounts.verify_email(raw_token=new_token)
        self.assertEqual(verified.user.status, "active")
        self.assertEqual(verified.wallet.available_pkr, 100_000)

    def test_wallet_failure_rolls_back_verification_atomically(self) -> None:
        class BrokenWalletPort:
            def create_initial_wallet(self, *, user_id: int):
                raise RuntimeError("Simulated DB failure during wallet creation")

        accounts_with_broken_wallet = AccountsService(
            clock=self.clock,
            notifications=self.notifications,
            wallet_port=BrokenWalletPort(),
        )
        reg = accounts_with_broken_wallet.register(
            email="atomic@nu.edu.pk", password="password123"
        )
        token = self._extract_token(reg.outbox_id)

        with self.assertRaises(RuntimeError):
            accounts_with_broken_wallet.verify_email(raw_token=token)

        # User must still be unverified and no wallet created
        user = self.accounts.get_user_by_id(user_id=reg.user.id)
        assert user is not None
        self.assertEqual(user.status, "unverified")
        self.assertIsNone(self.wallets.get_wallet(user_id=reg.user.id))

        # And token is still unused so verification succeeds once wallet port works
        verified = self.accounts.verify_email(raw_token=token)
        self.assertEqual(verified.user.status, "active")
        self.assertEqual(verified.wallet.available_pkr, 100_000)

    def test_web_vertical_slice_register_verify_and_expired_resend_flow(self) -> None:
        # GET registration form
        get_resp = self.client.get(reverse("web:register"))
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "nu.edu.pk")

        # POST invalid domain stays on page with error
        bad_resp = self.client.post(
            reverse("web:register"),
            {
                "full_name": "Outside User",
                "email": "outside@gmail.com",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "Only FAST university emails")

        # POST valid FAST email redirects to register_done
        ok_resp = self.client.post(
            reverse("web:register"),
            {
                "full_name": "Web Student",
                "email": "web.student@isb.nu.edu.pk",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        self.assertRedirects(ok_resp, reverse("web:register_done"))

        records = self.notifications.list_records(kind="account_verification")
        self.assertEqual(len(records), 1)
        token = str(records[0].data["token"])

        # Advance 24h -> expired page shows "Send a new verification link" (G-07)
        self.clock.advance(hours=24)
        exp_resp = self.client.get(reverse("web:verify_email", args=[token]))
        self.assertEqual(exp_resp.status_code, 400)
        self.assertContains(exp_resp, "expired", status_code=400)
        self.assertContains(exp_resp, "Send a new verification link", status_code=400)

        # Request a new link via web form
        resend_resp = self.client.post(
            reverse("web:resend_verification"),
            {"email": "web.student@isb.nu.edu.pk"},
        )
        self.assertEqual(resend_resp.status_code, 200)
        self.assertContains(resend_resp, "new verification link")

        records2 = self.notifications.list_records(kind="account_verification")
        self.assertEqual(len(records2), 2)
        fresh_token = str(records2[-1].data["token"])

        # Open fresh verification link -> active + PKR 100,000 wallet displayed
        ver_resp = self.client.get(reverse("web:verify_email", args=[fresh_token]))
        self.assertEqual(ver_resp.status_code, 200)
        self.assertContains(ver_resp, "PKR 100000")
        self.assertContains(ver_resp, "initial balance")
