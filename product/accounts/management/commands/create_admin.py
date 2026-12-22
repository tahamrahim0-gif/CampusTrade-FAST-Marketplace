"""Create a CampusTrade Admin account (BR-18, G-04, G-08).

Admins are created exclusively via this management command (never via web
registration) and receive NO simulated escrow wallet (AA-4 / G-08).
"""

from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from accounts.api import get_configured_accounts_service
from shared_kernel.actor import SYSTEM_ACTOR
from shared_kernel.errors import DomainError


class Command(BaseCommand):
    help = "Create an active CampusTrade Admin account (no wallet provisioned)."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--email",
            type=str,
            default="",
            help="FAST university email address for the Admin account.",
        )
        parser.add_argument(
            "--password",
            type=str,
            default="",
            help="Password (min 8 chars). If omitted, prompts securely.",
        )
        parser.add_argument(
            "--full-name",
            type=str,
            default="",
            help="Optional display name for the Admin account.",
        )

    def handle(self, *args, **options) -> None:
        email = (options.get("email") or "").strip()
        password = options.get("password") or ""
        full_name = (options.get("full_name") or "").strip()

        if not email:
            email = input("Admin FAST email (e.g. admin@nu.edu.pk): ").strip()
        if not password:
            pw1 = getpass("Password (min 8 chars): ")
            pw2 = getpass("Confirm password: ")
            if pw1 != pw2:
                raise CommandError("Passwords do not match.")
            password = pw1

        try:
            admin = get_configured_accounts_service().create_admin(
                actor=SYSTEM_ACTOR,
                email=email,
                password=password,
                full_name=full_name,
            )
        except DomainError as exc:
            raise CommandError(exc.message) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"[create_admin] Created admin account id={admin.id} "
                f"email={admin.email} role={admin.role} status={admin.status} "
                "(no wallet provisioned)."
            )
        )
