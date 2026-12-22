"""Pure-Python EP & BVA unit tests for S1a email domain and password rules (OQ-01, G-07)."""

import unittest

from accounts.api import normalize_and_validate_email, validate_password
from shared_kernel import ValidationError


class EmailDomainEquivalencePartitionTests(unittest.TestCase):
    ACCEPTED = ["nu.edu.pk"]

    def test_valid_fast_domains_and_normalization(self) -> None:
        cases = [
            ("student@nu.edu.pk", "student@nu.edu.pk"),
            ("student@isb.nu.edu.pk", "student@isb.nu.edu.pk"),
            ("student@lhr.cs.nu.edu.pk", "student@lhr.cs.nu.edu.pk"),
            ("I000000@NU.EDU.PK", "i000000@nu.edu.pk"),
            ("  Student.Name@ISB.NU.EDU.PK  ", "student.name@isb.nu.edu.pk"),
            ("student@nu.edu.pk ", "student@nu.edu.pk"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(
                    normalize_and_validate_email(raw, accepted_domains=self.ACCEPTED),
                    expected,
                )

    def test_invalid_domains_and_malformed_emails_rejected(self) -> None:
        invalid_cases = [
            "student@gmail.com",
            "student@evilnu.edu.pk",
            "student@nu.edu.pk.evil.com",
            "student @nu.edu.pk",
            "student@.nu.edu.pk",
            "student@nu.edu.pk.",
            "@nu.edu.pk",
            "nu.edu.pk",
            "a@b@nu.edu.pk",
            "",
            "   ",
        ]
        for raw in invalid_cases:
            with self.subTest(raw=raw):
                with self.assertRaises(ValidationError):
                    normalize_and_validate_email(raw, accepted_domains=self.ACCEPTED)

    def test_extra_configured_domain_is_honored(self) -> None:
        self.assertEqual(
            normalize_and_validate_email(
                "tester@demo.test.local",
                accepted_domains=["nu.edu.pk", "test.local"],
            ),
            "tester@demo.test.local",
        )


class PasswordBoundaryValueTests(unittest.TestCase):
    def test_password_length_7_rejected_and_8_accepted(self) -> None:
        with self.assertRaises(ValidationError):
            validate_password("1234567", min_length=8)

        self.assertEqual(validate_password("12345678", min_length=8), "12345678")

    def test_empty_and_blank_passwords_rejected(self) -> None:
        for bad in ("", "        "):
            with self.subTest(bad=bad):
                with self.assertRaises(ValidationError):
                    validate_password(bad, min_length=8)
