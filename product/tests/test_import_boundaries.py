"""Import-boundary & architecture constraint tests (Rule X-1, D-2, D-3, T-1).

Includes both:
- Positive test verifying the real CampusTrade codebase has 0 violations.
- Negative tests proving the checker FAILS on deliberately bad imports/calls.
"""

from pathlib import Path
import tempfile
import unittest

from tests.boundary_checker import check_project_boundaries

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ImportBoundaryTests(unittest.TestCase):
    def test_project_has_no_boundary_or_clock_violations(self) -> None:
        violations = check_project_boundaries(PROJECT_ROOT)
        formatted = "\n".join(
            f"[{v.rule}] {v.file_path}:{v.line} — {v.detail}" for v in violations
        )
        self.assertEqual(violations, [], f"Architecture violations found:\n{formatted}")

    def test_negative_bad_cross_module_import_fails(self) -> None:
        """Accounts importing Listings violates X-1 and MUST fail."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "accounts").mkdir()
            (root / "accounts" / "bad.py").write_text(
                "import listings.api\n", encoding="utf-8"
            )
            violations = check_project_boundaries(root)
            self.assertTrue(
                any(v.rule == "X-1" and "listings" in v.detail for v in violations),
                f"Expected X-1 violation, got: {violations}",
            )

    def test_negative_shared_kernel_importing_domain_module_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "shared_kernel").mkdir()
            (root / "shared_kernel" / "bad.py").write_text(
                "from accounts import api\n", encoding="utf-8"
            )
            violations = check_project_boundaries(root)
            self.assertTrue(any(v.rule == "X-1" for v in violations))

    def test_negative_scheduler_importing_moderation_before_s7_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scheduler").mkdir()
            (root / "scheduler" / "jobs.py").write_text(
                "from moderation import api\n", encoding="utf-8"
            )
            violations = check_project_boundaries(root)
            self.assertTrue(any(v.rule == "X-1" for v in violations))

    def test_negative_importing_other_module_models_fails_d2(self) -> None:
        """Even when module A may depend on module B, importing B.models violates D-2."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "listings").mkdir()
            (root / "listings" / "bad.py").write_text(
                "from accounts.models import User\n", encoding="utf-8"
            )
            violations = check_project_boundaries(root)
            self.assertTrue(any(v.rule == "D-2" for v in violations))

    def test_negative_cross_module_foreign_key_fails_d3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "listings").mkdir()
            (root / "listings" / "models.py").write_text(
                "from django.db import models\n"
                "class Listing(models.Model):\n"
                "    seller = models.ForeignKey('accounts.User', on_delete=models.CASCADE)\n",
                encoding="utf-8",
            )
            violations = check_project_boundaries(root)
            self.assertTrue(any(v.rule == "D-3/G-05" for v in violations))

    def test_negative_wall_clock_call_in_domain_module_fails_t1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "escrow").mkdir()
            (root / "escrow" / "service.py").write_text(
                "from django.utils import timezone\n"
                "def stamp():\n"
                "    return timezone.now()\n",
                encoding="utf-8",
            )
            violations = check_project_boundaries(root)
            self.assertTrue(any(v.rule == "T-1" for v in violations))
