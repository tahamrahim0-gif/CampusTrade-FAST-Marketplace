"""Seed N Active Listings for search performance checks (NFR-03). Dev/test only."""

from datetime import timedelta

from django.core.management.base import BaseCommand

from listings.models import Listing
from shared_kernel.clock import SystemClock

WORDS = ["calculator", "textbook", "kettle", "lamp", "laptop", "mattress", "notes", "charger", "desk", "fan"]
CATS = ["books", "electronics", "hostel", "other"]
CONDS = ["new", "like_new", "used", "needs_repair"]


class Command(BaseCommand):
    help = "Create N Active Listings (default 1000) owned by seller id 999999."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=1000)
        parser.add_argument("--seller-id", type=int, default=999999)

    def handle(self, *args, **opts):
        created = seed(opts["count"], opts["seller_id"], SystemClock().now())
        self.stdout.write(self.style.SUCCESS(f"Seeded {created} listings."))


def seed(count: int, seller_id: int, now) -> int:
    rows = []
    for i in range(count):
        word = WORDS[i % len(WORDS)]
        rows.append(
            Listing(
                seller_id=seller_id,
                title=f"Seed {word} #{i}",
                description=f"Seeded item {i}: a {word} in good shape.",
                category=CATS[i % len(CATS)],
                condition=CONDS[i % len(CONDS)],
                price_pkr=100 + i,
                status=Listing.Status.ACTIVE,
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(days=14),
            )
        )
    Listing.objects.bulk_create(rows, batch_size=500)
    return count
