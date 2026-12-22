"""S2 tests: Create / Edit / Withdraw Listing, photos, price, expiry (FR-02, FR-03, BR-03, BR-05, BR-06, G-08).

EP = equivalence partition, BVA = boundary value analysis.
"""

import shutil
import tempfile
from datetime import datetime, timedelta, timezone

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from listings.api import MAX_PHOTO_BYTES, ListingService, ListingValidationError
from shared_kernel import (
    Actor,
    ActorRole,
    FixedClock,
    NotFoundError,
    PermissionDeniedError,
    StateTransitionError,
)

JPG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
PDF = b"%PDF-1.4" + b"0" * 100
GIF = b"GIF89a" + b"0" * 100

TEMP_MEDIA = tempfile.mkdtemp(prefix="ct-media-")


def jpg(name="a.jpg", data=JPG):
    return SimpleUploadedFile(name, data, content_type="image/jpeg")


def valid_data(**over):
    data = {
        "title": "Casio fx-991 calculator",
        "description": "Works fine, used one semester.",
        "category": "electronics",
        "condition": "used",
        "price_pkr": "4500",
    }
    data.update(over)
    return data


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ListingS2Tests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.t0 = datetime(2026, 11, 28, 9, 0, 0, tzinfo=timezone.utc)
        self.clock = FixedClock(self.t0)
        self.svc = ListingService(clock=self.clock)
        self.seller = Actor(user_id=101, role=ActorRole.USER, email="s@nu.edu.pk")
        self.other = Actor(user_id=202, role=ActorRole.USER, email="o@nu.edu.pk")
        self.admin = Actor(user_id=303, role=ActorRole.ADMIN, email="a@nu.edu.pk")

    def create(self, photos=None, **over):
        return self.svc.create_listing(
            actor=self.seller, data=valid_data(**over), photos=photos if photos is not None else [jpg()]
        )

    # ---- AC-02a -----------------------------------------------------------
    def test_valid_listing_is_active_with_14_day_expiry(self):
        dto = self.create()
        self.assertEqual(dto.status, "active")
        self.assertEqual(dto.expires_at, self.t0 + timedelta(days=14))
        self.assertEqual(len(dto.photo_ids), 1)

    # ---- AC-02b: missing fields -------------------------------------------
    def test_missing_fields_are_all_reported(self):
        with self.assertRaises(ListingValidationError) as ctx:
            self.svc.create_listing(
                actor=self.seller,
                data={"title": "  ", "description": "", "category": "", "condition": "", "price_pkr": ""},
                photos=[jpg()],
            )
        self.assertEqual(
            set(ctx.exception.field_errors),
            {"title", "description", "category", "condition", "price_pkr"},
        )

    def test_unknown_category_and_condition_refused(self):
        with self.assertRaises(ListingValidationError) as ctx:
            self.create(category="furniture", condition="broken")
        self.assertIn("category", ctx.exception.field_errors)
        self.assertIn("condition", ctx.exception.field_errors)

    # ---- AC-02c: photo count BVA 0/1/5/6 ------------------------------------
    def test_photo_count_boundaries(self):
        with self.assertRaises(ListingValidationError):
            self.create(photos=[])
        self.assertEqual(len(self.create(photos=[jpg()]).photo_ids), 1)
        self.assertEqual(len(self.create(photos=[jpg(f"{i}.jpg") for i in range(5)]).photo_ids), 5)
        with self.assertRaises(ListingValidationError):
            self.create(photos=[jpg(f"{i}.jpg") for i in range(6)])

    # ---- AC-02c: size BVA 5 MB vs 5 MB + 1 byte -----------------------------
    def test_photo_size_boundary(self):
        exact = JPG + b"0" * (MAX_PHOTO_BYTES - len(JPG))
        self.assertEqual(len(exact), MAX_PHOTO_BYTES)
        self.create(photos=[jpg(data=exact)])
        with self.assertRaises(ListingValidationError):
            self.create(photos=[jpg(data=exact + b"0")])

    # ---- AC-02c: file type EP -------------------------------------------------
    def test_png_accepted(self):
        self.create(photos=[SimpleUploadedFile("p.png", PNG, content_type="image/png")])

    def test_gif_pdf_and_renamed_pdf_refused(self):
        for upload in (
            SimpleUploadedFile("x.gif", GIF, content_type="image/gif"),
            SimpleUploadedFile("x.pdf", PDF, content_type="application/pdf"),
            SimpleUploadedFile("fake.jpg", PDF, content_type="image/jpeg"),
        ):
            with self.assertRaises(ListingValidationError, msg=upload.name):
                self.create(photos=[upload])

    # ---- price BVA ------------------------------------------------------------
    def test_price_boundaries(self):
        for bad in ("0", "10000001", "12.5", "-5", "abc"):
            with self.assertRaises(ListingValidationError, msg=bad):
                self.create(price_pkr=bad)
        self.assertEqual(self.create(price_pkr="1").price_pkr, 1)
        self.assertEqual(self.create(price_pkr="10000000").price_pkr, 10_000_000)

    # ---- G-08 -------------------------------------------------------------------
    def test_admin_cannot_create(self):
        with self.assertRaises(PermissionDeniedError):
            self.svc.create_listing(actor=self.admin, data=valid_data(), photos=[jpg()])

    # ---- AC-03a/b/c ---------------------------------------------------------
    def test_owner_edits_price(self):
        dto = self.create()
        edited = self.svc.edit_listing(actor=self.seller, listing_id=dto.id, data=valid_data(price_pkr="3000"))
        self.assertEqual(edited.price_pkr, 3000)
        self.assertEqual(len(edited.photo_ids), 1)  # photos kept

    def test_non_owner_cannot_edit_or_withdraw(self):
        dto = self.create()
        with self.assertRaises(PermissionDeniedError):
            self.svc.edit_listing(actor=self.other, listing_id=dto.id, data=valid_data(price_pkr="1"))
        with self.assertRaises(PermissionDeniedError):
            self.svc.withdraw_listing(actor=self.other, listing_id=dto.id)

    def test_in_hold_cannot_be_edited_or_withdrawn(self):
        from listings.models import Listing  # test-only direct state setup

        dto = self.create()
        Listing.objects.filter(id=dto.id).update(status="in_hold")
        with self.assertRaises(StateTransitionError):
            self.svc.edit_listing(actor=self.seller, listing_id=dto.id, data=valid_data(price_pkr="1"))
        with self.assertRaises(StateTransitionError):
            self.svc.withdraw_listing(actor=self.seller, listing_id=dto.id)
        self.assertEqual(Listing.objects.get(id=dto.id).price_pkr, 4500)

    def test_withdrawn_listing_hidden_from_others(self):
        dto = self.create()
        self.svc.withdraw_listing(actor=self.seller, listing_id=dto.id)
        with self.assertRaises(NotFoundError):
            self.svc.get_listing(actor=self.other, listing_id=dto.id)
        self.assertEqual(self.svc.get_listing(actor=self.seller, listing_id=dto.id).status, "withdrawn")

    # ---- expire_if_due (BR-06) ------------------------------------------------
    def test_expire_if_due_boundaries_and_idempotent(self):
        dto = self.create()
        self.clock.set(dto.expires_at - timedelta(seconds=1))
        self.assertFalse(self.svc.expire_if_due(listing_id=dto.id))
        self.clock.set(dto.expires_at)
        self.assertTrue(self.svc.expire_if_due(listing_id=dto.id))
        self.assertFalse(self.svc.expire_if_due(listing_id=dto.id))
        with self.assertRaises(NotFoundError):
            self.svc.get_listing(actor=self.other, listing_id=dto.id)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ListingWebS2Tests(TestCase):
    def test_visitor_redirected_to_login(self):
        resp = self.client.get("/listings/new/")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/accounts/login/", resp["Location"])
