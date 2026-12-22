"""DEMO DATA ONLY: four demo students with a buy/sell history built through the real services.

Run after seed_demo:  python manage.py seed_history
This is fake demo data for the presentation. It is NOT user testing and NOT NFR-02 evidence.
"""

from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError

from accounts.api import get_configured_accounts_service
from escrow.deal_services import DealService
from listings.api import ListingService
from notifications.api import OutboxNotificationService
from shared_kernel.actor import Actor, ActorRole
from shared_kernel.clock import FixedClock, SystemClock

PASSWORD = "demo-pass-123"
PEOPLE = [
    ("ali.demo@nu.edu.pk", "Ali Raza"),
    ("sara.demo@nu.edu.pk", "Sara Khan"),
    ("hamza.demo@nu.edu.pk", "Hamza Iqbal"),
    ("ayesha.demo@nu.edu.pk", "Ayesha Malik"),
]


def photo(label, color):
    from io import BytesIO
    from pathlib import Path

    real = Path(__file__).resolve().parents[3] / "listings" / "demo_photos" / f"{label.lower().replace(' ', '-')}.jpg"
    if real.exists():
        return SimpleUploadedFile(real.name, real.read_bytes(), content_type="image/jpeg")

    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (800, 600), color)
    d = ImageDraw.Draw(img)
    d.rectangle([40, 40, 760, 560], outline="#ffffff", width=4)
    try:
        f = ImageFont.truetype("arial.ttf", 64)
    except OSError:
        f = ImageFont.load_default()
    d.text(((800 - d.textlength(label, font=f)) / 2, 260), label, fill="#ffffff", font=f)
    buf = BytesIO()
    img.save(buf, "JPEG", quality=85)
    return SimpleUploadedFile("p.jpg", buf.getvalue(), content_type="image/jpeg")


class Command(BaseCommand):
    help = "DEMO DATA: create 4 demo students with purchases, sales, a held deal, a declined deal and an expired listing."

    def handle(self, *args, **opts):
        clock = SystemClock()
        notes = OutboxNotificationService(clock=clock)
        accounts = get_configured_accounts_service()
        if accounts.get_user_by_email(email=PEOPLE[0][0]) is not None:
            self.stdout.write("Demo history already exists; nothing to do.")
            return
        demo_seller = accounts.get_user_by_email(email="demo.seller@nu.edu.pk")
        if demo_seller is None:
            raise CommandError("Run `manage.py seed_demo` first.")

        actors = {}
        for email, name in PEOPLE:
            reg = accounts.register(email=email, password=PASSWORD, full_name=name)
            user = accounts.verify_email(raw_token=str(notes.get_record(reg.outbox_id).data["token"])).user
            actors[email.split(".")[0]] = Actor(user_id=user.id, role=ActorRole.USER, email=email)
        ali, sara, hamza, ayesha = (actors[k] for k in ("ali", "sara", "hamza", "ayesha"))

        listings = ListingService(clock=clock)
        deals = DealService(clock=clock, notifications=notes, listings=listings, user_lookup=accounts)

        def sell(actor, title, desc, cat, cond, price, color, label, svc=listings):
            return svc.create_listing(
                actor=actor,
                data={"title": title, "description": desc, "category": cat, "condition": cond, "price_pkr": str(price)},
                photos=[photo(label, color)],
            ).id

        # 1. Ali sells a book to Sara -> released
        l1 = sell(ali, "Data Structures - Goodrich (Java)", "Used for CS-218, clean.", "books", "used", 1400, "#3b2e6b", "DS Book")
        d1 = deals.start_deal(actor=sara, listing_id=l1)
        deals.confirm_receipt(actor=sara, deal_id=d1.id)
        # 2. Hamza sells a mini fridge to Ali -> released
        l2 = sell(hamza, "Mini fridge 45 L", "Perfect for hostel rooms. Moving out.", "hostel", "used", 9000, "#2f5b6b", "Mini Fridge")
        d2 = deals.start_deal(actor=ali, listing_id=l2)
        deals.confirm_receipt(actor=ali, deal_id=d2.id)
        # 3. Ali buys the demo seller's Casio calculator -> released
        casio = next(
            (x for x in listings.search_listings(query="fx-991ES") if x.seller_id == demo_seller.id), None
        )
        if casio:
            d3 = deals.start_deal(actor=ali, listing_id=casio.id)
            deals.confirm_receipt(actor=ali, deal_id=d3.id)
        # 4. Ali sells a heater, Hamza buys, Ali declines -> refunded, listing Active again
        l4 = sell(ali, "Room heater 1000 W", "Two heat settings.", "hostel", "like_new", 2500, "#8a3b1f", "Heater")
        d4 = deals.start_deal(actor=hamza, listing_id=l4)
        deals.decline(actor=ali, deal_id=d4.id, reason="Sorry, my roommate needs it this winter.")
        # 5. Sara sells earphones, Ayesha buys -> still on Hold (waiting for handover)
        l5 = sell(sara, "Noise-cancelling earphones", "Good for the library. Box included.", "electronics", "like_new", 2200, "#1f4b7a", "Earphones")
        deals.start_deal(actor=ayesha, listing_id=l5)
        # 6. Ayesha's lab manual posted 15 days ago -> Expired
        past = FixedClock(clock.now() - timedelta(days=15))
        sell(ayesha, "Physics lab manual (PHY-1001)", "Filled readings in pencil, easy to erase.", "books", "used", 400, "#5b6b2b", "Lab Manual", svc=ListingService(clock=past))
        expired = listings.expire_due_listings()
        # 7. Ayesha's table fan posted 10 days ago, then Renewed today
        l7 = sell(ayesha, "Table fan 16 inch", "Quiet, three speeds.", "hostel", "used", 2000, "#2b6b4b", "Table Fan", svc=ListingService(clock=FixedClock(clock.now() - timedelta(days=10))))
        listings.renew(actor=ayesha, listing_id=l7)
        # 8. Sara tops up test funds
        deals.top_up(actor=sara, amount_pkr=5000)
        # 9. Hamza has an open listing nobody bought yet
        sell(hamza, "Scientific graph paper pack", "50 sheets, A4.", "other", "new", 250, "#6b6b6b", "Graph Paper")

        self.stdout.write(self.style.SUCCESS(f"Demo history created (expired listings: {expired})."))
