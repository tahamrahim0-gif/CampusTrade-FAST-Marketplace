"""S9 regression: every migrations folder must be a package, or `migrate` silently skips it
on a real database while the test runner still creates the tables."""

from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class MigrationsArePackagesTests(SimpleTestCase):
    def test_every_migrations_folder_has_init(self):
        missing = [
            str(d.relative_to(settings.BASE_DIR))
            for d in Path(settings.BASE_DIR).glob("*/migrations")
            if any(d.glob("0*.py")) and not (d / "__init__.py").exists()
        ]
        self.assertEqual(missing, [])
