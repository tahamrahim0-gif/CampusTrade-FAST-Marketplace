"""Unit tests for Shared Kernel: Clock, Money, Actor/SYSTEM, Errors, Access."""

from datetime import datetime, timedelta, timezone
import unittest

from shared_kernel import (
    SYSTEM_ACTOR,
    VISITOR_ACTOR,
    Actor,
    ActorRole,
    ActorStatus,
    AuthenticationRequiredError,
    FixedClock,
    InsufficientFundsError,
    Money,
    PermissionDeniedError,
    SystemClock,
    ValidationError,
    require_active_user,
    require_admin,
    require_authenticated,
    require_marketplace_user,
    require_owner_or_admin,
    require_system,
)


class ClockTests(unittest.TestCase):
    def test_system_clock_returns_utc_aware_datetime(self) -> None:
        now = SystemClock().now()
        self.assertIsNotNone(now.tzinfo)
        self.assertEqual(now.utcoffset(), timedelta(0))

    def test_fixed_clock_can_be_set_and_advanced(self) -> None:
        t0 = datetime(2026, 11, 25, 10, 0, 0, tzinfo=timezone.utc)
        clock = FixedClock(t0)
        self.assertEqual(clock.now(), t0)

        clock.advance(days=7)
        self.assertEqual(clock.now(), datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc))

        t_exact = datetime(2026, 12, 10, 23, 59, 59, tzinfo=timezone.utc)
        clock.set(t_exact)
        self.assertEqual(clock.now(), t_exact)

    def test_fixed_clock_rejects_naive_datetime(self) -> None:
        with self.assertRaises(ValidationError):
            FixedClock(datetime(2026, 11, 25, 10, 0, 0))


class MoneyTests(unittest.TestCase):
    def test_money_accepts_zero_and_positive_ints(self) -> None:
        self.assertEqual(Money.zero().amount, 0)
        self.assertTrue(Money.zero().is_zero)
        m = Money.pkr(100_000)
        self.assertEqual(m.amount, 100_000)
        self.assertEqual(str(m), "PKR 100,000")

    def test_money_rejects_float_negative_bool_and_str(self) -> None:
        for invalid in (12.5, 0.0, -1, -100, True, False, "100", None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValidationError):
                    Money(invalid)  # type: ignore[arg-type]

    def test_money_arithmetic_and_insufficient_funds(self) -> None:
        wallet = Money(100_000)
        price = Money(4_500)
        self.assertEqual((wallet - price).amount, 95_500)
        self.assertEqual((Money(95_500) + price).amount, 100_000)

        with self.assertRaises(InsufficientFundsError):
            _ = Money(4_499) - price


class ActorAndAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.user = Actor(user_id=1, role=ActorRole.USER, status=ActorStatus.ACTIVE, email="a@nu.edu.pk")
        self.other_user = Actor(user_id=2, role=ActorRole.USER, status=ActorStatus.ACTIVE, email="b@nu.edu.pk")
        self.banned = Actor(user_id=3, role=ActorRole.USER, status=ActorStatus.BANNED, email="c@nu.edu.pk")
        self.suspended = Actor(user_id=4, role=ActorRole.USER, status=ActorStatus.SUSPENDED, email="d@nu.edu.pk")
        self.admin = Actor(user_id=99, role=ActorRole.ADMIN, status=ActorStatus.ACTIVE, email="admin@nu.edu.pk")

    def test_actor_invariants(self) -> None:
        self.assertTrue(SYSTEM_ACTOR.is_system)
        self.assertFalse(VISITOR_ACTOR.is_authenticated)
        with self.assertRaises(ValidationError):
            Actor(user_id=None, role=ActorRole.USER)
        with self.assertRaises(ValidationError):
            Actor(user_id=1, role=ActorRole.SYSTEM)

    def test_access_helpers_enforce_roles_and_g08(self) -> None:
        require_authenticated(self.user)
        require_active_user(self.user)
        require_marketplace_user(self.user)
        require_admin(self.admin)
        require_system(SYSTEM_ACTOR)
        require_owner_or_admin(self.user, owner_id=1)
        require_owner_or_admin(self.admin, owner_id=1)

        with self.assertRaises(AuthenticationRequiredError):
            require_authenticated(VISITOR_ACTOR)

        # G-08: Admin cannot create Listings or start Deals
        with self.assertRaises(PermissionDeniedError):
            require_marketplace_user(self.admin)

        with self.assertRaises(PermissionDeniedError):
            require_active_user(self.banned)

        with self.assertRaises(PermissionDeniedError):
            require_active_user(self.suspended)

        with self.assertRaises(PermissionDeniedError):
            require_admin(self.user)

        with self.assertRaises(PermissionDeniedError):
            require_system(self.admin)

        with self.assertRaises(PermissionDeniedError):
            require_owner_or_admin(self.other_user, owner_id=1)
