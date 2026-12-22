"""PostgreSQL integration tests for Slice S1b: Login, Logout, Password Reset,
Role/Ban/Suspend Checks, Visitor Redirect (BR-14), and create_admin (BR-18).

Covers FR-01, BR-14, BR-18, NFR-01, AC-01c/e, AC-NFR01, G-03, G-04, G-07, G-08.
"""

from datetime import datetime, timezone
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.api import AccountsService
from config.wiring import wire_default_ports
from escrow.api import EscrowWalletService
from notifications.api import OutboxNotificationService
from shared_kernel import (
    SYSTEM_ACTOR,
    Actor,
    ActorRole,
    ActorStatus,
    AuthenticationFailedError,
    FixedClock,
    PermissionDeniedError,
    StateTransitionError,
    TokenExpiredError,
    TokenInvalidError,
    TokenUsedError,
    require_marketplace_user,
)


class AccountsLoginResetAndGuardsTests(TestCase):
    def setUp(self) -> None:
        self.t0 = datetime(2026, 11, 26, 12, 0, 0, tzinfo=timezone.utc)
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

    def _register_and_verify(
        self,
        email: str = "student@nu.edu.pk",
        password: str = "password123",
        full_name: str = "Test Student",
    ):
        reg = self.accounts.register(
            email=email, password=password, full_name=full_name
        )
        rec = self.notifications.get_record(reg.outbox_id)
        assert rec is not None
        token = str(rec.data["token"])
        verified = self.accounts.verify_email(raw_token=token)
        return verified.user

    def _create_admin(
        self,
        email: str = "admin@nu.edu.pk",
        password: str = "adminpass123",
        full_name: str = "Campus Admin",
    ):
        admin_dto = self.accounts.create_admin(
            actor=SYSTEM_ACTOR,
            email=email,
            password=password,
            full_name=full_name,
        )
        admin_actor = Actor(
            user_id=admin_dto.id,
            role=ActorRole.ADMIN,
            status=ActorStatus.ACTIVE,
            email=admin_dto.email,
        )
        return admin_dto, admin_actor

    # ------------------------------------------------------------------
    # 1. Login / Logout & Status Refusal (Unverified, Suspended, Banned)
    # ------------------------------------------------------------------
    def test_unverified_suspended_and_banned_logins_refused(self) -> None:
        # Unverified user cannot log in
        self.accounts.register(email="unver@nu.edu.pk", password="password123")
        with self.assertRaises(PermissionDeniedError) as ctx:
            self.accounts.authenticate(email="unver@nu.edu.pk", password="password123")
        self.assertEqual(ctx.exception.code, "account_unverified")

        # Wrong password fails with AuthenticationFailedError (does not leak status)
        with self.assertRaises(AuthenticationFailedError):
            self.accounts.authenticate(email="unver@nu.edu.pk", password="wrongpass")

        # Verified active user can log in (case-insensitive email)
        student = self._register_and_verify(email="active@nu.edu.pk", password="password123")
        login_res = self.accounts.authenticate(
            email="  ACTIVE@NU.EDU.PK ", password="password123"
        )
        self.assertEqual(login_res.user.id, student.id)

        _, admin_actor = self._create_admin()

        # Suspended user cannot log in
        self.accounts.suspend_user(actor=admin_actor, user_id=student.id)
        with self.assertRaises(PermissionDeniedError) as susp_ctx:
            self.accounts.authenticate(email="active@nu.edu.pk", password="password123")
        self.assertEqual(susp_ctx.exception.code, "account_suspended")

        # Reinstated user can log in again
        self.accounts.reinstate_user(actor=admin_actor, user_id=student.id)
        login_again = self.accounts.authenticate(
            email="active@nu.edu.pk", password="password123"
        )
        self.assertEqual(login_again.user.status, "active")

        # Banned user cannot log in and cannot be reinstated (OQ-15)
        self.accounts.ban_user(actor=admin_actor, user_id=student.id)
        with self.assertRaises(PermissionDeniedError) as ban_ctx:
            self.accounts.authenticate(email="active@nu.edu.pk", password="password123")
        self.assertEqual(ban_ctx.exception.code, "account_banned")

        with self.assertRaises(StateTransitionError):
            self.accounts.reinstate_user(actor=admin_actor, user_id=student.id)

    def test_web_login_logout_and_session_key_rotation(self) -> None:
        self._register_and_verify(email="webuser@nu.edu.pk", password="password123")

        # Visit login page first to establish anonymous session
        self.client.get(reverse("web:login"))
        old_session_key = self.client.session.session_key

        resp = self.client.post(
            reverse("web:login"),
            {"email": "webuser@nu.edu.pk", "password": "password123"},
        )
        self.assertRedirects(resp, reverse("web:home"))
        self.assertNotEqual(self.client.session.session_key, old_session_key)

        # Authenticated home renders user email and PKR 100,000 wallet
        home_resp = self.client.get(reverse("web:home"))
        self.assertEqual(home_resp.status_code, 200)
        self.assertContains(home_resp, "webuser@nu.edu.pk")
        self.assertContains(home_resp, "PKR 100000")

        # Logout flushes session and subsequent home visit redirects to login
        logout_resp = self.client.post(reverse("web:logout"))
        self.assertRedirects(logout_resp, reverse("web:login"))

        after_logout = self.client.get(reverse("web:home"))
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn(reverse("web:login"), after_logout["Location"])

    def test_ban_and_suspension_end_existing_session_immediately(self) -> None:
        student = self._register_and_verify(
            email="liveuser@nu.edu.pk", password="password123"
        )
        _, admin_actor = self._create_admin()

        # Log student in
        self.client.post(
            reverse("web:login"),
            {"email": "liveuser@nu.edu.pk", "password": "password123"},
        )
        self.assertEqual(self.client.get(reverse("web:account_profile")).status_code, 200)

        # Admin suspends user -> existing session ends on next request
        self.accounts.suspend_user(actor=admin_actor, user_id=student.id)
        kicked_susp = self.client.get(reverse("web:account_profile"))
        self.assertEqual(kicked_susp.status_code, 302)
        self.assertIn(reverse("web:login"), kicked_susp["Location"])

        # Reinstate & log in again
        self.accounts.reinstate_user(actor=admin_actor, user_id=student.id)
        self.client.post(
            reverse("web:login"),
            {"email": "liveuser@nu.edu.pk", "password": "password123"},
        )
        self.assertEqual(self.client.get(reverse("web:home")).status_code, 200)

        # Admin bans user -> existing session ends IMMEDIATELY on next request
        self.accounts.ban_user(actor=admin_actor, user_id=student.id)
        kicked_ban = self.client.get(reverse("web:home"))
        self.assertEqual(kicked_ban.status_code, 302)
        self.assertIn(reverse("web:login"), kicked_ban["Location"])

        # Verify login page shows refusal when banned user tries again
        retry_login = self.client.post(
            reverse("web:login"),
            {"email": "liveuser@nu.edu.pk", "password": "password123"},
        )
        self.assertEqual(retry_login.status_code, 200)
        self.assertContains(retry_login, "permanently banned")

    # ------------------------------------------------------------------
    # 2. Password Reset Flow (AC-01e, G-07: 1h BVA, single-use, old pw rejected)
    # ------------------------------------------------------------------
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_password_reset_happy_path_rejects_old_password_and_second_use(self) -> None:
        student = self._register_and_verify(
            email="resetme@nu.edu.pk", password="oldpassword1"
        )

        # Log in with old password first (to verify reset terminates active sessions)
        self.client.post(
            reverse("web:login"),
            {"email": "resetme@nu.edu.pk", "password": "oldpassword1"},
        )
        self.assertEqual(self.client.get(reverse("web:home")).status_code, 200)

        # Request reset link
        req = self.accounts.request_password_reset(email="RESETME@NU.EDU.PK")
        self.assertTrue(req.queued)
        assert req.outbox_id is not None

        # Deliver email via outbox
        self.notifications.process_pending(actor=SYSTEM_ACTOR)
        rec = self.notifications.get_record(req.outbox_id)
        assert rec is not None
        raw_token = str(rec.data["token"])
        self.assertTrue(any(raw_token in m.body for m in mail.outbox))

        # Advance 59m 59s (1 second before 1-hour expiry -> still valid)
        self.clock.advance(minutes=59, seconds=59)
        self.accounts.confirm_password_reset(
            raw_token=raw_token,
            new_password="newpassword2",
        )

        # Existing session from before reset is invalidated
        post_reset_home = self.client.get(reverse("web:home"))
        self.assertEqual(post_reset_home.status_code, 302)
        self.assertIn(reverse("web:login"), post_reset_home["Location"])

        # Old password is rejected
        with self.assertRaises(AuthenticationFailedError):
            self.accounts.authenticate(email="resetme@nu.edu.pk", password="oldpassword1")

        # New password succeeds
        ok = self.accounts.authenticate(email="resetme@nu.edu.pk", password="newpassword2")
        self.assertEqual(ok.user.id, student.id)

        # Reusing the same reset token fails
        with self.assertRaises(TokenUsedError):
            self.accounts.confirm_password_reset(
                raw_token=raw_token,
                new_password="thirdpassword3",
            )

    def test_password_reset_token_bva_1h_expiry_and_new_link_invalidation(self) -> None:
        self._register_and_verify(email="bvareset@nu.edu.pk", password="password123")

        req1 = self.accounts.request_password_reset(email="bvareset@nu.edu.pk")
        assert req1.outbox_id is not None
        tok1 = str(self.notifications.get_record(req1.outbox_id).data["token"])

        # Requesting a second link invalidates the first (G-07)
        self.clock.advance(minutes=10)
        req2 = self.accounts.request_password_reset(email="bvareset@nu.edu.pk")
        assert req2.outbox_id is not None
        tok2 = str(self.notifications.get_record(req2.outbox_id).data["token"])

        with self.assertRaises(TokenInvalidError):
            self.accounts.confirm_password_reset(
                raw_token=tok1, new_password="newpassword1"
            )

        # Exact 1h boundary on tok2 -> expired
        self.clock.advance(hours=1)
        with self.assertRaises(TokenExpiredError):
            self.accounts.confirm_password_reset(
                raw_token=tok2, new_password="newpassword1"
            )

        # Web confirm view on expired token shows "Send a new reset link" (G-07)
        exp_resp = self.client.get(reverse("web:password_reset_confirm", args=[tok2]))
        self.assertEqual(exp_resp.status_code, 400)
        self.assertContains(exp_resp, "expired", status_code=400)
        self.assertContains(exp_resp, "Send a new reset link", status_code=400)

    def test_password_reset_nonexistent_and_banned_email_do_not_queue(self) -> None:
        student = self._register_and_verify(
            email="bannedreset@nu.edu.pk", password="password123"
        )
        _, admin_actor = self._create_admin()
        self.accounts.ban_user(actor=admin_actor, user_id=student.id)

        r_unknown = self.accounts.request_password_reset(email="nobody@nu.edu.pk")
        r_banned = self.accounts.request_password_reset(email="bannedreset@nu.edu.pk")
        self.assertFalse(r_unknown.queued)
        self.assertFalse(r_banned.queued)
        self.assertEqual(
            self.notifications.list_records(kind="password_reset"),
            [],
        )

    def test_web_password_reset_vertical_slice(self) -> None:
        self._register_and_verify(email="webreset@nu.edu.pk", password="oldpassword1")

        req_resp = self.client.post(
            reverse("web:password_reset_request"),
            {"email": "webreset@nu.edu.pk"},
        )
        self.assertRedirects(req_resp, reverse("web:password_reset_done"))

        records = self.notifications.list_records(kind="password_reset")
        self.assertEqual(len(records), 1)
        tok = str(records[0].data["token"])

        get_form = self.client.get(reverse("web:password_reset_confirm", args=[tok]))
        self.assertEqual(get_form.status_code, 200)
        self.assertContains(get_form, "webreset@nu.edu.pk")

        post_reset = self.client.post(
            reverse("web:password_reset_confirm", args=[tok]),
            {
                "new_password": "freshpassword9",
                "confirm_password": "freshpassword9",
            },
        )
        self.assertRedirects(post_reset, reverse("web:password_reset_complete"))

        # Second visit to same token fails with 400
        reuse_resp = self.client.get(reverse("web:password_reset_confirm", args=[tok]))
        self.assertEqual(reuse_resp.status_code, 400)
        self.assertContains(reuse_resp, "already been used", status_code=400)

        # Login with new password works
        login_resp = self.client.post(
            reverse("web:login"),
            {"email": "webreset@nu.edu.pk", "password": "freshpassword9"},
        )
        self.assertRedirects(login_resp, reverse("web:home"))

    # ------------------------------------------------------------------
    # 3. BR-14 / AC-NFR01: Every non-public page redirects a Visitor
    # ------------------------------------------------------------------
    def test_every_protected_page_redirects_visitor_while_four_public_flows_stay_open(
        self,
    ) -> None:
        protected_urls = [
            reverse("web:home"),
            reverse("web:account_profile"),
            reverse("web:admin_panel"),
        ]
        for url in protected_urls:
            with self.subTest(protected_url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 302)
                self.assertIn(reverse("web:login"), resp["Location"])

        public_urls = [
            reverse("web:register"),
            reverse("web:register_done"),
            reverse("web:resend_verification"),
            reverse("web:login"),
            reverse("web:password_reset_request"),
            reverse("web:password_reset_done"),
            reverse("web:password_reset_complete"),
        ]
        for url in public_urls:
            with self.subTest(public_url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)

    # ------------------------------------------------------------------
    # 4. create_admin Command & Role / G-08 Guards (BR-18)
    # ------------------------------------------------------------------
    def test_create_admin_command_creates_admin_with_no_wallet_and_enforces_role_guards(
        self,
    ) -> None:
        out = StringIO()
        call_command(
            "create_admin",
            "--email",
            "Chief.Admin@NU.EDU.PK",
            "--password",
            "supersecret1",
            "--full-name",
            "Chief Admin",
            stdout=out,
        )
        self.assertIn("chief.admin@nu.edu.pk", out.getvalue())

        admin = self.accounts.get_user_by_email(email="chief.admin@nu.edu.pk")
        assert admin is not None
        self.assertEqual(admin.role, "admin")
        self.assertEqual(admin.status, "active")

        # AA-4 / G-08: Admin must NOT have a wallet
        self.assertIsNone(self.wallets.get_wallet(user_id=admin.id))

        # G-08: Admin actor refused by require_marketplace_user
        admin_actor = Actor(
            user_id=admin.id,
            role=ActorRole.ADMIN,
            status=ActorStatus.ACTIVE,
            email=admin.email,
        )
        with self.assertRaises(PermissionDeniedError):
            require_marketplace_user(admin_actor)

        # Duplicate admin email fails with CommandError
        with self.assertRaises(CommandError):
            call_command(
                "create_admin",
                "--email",
                "chief.admin@nu.edu.pk",
                "--password",
                "anotherpass9",
            )

        # Non-FAST domain rejected by create_admin
        with self.assertRaises(CommandError):
            call_command(
                "create_admin",
                "--email",
                "hacker@gmail.com",
                "--password",
                "anotherpass9",
            )

        # Student user cannot access /admin-panel/ (403 Forbidden)
        self._register_and_verify(email="normal@nu.edu.pk", password="password123")
        self.client.post(
            reverse("web:login"),
            {"email": "normal@nu.edu.pk", "password": "password123"},
        )
        student_admin_resp = self.client.get(reverse("web:admin_panel"))
        self.assertEqual(student_admin_resp.status_code, 403)
        self.assertContains(student_admin_resp, "Access Denied", status_code=403)

        # Admin user logs in and accesses /admin-panel/ (200 OK)
        self.client.post(reverse("web:logout"))
        self.client.post(
            reverse("web:login"),
            {"email": "chief.admin@nu.edu.pk", "password": "supersecret1"},
        )
        admin_resp = self.client.get(reverse("web:admin_panel"))
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, "CampusTrade Moderation Panel")
