"""Smoke tests for every CRUD screen and the login wall.  Run:  python manage.py test"""
from io import StringIO
from urllib.parse import quote

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse

from . import models as m
from . import services
from .registry import TABLES
from .views import _pk_url

# Test-only account; real accounts are created by hand, never in code.
STAFF = {"username": "staf-uji", "password": "uji-Sandi-123"}


def panel_urls():
    """Every panel page: the dashboard plus each table's list/create/detail/update/delete."""
    yield reverse("dashboard")
    yield reverse("proses-pesanan")
    yield reverse("proses-aksi", args=[m.Pesanan.objects.first().pk, "proses"])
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
        m.Pesanan.objects.update(status_pesanan="Baru")  # processed orders lock their rows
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
        m.Pesanan.objects.update(status_pesanan="Baru")  # processed orders lock their rows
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


class ProsesPesananTest(TestCase):
    """The order flow, through its pages. Table knowledge is mostly in the helpers at the top."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        cls.user = get_user_model().objects.create_user(**STAFF)

    def setUp(self):
        self.client.force_login(self.user)
        self.bundle = m.Produk.objects.get(sku_kode="KOPI-PAKET")  # 2x ARB + 1x ROB
        self.arb = m.Produk.objects.get(sku_kode="KOPI-ARB-250")
        self.rob = m.Produk.objects.get(sku_kode="KOPI-ROB-500")
        self.gudang = m.Gudang.objects.create(id_gudang="GDG-UJI", nama_gudang="Uji", kota="Uji",
                                              alamat_lengkap="Uji", kapasitas_rak=1)
        for p in (self.arb, self.rob):
            m.Inventaris.objects.create(id_inventaris=f"UJI-{p.pk}", gudang=self.gudang, produk=p, stok_fisik=10)

    def pesanan(self, *barang):
        p = m.Pesanan.objects.create(
            id_pesanan="PSN-UJI", toko=m.TokoIntegrasi.objects.filter(seller="SLR-001").first(), gudang=self.gudang,
            no_invoice_marketplace="PSN-UJI", nama_penerima="Uji", alamat_penerima="Uji",
            tanggal_pesanan="2026-12-13")
        for i, (produk, jumlah) in enumerate(barang):
            m.DetailPesanan.objects.create(id_detail_pesanan=f"DPS-UJI-{i}", pesanan=p, produk=produk,
                                           jumlah=jumlah, harga_satuan=1000)
        return p

    def stok(self, produk):
        i = m.Inventaris.objects.get(gudang=self.gudang, produk=produk)
        return i.stok_fisik, i.stok_booked

    def status(self):
        return m.Pesanan.objects.get(pk="PSN-UJI").status_pesanan

    def aksi(self, aksi, **data):
        return self.client.post(reverse("proses-aksi", args=["PSN-UJI", aksi]), data, follow=True)

    def kemas(self):
        return self.aksi("kemas", nama_ekspedisi="JNE", layanan="REG", ongkir="9000")

    def test_full_flow(self):
        p = self.pesanan((self.arb, 3))
        saldo = p.toko.seller.saldo_deposit
        self.aksi("proses")
        self.assertEqual((self.status(), self.stok(self.arb)), ("Diproses", (10, 3)))
        self.kemas()
        self.assertEqual((self.status(), self.stok(self.arb)), ("Dikemas", (10, 3)))
        self.assertEqual(p.toko.seller.saldo_deposit, saldo - 3500 - 2000 - 9000)
        self.aksi("kirim", no_resi="JN-UJI-1")
        self.assertEqual((self.status(), self.stok(self.arb)), ("Dikirim", (7, 0)))
        kiriman = m.Pengiriman.objects.get(pesanan=p)
        self.assertEqual(kiriman.no_resi, "JN-UJI-1")
        self.assertIsNotNone(kiriman.waktu_handover)
        self.aksi("selesai")
        self.assertEqual(self.status(), "Selesai")
        self.assertEqual(m.Pengiriman.objects.get(pesanan=p).status_pengiriman, "Terkirim")

    def test_bundle_and_single_share_component_stock(self):
        self.pesanan((self.bundle, 2), (self.arb, 1))
        self.aksi("proses")
        self.assertEqual((self.stok(self.arb), self.stok(self.rob)), ((10, 5), (10, 2)))

    def test_too_little_stock_changes_nothing(self):
        # ROB is enough (4 of 10), ARB only fails when both lines are added up (8 + 3 of 10)
        self.pesanan((self.bundle, 4), (self.arb, 3))
        self.assertContains(self.aksi("proses"), "Stok tidak cukup")
        self.assertEqual((self.status(), self.stok(self.arb), self.stok(self.rob)), ("Baru", (10, 0), (10, 0)))

    def test_empty_order_is_refused(self):
        self.pesanan()
        self.assertContains(self.aksi("proses"), "belum punya barang")
        self.assertEqual(self.status(), "Baru")

    def test_cancel_releases_stock(self):
        self.pesanan((self.arb, 3))
        self.aksi("proses")
        self.aksi("batalkan")
        self.assertEqual((self.status(), self.stok(self.arb)), ("Dibatalkan", (10, 0)))

    def test_repeated_or_out_of_order_action_is_refused(self):
        p = self.pesanan((self.arb, 3))
        self.aksi("kirim", no_resi="X")
        self.assertEqual(self.status(), "Baru")
        self.aksi("proses")
        self.assertContains(self.aksi("proses"), "tidak bisa dilakukan")
        with self.assertRaises(services.AksiDitolak):  # past the page's own check, as in a double click
            services.proses(p.pk)
        self.assertEqual(self.stok(self.arb), (10, 3))
        self.kemas()
        self.aksi("batalkan")
        self.assertEqual(self.status(), "Dikemas")

    def test_duplicate_resi_shows_error(self):
        resi = m.Pengiriman.objects.filter(no_resi__isnull=False).first().no_resi
        self.pesanan((self.arb, 3))
        self.aksi("proses")
        self.kemas()
        self.assertContains(self.aksi("kirim", no_resi=resi), "sudah dipakai")
        self.assertEqual((self.status(), self.stok(self.arb)), ("Dikemas", (10, 3)))

    def test_opening_an_action_page_changes_nothing(self):
        self.pesanan((self.arb, 3))
        self.assertEqual(self.client.get(reverse("proses-aksi", args=["PSN-UJI", "proses"])).status_code, 200)
        self.assertEqual((self.status(), self.stok(self.arb)), ("Baru", (10, 0)))
        self.assertEqual(self.client.get(reverse("proses-aksi", args=["PSN-UJI", "ngawur"])).status_code, 404)

    def test_list_tabs_and_search(self):
        self.pesanan((self.arb, 1))
        for status, _ in m.Pesanan.STATUS:
            self.assertEqual(self.client.get(reverse("proses-pesanan"), {"status": status}).status_code, 200)
        url = reverse("proses-aksi", args=["PSN-UJI", "proses"])
        self.assertContains(self.client.get(reverse("proses-pesanan"), {"q": "PSN-UJI"}), url)
        self.assertNotContains(self.client.get(reverse("proses-pesanan"), {"status": "Selesai"}), url)

    def ubah_pesanan(self, p, **data):
        self.client.post(reverse("update", args=["pesanan", p.pk]), {
            "id_pesanan": p.pk, "toko": p.toko_id, "gudang": p.gudang_id, "no_invoice_marketplace": p.pk,
            "nama_penerima": "Uji", "alamat_penerima": "Uji", "tanggal_pesanan": "2026-12-13",
            "opsi_packing": "Standar", **data})
        p.refresh_from_db()

    def test_table_screens_cannot_set_status(self):
        p = self.pesanan((self.arb, 3))
        self.ubah_pesanan(p, nama_penerima="Nama Lain", status_pesanan="Selesai")
        self.assertEqual((p.nama_penerima, p.status_pesanan), ("Nama Lain", "Baru"))

    def test_table_screens_cannot_change_a_processed_order(self):
        p = self.pesanan((self.arb, 3), (self.bundle, 1))
        self.aksi("proses")
        self.ubah_pesanan(p, nama_penerima="X")
        self.client.post(reverse("delete", args=["pesanan", p.pk]))
        self.client.post(reverse("delete", args=["detail-pesanan", "DPS-UJI-0"]))
        r = self.client.post(reverse("create", args=["detail-pesanan"]), {
            "id_detail_pesanan": "DPS-X", "pesanan": p.pk, "produk": self.rob.pk, "jumlah": 1, "harga_satuan": 1})
        self.assertContains(r, "berstatus Diproses")
        self.client.post(reverse("delete", args=["komponen-bundle", f"{self.bundle.pk}~{self.arb.pk}"]))
        self.assertEqual((p.nama_penerima, p.detail.count(), self.bundle.komponen.count()), ("Uji", 2, 2))

    def test_cancelled_order_can_be_deleted(self):
        self.pesanan((self.arb, 1))
        self.aksi("batalkan")
        self.client.post(reverse("delete", args=["pesanan", "PSN-UJI"]))
        self.assertFalse(m.Pesanan.objects.filter(pk="PSN-UJI").exists())

    def hitung_ulang(self, *args):
        out = StringIO()
        call_command("hitung_ulang_booked", *args, stdout=out)
        return out.getvalue()

    def test_recalculate_booked(self):
        self.assertIn("Tidak ada selisih", self.hitung_ulang())  # the seed follows the same rule
        self.pesanan((self.arb, 3))
        self.aksi("proses")
        inv = m.Inventaris.objects.filter(gudang=self.gudang, produk=self.arb)
        inv.update(stok_booked=8)
        self.assertIn("8 -> 3", self.hitung_ulang())
        self.assertEqual(self.stok(self.arb), (10, 8))  # only shown
        self.hitung_ulang("--simpan")
        self.assertEqual(self.stok(self.arb), (10, 3))
        inv.update(stok_fisik=2, stok_booked=0)
        with self.assertRaises(CommandError):
            self.hitung_ulang("--simpan")
        self.assertEqual(self.stok(self.arb), (2, 0))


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
