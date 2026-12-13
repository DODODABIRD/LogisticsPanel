"""Smoke tests for every CRUD screen and the login wall.  Run:  python manage.py test"""
from io import StringIO
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from . import models as m
from .registry import TABLES
from .views import _pk_url

# Test-only account; real accounts are created by hand, never in code.
STAFF = {"username": "staf-uji", "password": "uji-Sandi-123"}


def panel_urls():
    """Every panel page: the dashboard plus each table's list/create/detail/update/delete."""
    yield reverse("dashboard")
    for slug, (model, _) in TABLES.items():
        pk = _pk_url(model.objects.first())
        yield reverse("list", args=[slug])
        yield reverse("create", args=[slug])
        for name in ("detail", "update", "delete"):
            yield reverse(name, args=[slug, pk])


class CrudPagesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        cls.user = get_user_model().objects.create_user(**STAFF)

    def setUp(self):
        self.client.force_login(self.user)

    def test_every_page_opens(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        for slug, (model, _) in TABLES.items():
            pk = _pk_url(model.objects.first())
            for url in [reverse("list", args=[slug]), reverse("list", args=[slug]) + "?q=a",
                        reverse("create", args=[slug]), reverse("detail", args=[slug, pk]),
                        reverse("update", args=[slug, pk]), reverse("delete", args=[slug, pk])]:
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)

    def test_create_update_delete_gudang(self):
        data = {"id_gudang": "GDG-BDG", "nama_gudang": "Gudang Gedebage", "kota": "Bandung",
                "alamat_lengkap": "Jl. Gedebage 1", "kapasitas_rak": 300}
        r = self.client.post(reverse("create", args=["gudang"]), data)
        self.assertRedirects(r, reverse("detail", args=["gudang", "GDG-BDG"]))
        data["kota"] = "Kab. Bandung"
        self.client.post(reverse("update", args=["gudang", "GDG-BDG"]), data)
        self.assertEqual(m.Gudang.objects.get(pk="GDG-BDG").kota, "Kab. Bandung")
        self.client.post(reverse("delete", args=["gudang", "GDG-BDG"]))
        self.assertFalse(m.Gudang.objects.filter(pk="GDG-BDG").exists())

    def test_protected_delete_is_refused(self):
        # A warehouse with pesanan cannot be deleted (on_delete=PROTECT)
        g = m.Gudang.objects.filter(pesanan__isnull=False).first()
        self.client.post(reverse("delete", args=["gudang", g.pk]))
        self.assertTrue(m.Gudang.objects.filter(pk=g.pk).exists())

    def test_validation_booked_over_fisik(self):
        inv = m.Inventaris.objects.first()
        r = self.client.post(reverse("update", args=["inventaris", inv.pk]), {
            "id_inventaris": inv.pk, "gudang": inv.gudang_id, "produk": inv.produk_id,
            "stok_fisik": 5, "stok_booked": 9})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "tidak boleh melebihi")

    def test_computed_values(self):
        s = m.Seller.objects.get(pk="SLR-001")
        top_ups = sum(x.nominal for x in s.mutasi.all())
        order_fees = sum(x.nominal for x in m.MutasiTagihan.objects.filter(pesanan__toko__seller=s))
        self.assertTrue(order_fees)  # the seed charges fees on SLR-001's orders
        self.assertEqual(s.saldo_deposit, top_ups + order_fees)
        i = m.Inventaris.objects.first()
        self.assertEqual(i.stok_siap_jual, i.stok_fisik - i.stok_booked)

    def test_mutasi_needs_exactly_one_owner(self):
        pesanan = m.Pesanan.objects.first()
        base = {"jenis_mutasi": "Biaya Penyimpanan", "nominal": "-5000", "tanggal_transaksi": "2026-12-13"}
        for i, owners in enumerate([{"seller": pesanan.toko.seller_id, "pesanan": pesanan.pk}, {}]):
            with self.subTest(owners=owners):
                r = self.client.post(reverse("create", args=["mutasi"]), {"id_mutasi": f"MUT-X{i}", **base, **owners})
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, "Isi tepat satu")
                self.assertFalse(m.MutasiTagihan.objects.filter(pk=f"MUT-X{i}").exists())

    def test_bundle_has_no_stock_of_its_own(self):
        bundle = m.Produk.objects.filter(is_bundling=True).first()
        r = self.client.post(reverse("create", args=["inventaris"]), {
            "id_inventaris": "INV-X", "gudang": m.Gudang.objects.first().pk, "produk": bundle.pk,
            "stok_fisik": 10, "stok_booked": 0})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Produk bundling tidak punya stok sendiri")
        self.assertFalse(m.Inventaris.objects.filter(pk="INV-X").exists())

    def test_bundle_component_cannot_be_a_bundle(self):
        bundle = m.Produk.objects.filter(is_bundling=True).first()
        other = m.Produk.objects.create(
            id_produk="PRD-X", seller=bundle.seller, sku_kode="X-BNDL", nama_produk="Bundle lain",
            berat_gram=1, panjang_cm=1, lebar_cm=1, tinggi_cm=1, kategori="Lain", is_bundling=True)
        r = self.client.post(reverse("create", args=["komponen-bundle"]),
                             {"bundle": bundle.pk, "komponen": other.pk, "qty": 1})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Komponen tidak boleh produk bundling")
        self.assertFalse(m.KomponenBundle.objects.filter(bundle=bundle, komponen=other).exists())

    def test_create_update_delete_komponen_bundle(self):
        bundle = m.Produk.objects.filter(is_bundling=True).first()
        part = m.Produk.objects.create(
            id_produk="PRD-X", seller=bundle.seller, sku_kode="X-TAS", nama_produk="Tas Kain",
            berat_gram=50, panjang_cm=30, lebar_cm=20, tinggi_cm=1, kategori="Lain")
        key = f"{bundle.pk}~{part.pk}"
        r = self.client.post(reverse("create", args=["komponen-bundle"]),
                             {"bundle": bundle.pk, "komponen": part.pk, "qty": 3})
        self.assertRedirects(r, reverse("detail", args=["komponen-bundle", key]))
        self.client.post(reverse("update", args=["komponen-bundle", key]),
                         {"bundle": bundle.pk, "komponen": part.pk, "qty": 5})
        self.assertEqual(m.KomponenBundle.objects.get(bundle=bundle, komponen=part).qty, 5)
        self.client.post(reverse("delete", args=["komponen-bundle", key]))
        self.assertFalse(m.KomponenBundle.objects.filter(bundle=bundle, komponen=part).exists())

    def test_produk_detail_lists_its_bundle_components(self):
        bundle = m.Produk.objects.filter(is_bundling=True).first()
        r = self.client.get(reverse("detail", args=["produk", bundle.pk]))
        self.assertContains(r, "Komponen Bundle (sebagai Produk Bundle)")
        self.assertContains(r, "Komponen Bundle (sebagai Produk Komponen)")
        self.assertContains(r, f"?bundle={bundle.pk}")

    def test_pages_show_who_is_logged_in(self):
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, STAFF["username"])
        self.assertContains(r, reverse("logout"))


class LoginWallTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        get_user_model().objects.create_user(**STAFF)

    def test_logged_out_visitor_is_sent_to_login(self):
        login = reverse("login")
        for url in panel_urls():
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertRedirects(r, f"{login}?next={quote(url)}", fetch_redirect_response=False)

    def test_logged_out_visitor_cannot_change_data(self):
        gudang = m.Gudang.objects.first()
        self.client.post(reverse("delete", args=["gudang", gudang.pk]))
        self.assertTrue(m.Gudang.objects.filter(pk=gudang.pk).exists())

    def test_login_page_opens_without_account(self):
        r = self.client.get(reverse("login"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Masuk")
        self.assertNotContains(r, reverse("list", args=["gudang"]))  # no table menu

    def test_login_returns_to_requested_page(self):
        target = reverse("list", args=["pesanan"])
        r = self.client.post(reverse("login"), {**STAFF, "next": target})
        self.assertRedirects(r, target)

    def test_login_without_next_goes_to_dashboard(self):
        r = self.client.post(reverse("login"), STAFF)
        self.assertRedirects(r, reverse("dashboard"))

    def test_wrong_password_is_refused(self):
        r = self.client.post(reverse("login"), {"username": STAFF["username"], "password": "salah"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "salah")
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_logout_ends_session(self):
        self.client.post(reverse("login"), STAFF)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        r = self.client.post(reverse("logout"))
        self.assertRedirects(r, reverse("login"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_admin_still_has_its_own_login(self):
        r = self.client.get("/admin/")
        self.assertRedirects(r, "/admin/login/?next=/admin/")
        self.assertEqual(self.client.get("/admin/login/").status_code, 200)
