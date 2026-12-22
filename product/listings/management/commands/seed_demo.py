"""Create a demo Seller and ~12 realistic FAST student Listings with generated photos.

Usage: python manage.py seed_demo          (idempotent: skips titles that already exist)
       python manage.py seed_demo --remove-benchmark   (also deletes "Seed ..." rows from seed_listings)

Photos are drawn locally with Pillow (no downloaded images). Dev/demo use only.
"""

from io import BytesIO
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand

from accounts.api import get_configured_accounts_service
from listings.api import ListingService
from listings.models import Listing
from shared_kernel.actor import Actor, ActorRole
from shared_kernel.clock import SystemClock

SELLER_EMAIL = "demo.seller@nu.edu.pk"
SELLER_PASSWORD = "demo-seller-123"  # local demo account only

# title, description, category, condition, price, background colour, label
ITEMS = [
    ("Casio fx-991ES Plus calculator", "Allowed in all FAST exams. Battery replaced last month.", "electronics", "like_new", 3200, "#1f3b5c", "fx-991ES"),
    ("OOP textbook - Robert Lafore (C++)", "4th edition, a few highlights in early chapters.", "books", "used", 1200, "#7a3e2b", "OOP C++"),
    ("Electric kettle 1.7 L", "Works perfectly, used in Boys Hostel 2 for one semester.", "hostel", "used", 1800, "#2f6b5a", "Kettle"),
    ("LED study lamp with USB port", "Three brightness levels, foldable neck.", "hostel", "like_new", 1500, "#a86b00", "Study Lamp"),
    ("Bicycle - 26 inch, 21 gears", "Good for getting around campus. New brake pads.", "other", "used", 14500, "#3d4a5c", "Cycle"),
    ("White lab coat (size M)", "Needed for Physics and Chemistry labs. Washed and ironed.", "other", "like_new", 900, "#5b6b7a", "Lab Coat"),
    ("Discrete Mathematics - Rosen", "7th edition, clean copy, no writing.", "books", "like_new", 1600, "#4b2e6b", "Discrete Math"),
    ("Logitech wireless mouse M185", "Comes with USB receiver. Light scratches.", "electronics", "used", 1100, "#2b4d7a", "Mouse"),
    ("Arduino Uno starter kit", "Board, breadboard, jumper wires, sensors. Used for one DLD project.", "electronics", "used", 4200, "#106b6b", "Arduino"),
    ("Engineering drawing set", "Compass, set squares and scale in a hard case.", "other", "new", 750, "#6b4f2b", "Drawing Set"),
    ("Single mattress foam 3 inch", "Clean, from day scholar shift. Pick up from hostel gate.", "hostel", "used", 3500, "#5c3d4a", "Mattress"),
    ("Old laptop charger (Dell 65W)", "Charges fine but the cable is taped near the plug.", "electronics", "needs_repair", 600, "#444444", "Charger"),
]


PHOTO_DIR = Path(__file__).resolve().parents[2] / "demo_photos"  # CC photos, see CREDITS.md
HISTORY_LABELS = {
    "Data Structures - Goodrich (Java)": "DS Book", "Mini fridge 45 L": "Mini Fridge", "Room heater 1000 W": "Heater",
    "Noise-cancelling earphones": "Earphones", "Physics lab manual (PHY-1001)": "Lab Manual",
    "Table fan 16 inch": "Table Fan", "Scientific graph paper pack": "Graph Paper",
}


def make_photo(label: str, color: str) -> SimpleUploadedFile:
    """Use the downloaded CC photo for this item if present, else draw a plain tile."""
    real = PHOTO_DIR / f"{label.lower().replace(' ', '-')}.jpg"
    if real.exists():
        return SimpleUploadedFile(real.name, real.read_bytes(), content_type="image/jpeg")
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (800, 600), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 760, 560], outline="#ffffff", width=4)
    try:
        font = ImageFont.truetype("arial.ttf", 72)
        small = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = small = ImageFont.load_default()
    w = draw.textlength(label, font=font)
    draw.text(((800 - w) / 2, 250), label, fill="#ffffff", font=font)
    draw.text((60, 500), "FAST CampusTrade", fill="#ffffffaa", font=small)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=85)
    return SimpleUploadedFile(f"{label.lower().replace(' ', '-')}.jpg", buf.getvalue(), content_type="image/jpeg")


class Command(BaseCommand):
    help = "Create a demo Seller and realistic demo Listings with photos."

    def add_arguments(self, parser):
        parser.add_argument("--refresh-photos", action="store_true", help="Replace photos of existing demo Listings.")
        parser.add_argument("--remove-benchmark", action="store_true", help='Delete "Seed ..." benchmark listings.')

    def handle(self, *args, **opts):
        if opts["remove_benchmark"]:
            n, _ = Listing.objects.filter(title__startswith="Seed ").delete()
            self.stdout.write(f"Removed {n} benchmark rows.")

        if opts["refresh_photos"]:
            from listings.models import ListingPhoto

            labels = {title: label for title, *_, label in ITEMS} | HISTORY_LABELS
            done = 0
            for listing in Listing.objects.filter(title__in=labels):
                upload = make_photo(labels[listing.title], "#444444")
                listing.photos.all().delete()
                ListingPhoto.objects.create(listing=listing, image=upload, content_type="image/jpeg", size_bytes=upload.size)
                done += 1
            self.stdout.write(f"Refreshed photos on {done} demo listings.")
            return

        accounts = get_configured_accounts_service()
        user = accounts.get_user_by_email(email=SELLER_EMAIL)
        if user is None:
            from notifications.api import OutboxNotificationService

            reg = accounts.register(email=SELLER_EMAIL, password=SELLER_PASSWORD, full_name="Demo Seller")
            token = str(OutboxNotificationService(clock=SystemClock()).get_record(reg.outbox_id).data["token"])
            user = accounts.verify_email(raw_token=token).user
        seller = Actor(user_id=user.id, role=ActorRole.USER, email=SELLER_EMAIL)

        service = ListingService(clock=SystemClock())
        created = 0
        for title, desc, cat, cond, price, color, label in ITEMS:
            if Listing.objects.filter(seller_id=user.id, title=title).exists():
                continue
            service.create_listing(
                actor=seller,
                data={"title": title, "description": desc, "category": cat, "condition": cond, "price_pkr": str(price)},
                photos=[make_photo(label, color)],
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Created {created} demo listings for {SELLER_EMAIL}."))
