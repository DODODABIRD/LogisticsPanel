"""Smoke tests for every CRUD screen, the order and purchase flows, the ERD and the login wall.

Run:  python manage.py test
"""
import re
from io import StringIO
from pathlib import Path
from unittest import skipUnless
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import models as m
from . import services
from .registry import TABLES
from .views import _kode, _pk_url

# Test-only account; real accounts are created by hand, never in code.
STAFF = {"username": "staf-uji", "password": "uji-Sandi-123"}


def buka_kunci():
    """Processed orders and purchases lock their rows; put them all back to the first status."""
    m.OutboundPesanan.objects.update(statuspesanan="Baru")
    m.InboundPembelian.objects.update(status="Dipesan")


def panel_urls():
    """Every panel page: the dashboard, both flows, and each table's list/create/detail/update/delete."""
    yield reverse("dashboard")
    for alur in services.ALUR.values():
        yield reverse(alur.slug)
        yield reverse(f"{alur.slug}-aksi", args=[_pk_url(alur.model.objects.first()), next(iter(alur.aksi))])
    for slug, (model, _) in TABLES.items():
        pk = _pk_url(model.objects.first())
        yield reverse("list", args=[slug])
        yield reverse("create", args=[slug])
        for name in ("detail", "update", "delete"):
            yield reverse(name, args=[slug, pk])


class ErdTest(TestCase):
    """The models are exactly docs/erd/erd.mmd: no table, column, key or relationship more or less."""

    TIPE = {"string": {"CharField", "TextField"}, "int": {"IntegerField", "PositiveIntegerField"},
            "decimal": {"DecimalField"}, "datetime": {"DateTimeField"}}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        teks = (Path(settings.BASE_DIR) / "docs/erd/erd.mmd").read_text(encoding="utf-8")
        cls.tabel = {nama.lower(): [(tipe, kolom.lower(), set(re.findall("PK|FK", kunci)))
                                    for tipe, kolom, kunci in re.findall(r"^ +(\w+) (\w+)(.*)$", isi, re.M)]
                     for nama, isi in re.findall(r"^  (\w+) \{\n(.*?)^  \}", teks, re.M | re.S)}
        cls.relasi = {(a.lower(), b.lower()) for a, b in re.findall(r"(\w+) \|\|--o\{ (\w+)", teks)}
        cls.model = {model._meta.db_table: model._meta for model, _ in TABLES.values()}

    def test_tables(self):
        self.assertEqual(len(self.tabel), 17)
        self.assertEqual(set(self.tabel), set(self.model))

    def test_columns_types_and_keys(self):
        for nama, kolom in self.tabel.items():
            meta = self.model[nama]
            with connection.cursor() as c:
                di_db = {x.name for x in connection.introspection.get_table_description(c, nama)}
            self.assertEqual(di_db, {k for _, k, _ in kolom}, nama)
            pk = [f.column for f in meta.pk.fields] if meta.is_composite_pk else [meta.pk.column]
            self.assertEqual(set(pk), {k for _, k, kunci in kolom if "PK" in kunci}, nama)
            fk = {f.column for f in meta.fields if f.column and f.is_relation}
            for f in meta.fields:
                if f.is_relation and not f.column:  # the two-part link to RAK_AREA
                    fk |= set(f.from_fields) & {x.column for x in meta.fields}
            self.assertEqual(fk, {k for _, k, kunci in kolom if "FK" in kunci}, nama)
            tipe = {}
            for f in meta.fields:
                if f.column:
                    f_tipe = f.target_field if f.is_relation else getattr(f, "output_field", f)
                    tipe[f.column] = f_tipe.get_internal_type()
            for t, k, _ in kolom:
                self.assertIn(tipe[k], self.TIPE[t], f"{nama}.{k}")

    def test_relationships(self):
        ada = {(f.related_model._meta.db_table, nama)
               for nama, meta in self.model.items() for f in meta.fields if f.is_relation}
        # RAK_SKU.Gudang is marked FK in the ERD, but it has no line to GUDANG of its own.
        self.assertEqual(ada - {("gudang", "rak_sku")}, self.relasi)

    @skipUnless(connection.vendor == "postgresql", "SQLite has no composite foreign keys here")
    def test_postgres_constraints(self):
        with connection.cursor() as c:
            c.execute("SELECT conrelid::regclass::text FROM pg_constraint WHERE conname LIKE '%_rak_fk'")
            self.assertEqual({r[0] for r in c.fetchall()}, {"inventory_list", "rak_sku", "riwayat_stok_sku"})
            c.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity"
                      " AND tablename <> 'django_migrations'")
            self.assertEqual(c.fetchone()[0], 0)
        g = m.Gudang.objects.create(nama_gudang="G", alamat="x")
        with self.assertRaises(IntegrityError), transaction.atomic():
            m.RiwayatStokSku.objects.create(nomor_sku="X", gudang=g, nomorrak="TIDAK-ADA", judul_sku="x")
            connection.check_constraints()


class CrudPagesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        cls.user = get_user_model().objects.create_user(**STAFF)

    def setUp(self):
        self.client.force_login(self.user)

    def test_every_page_opens(self):
        buka_kunci()
        for url in [*panel_urls(), *(reverse("list", args=[s]) + "?q=a" for s in TABLES)]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_admin_pages_open(self):
        self.client.force_login(get_user_model().objects.create_superuser("bos", password="x"))
        for model, _ in TABLES.values():
            if not model._meta.is_composite_pk:
                with self.subTest(model=model):
                    nama = f"admin:logistik_{model._meta.model_name}"
                    self.assertEqual(self.client.get(reverse(f"{nama}_changelist")).status_code, 200)
                    self.assertEqual(self.client.get(
                        reverse(f"{nama}_change", args=[model.objects.first().pk])).status_code, 200)

    def test_create_update_delete_gudang(self):
        data = {"nama_gudang": "Gudang Gedebage", "alamat": "Jl. Gedebage 1"}
        r = self.client.post(reverse("create", args=["gudang"]), data)
        url = reverse("detail", args=["gudang", "Gudang Gedebage"])
        self.assertRedirects(r, url)
        self.client.post(reverse("update", args=["gudang", "Gudang Gedebage"]), {**data, "alamat": "Baru"})
        self.assertEqual(m.Gudang.objects.get(pk="Gudang Gedebage").alamat, "Baru")
        self.client.post(reverse("delete", args=["gudang", "Gudang Gedebage"]))
        self.assertFalse(m.Gudang.objects.filter(pk="Gudang Gedebage").exists())

    def test_key_with_slash_and_tilde(self):
        for nama in ("Baju/Celana ~1", "a~-b", "50% #1?"):
            with self.subTest(nama=nama):
                r = self.client.post(reverse("create", args=["kategori-sekunder"]),
                                     {"secondary_category": nama, "primary_category": "Fashion"}, follow=True)
                self.assertContains(r, "berhasil ditambahkan")
                self.assertEqual(self.client.get(reverse("list", args=["kategori-sekunder"])).status_code, 200)
                self.client.post(reverse("delete", args=["kategori-sekunder", _kode(nama)]))
                self.assertFalse(m.KategoriSekunder.objects.filter(pk=nama).exists())

    def test_composite_key_rows(self):
        g = m.Gudang.objects.first()
        data = {"gudang": g.pk, "nama_rak": "Z/1", "area_gudang": "", "jenis_rak": "", "catatan": ""}
        self.client.post(reverse("create", args=["rak-area"]), data)
        rak = m.RakArea.objects.get(gudang=g, nama_rak="Z/1")
        # A second row with the same key is refused and doesn't overwrite the first.
        r = self.client.post(reverse("create", args=["rak-area"]), {**data, "catatan": "timpa"})
        self.assertContains(r, "sudah ada")
        self.client.post(reverse("update", args=["rak-area", _pk_url(rak)]), {**data, "jenis_rak": "Pallet"})
        rak.refresh_from_db()
        self.assertEqual((rak.jenis_rak, rak.catatan), ("Pallet", ""))
        self.client.post(reverse("delete", args=["rak-area", _pk_url(rak)]))
        self.assertFalse(m.RakArea.objects.filter(gudang=g, nama_rak="Z/1").exists())
        self.assertEqual(self.client.get(reverse("detail", args=["rak-area", "tanpa-pemisah"])).status_code, 404)

    def test_add_link_prefills_both_parts_of_a_shelf(self):
        rak = m.RakArea.objects.first()
        r = self.client.get(reverse("detail", args=["rak-area", _pk_url(rak)]))
        self.assertContains(r, f"nama_rak={rak.nama_rak}")
        r = self.client.get(reverse("create", args=["rak-sku"]), {"gudang": rak.gudang_id, "nama_rak": rak.nama_rak})
        self.assertContains(r, f'value="{rak.nama_rak}"')

    def test_protected_delete_is_refused(self):
        inv = m.InventoryList.objects.first()
        for slug, obj in (("gudang", inv.warehouse), ("rak-area", inv.rak)):
            with self.subTest(slug=slug):
                r = self.client.post(reverse("delete", args=[slug, _pk_url(obj)]), follow=True)
                self.assertContains(r, "Tidak bisa dihapus")
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())

    def ubah_inventory(self, inv, **data):
        kolom = ["sku_name", "shelf", "title", "on_hand", "promo_reserved", "stock_alert", "forecasted_daily_sales",
                 "sales_status", "sku_type"]
        return self.client.post(reverse("update", args=["inventory", _pk_url(inv)]), {
            **{k: getattr(inv, k) for k in kolom}, "warehouse": inv.warehouse_id,
            "tertiary_category": inv.tertiary_category_id, **data})

    def test_inventory_validation(self):
        inv = m.InventoryList.objects.first()
        m.InventoryList.objects.filter(pk=inv.pk).update(order_allocated=9)
        self.assertContains(self.ubah_inventory(inv, on_hand=5, promo_reserved=0), "tidak boleh melebihi")
        self.assertContains(self.ubah_inventory(inv, shelf="TIDAK-ADA"), "tidak ada di")

    def test_calculated_columns(self):
        inv = m.InventoryList.objects.first()
        m.InventoryList.objects.filter(pk=inv.pk).update(order_allocated=4)
        # order_allocated is sent too, but only the order flow may change it
        self.ubah_inventory(inv, on_hand=50, promo_reserved=6, forecasted_daily_sales="3", order_allocated=0)
        inv.refresh_from_db()
        self.assertEqual((inv.order_allocated, inv.available_for_warehouse, inv.est_available_days), (4, 40, 13))
        self.ubah_inventory(inv, forecasted_daily_sales="0")
        inv.refresh_from_db()
        self.assertIsNone(inv.est_available_days)
        d = m.OutboundDetailPesanan.objects.first()
        self.assertEqual(d.subtotal_produk, d.jumlah * d.hargasatuan)

    def test_rupiah_only_for_money(self):
        inv = m.InventoryList.objects.get(pk="CBL-C-1M")  # 60 g
        r = self.client.get(reverse("detail", args=["inventory", inv.pk]))
        self.assertContains(r, "<dt>Berat (g)</dt><dd>60\n")
        self.assertContains(self.client.get(reverse("list", args=["detail-pesanan"])), "Rp ")

    def test_image_preview(self):
        link = "https://cdn.example.com/kabel.jpg"
        for slug, kolom in (("inventory", "image_url"), ("produk-pembelian", "tautan_gambar")):
            model = TABLES[slug][0]
            obj = model.objects.first()
            urls = [reverse("list", args=[slug]), reverse("detail", args=[slug, _pk_url(obj)])]
            for url in urls:
                with self.subTest(url=url, link="kosong"):
                    self.assertNotContains(self.client.get(url), "<img")
            model.objects.filter(pk=obj.pk).update(**{kolom: link})
            for url in urls:
                with self.subTest(url=url, link=link):
                    self.assertContains(self.client.get(url), f'<img class="thumb" src="{link}"', count=1)

    def test_search_finds_parent_key(self):
        r = self.client.get(reverse("list", args=["rak-sku"]), {"q": "CBL-C"})
        self.assertContains(r, "1 data")

    def test_pages_show_who_is_logged_in(self):
        r = self.client.get(reverse("dashboard"))
        self.assertContains(r, STAFF["username"])
        self.assertContains(r, reverse("logout"))


class AlurTest(TestCase):
    """Shared helpers: an empty test warehouse with two products, ten units each."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        cls.user = get_user_model().objects.create_user(**STAFF)
        cls.gudang = m.Gudang.objects.create(nama_gudang="Uji", alamat="Uji")
        m.RakArea.objects.create(gudang=cls.gudang, nama_rak="U-1")
        for sku in ("UJI-A", "UJI-B"):
            m.InventoryList.objects.create(
                sku_name=sku, warehouse=cls.gudang, shelf="U-1", title=sku, on_hand=10,
                tertiary_category=m.KategoriTersier.objects.first())
            m.InboundProduct.objects.create(nomor_sku=sku, nama=sku)

    def setUp(self):
        self.client.force_login(self.user)

    def aksi(self, alur, id_, aksi, **data):
        return self.client.post(reverse(f"{alur}-aksi", args=[_kode(id_), aksi]), data, follow=True)


class ProsesPesananTest(AlurTest):
    ID = "INV/2026/UJI"  # Tokopedia invoice numbers have slashes

    def pesanan(self, **barang):
        p = m.OutboundPesanan.objects.create(nomorpesanan=self.ID, namatoko=m.TokoMarketplace.objects.first(),
                                             namapembeli="Uji")
        for x, jumlah in barang.items():
            m.OutboundDetailPesanan.objects.create(
                nomorpesanan=p, skugudang_id=f"UJI-{x}", jumlah=jumlah, hargasatuan=1000,
                productid=m.ProdukMarketplace.objects.first())
        return p

    def stok(self, x="A"):
        i = m.InventoryList.objects.get(pk=f"UJI-{x}")
        return i.on_hand, i.order_allocated

    def status(self):
        return m.OutboundPesanan.objects.get(pk=self.ID).statuspesanan

    def lakukan(self, aksi, **data):
        return self.aksi("proses-pesanan", self.ID, aksi, **data)

    def test_full_flow(self):
        p = self.pesanan(A=3, B=1)
        self.lakukan("proses")
        self.assertEqual((self.status(), self.stok()), ("Diproses", (10, 3)))
        self.lakukan("kemas")
        self.assertEqual((self.status(), self.stok()), ("Dikemas", (10, 3)))
        self.lakukan("kirim", no_paket="PKT-UJI")
        self.assertEqual((self.status(), self.stok(), self.stok("B")), ("Dikirim", (7, 0), (9, 0)))
        riwayat = m.RiwayatStokMarketplace.objects.get(nopaket="PKT-UJI")
        self.assertEqual((riwayat.nama_toko_marketplace_id, riwayat.akun), (p.namatoko_id, STAFF["username"]))
        self.assertEqual(
            list(riwayat.detail.order_by("nomor_sku").values_list("nomor_sku", "stok_awal", "perubahan", "stokbaru")),
            [("UJI-A", 10, -3, 7), ("UJI-B", 10, -1, 9)])
        self.lakukan("selesai")
        self.assertEqual(self.status(), "Selesai")

    def test_too_little_stock_changes_nothing(self):
        self.pesanan(A=3, B=11)
        self.assertContains(self.lakukan("proses"), "Stok tidak cukup")
        self.assertEqual((self.status(), self.stok(), self.stok("B")), ("Baru", (10, 0), (10, 0)))

    def test_promo_reserved_is_not_for_orders(self):
        m.InventoryList.objects.filter(pk="UJI-A").update(promo_reserved=8)
        self.pesanan(A=3)
        self.assertContains(self.lakukan("proses"), "Stok tidak cukup")

    def test_empty_order_is_refused(self):
        self.pesanan()
        self.assertContains(self.lakukan("proses"), "belum punya barang")
        self.assertEqual(self.status(), "Baru")

    def test_cancel_releases_stock(self):
        self.pesanan(A=3)
        self.lakukan("proses")
        self.lakukan("kemas")
        self.lakukan("batalkan")
        self.assertEqual((self.status(), self.stok()), ("Dibatalkan", (10, 0)))

    def test_repeated_or_out_of_order_action_is_refused(self):
        self.pesanan(A=3)
        self.lakukan("kirim", no_paket="X")
        self.assertEqual(self.status(), "Baru")
        self.lakukan("proses")
        self.assertContains(self.lakukan("proses"), "tidak bisa dilakukan")
        with self.assertRaises(services.AksiDitolak):  # past the page's own check, as in a double click
            services.proses(self.ID)
        self.assertEqual(self.stok(), (10, 3))
        self.lakukan("kemas")
        self.lakukan("kirim", no_paket="X")
        self.lakukan("batalkan")
        self.assertEqual((self.status(), self.stok()), ("Dikirim", (7, 0)))

    def test_failed_shipping_leaves_no_history(self):
        self.pesanan(A=3)
        self.lakukan("proses")
        self.lakukan("kemas")
        m.InventoryList.objects.filter(pk="UJI-A").update(order_allocated=0)
        self.assertContains(self.lakukan("kirim", no_paket="PKT-UJI"), "tidak cocok")
        self.assertEqual((self.status(), self.stok()), ("Dikemas", (10, 0)))
        self.assertFalse(m.RiwayatStokMarketplace.objects.filter(nopaket="PKT-UJI").exists())

    def test_opening_an_action_page_changes_nothing(self):
        self.pesanan(A=3)
        url = "proses-pesanan-aksi"
        self.assertEqual(self.client.get(reverse(url, args=[_kode(self.ID), "proses"])).status_code, 200)
        self.assertEqual((self.status(), self.stok()), ("Baru", (10, 0)))
        self.assertEqual(self.client.get(reverse(url, args=[_kode(self.ID), "ngawur"])).status_code, 404)

    def test_list_tabs_and_search(self):
        self.pesanan(A=1)
        for alur in services.ALUR.values():
            for status, _ in alur.model.STATUS:
                self.assertEqual(self.client.get(reverse(alur.slug), {"status": status}).status_code, 200)
        url = reverse("proses-pesanan-aksi", args=[_kode(self.ID), "proses"])
        self.assertContains(self.client.get(reverse("proses-pesanan"), {"q": self.ID}), url)
        self.assertNotContains(self.client.get(reverse("proses-pesanan"), {"status": "Selesai"}), url)

    def ubah_pesanan(self, p, **data):
        self.client.post(reverse("update", args=["pesanan", _pk_url(p)]), {
            "nomorpesanan": p.pk, "namatoko": p.namatoko_id, "waktupesanan": "2026-12-13T10:00",
            "namapembeli": "Uji", "voucher": 0, "totalpesanan": 0, **data})
        p.refresh_from_db()

    def test_table_screens_cannot_set_status(self):
        p = self.pesanan(A=3)
        self.ubah_pesanan(p, namapembeli="Nama Lain", statuspesanan="Selesai")
        self.assertEqual((p.namapembeli, p.statuspesanan), ("Nama Lain", "Baru"))

    def test_table_screens_cannot_change_a_processed_order(self):
        p = self.pesanan(A=3)
        self.lakukan("proses")
        self.ubah_pesanan(p, namapembeli="X")
        self.client.post(reverse("delete", args=["pesanan", _pk_url(p)]))
        self.client.post(reverse("delete", args=["detail-pesanan", _pk_url(p.detail.get())]))
        r = self.client.post(reverse("create", args=["detail-pesanan"]), {
            "nomorpesanan": p.pk, "skugudang": "UJI-B", "jumlah": 1, "hargasatuan": 1,
            "productid": m.ProdukMarketplace.objects.first().pk})
        self.assertContains(r, "berstatus Diproses")
        self.assertEqual((p.namapembeli, p.detail.count()), ("Uji", 1))

    def test_cancelled_order_can_be_deleted(self):
        p = self.pesanan(A=1)
        self.lakukan("batalkan")
        self.client.post(reverse("delete", args=["pesanan", _pk_url(p)]))
        self.assertFalse(m.OutboundPesanan.objects.filter(pk=self.ID).exists())

    def hitung_ulang(self, *args):
        out = StringIO()
        call_command("hitung_ulang_allocated", *args, stdout=out)
        return out.getvalue()

    def test_recalculate_allocated(self):
        self.assertIn("Tidak ada selisih", self.hitung_ulang())  # the seed follows the same rule
        self.pesanan(A=3)
        self.lakukan("proses")
        inv = m.InventoryList.objects.filter(pk="UJI-A")
        inv.update(order_allocated=8)
        self.assertIn("8 -> 3", self.hitung_ulang())
        self.assertEqual(self.stok(), (10, 8))  # only shown
        self.hitung_ulang("--simpan")
        self.assertEqual(self.stok(), (10, 3))
        inv.update(on_hand=2, order_allocated=0)
        with self.assertRaises(CommandError):
            self.hitung_ulang("--simpan")
        self.assertEqual(self.stok(), (2, 0))


class ProsesPembelianTest(AlurTest):
    ID = "PO-UJI"

    def setUp(self):
        super().setUp()
        self.po = m.InboundPembelian.objects.create(nomor_pembelian=self.ID, gudang_tujuan=self.gudang,
                                                    pemasok=m.Pemasok.objects.first())
        self.detail("UJI-A", 20)

    def detail(self, sku, jumlah):
        m.InboundDetailPembelian.objects.create(nomor_pembelian=self.po, nomor_sku_id=sku, jumlah_pembelian=jumlah)

    def stok(self):
        i = m.InventoryList.objects.get(pk="UJI-A")
        return i.on_hand, i.on_the_way

    def status(self):
        self.po.refresh_from_db()
        return self.po.status

    def lakukan(self, aksi, **data):
        return self.aksi("proses-pembelian", self.ID, aksi, **data)

    def test_receive_in_two_parts_with_damage(self):
        riwayat = m.RiwayatStokDetail.objects.count()
        self.lakukan("dikirim", nomor_resi="CN1")
        self.assertEqual((self.status(), self.stok(), self.po.nomor_resi), ("Dikirim", (10, 20), "CN1"))
        self.lakukan("terima", tiba_0=12, diterima_0=10)
        self.assertEqual((self.status(), self.stok()), ("Diterima Sebagian", (20, 8)))
        self.lakukan("terima", tiba_0=8, diterima_0=8)
        self.assertEqual((self.status(), self.stok()), ("Selesai", (28, 0)))
        d = self.po.detail.get()
        self.assertEqual((d.jumlah_penerimaan_pembelian, d.jumlah_diterima), (20, 18))
        self.assertIsNotNone(self.po.waktu_diterima)
        # The ERD ties every history entry to a marketplace shop, so receiving writes none.
        self.assertEqual(m.RiwayatStokDetail.objects.count(), riwayat)

    def test_wrong_quantities_change_nothing(self):
        self.lakukan("dikirim")
        for tiba, diterima in ((21, 20), (5, 6), (0, 0)):
            with self.subTest(tiba=tiba, diterima=diterima):
                self.lakukan("terima", tiba_0=tiba, diterima_0=diterima)
                self.assertEqual((self.status(), self.stok()), ("Dikirim", (10, 20)))
        with self.assertRaises(services.AksiDitolak):  # past the form's own limit
            services.terima(self.ID, jumlah={"UJI-A": (21, 20)})

    def test_unknown_sku_is_refused(self):
        m.InboundProduct.objects.create(nomor_sku="TAK-ADA", nama="x")
        self.detail("TAK-ADA", 5)
        self.assertContains(self.lakukan("dikirim"), "SKU belum ada di Inventory List")
        self.assertEqual((self.status(), self.stok()), ("Dipesan", (10, 0)))

    def test_sku_in_other_warehouse_is_refused(self):
        self.detail("CBL-C-1M", 5)
        self.assertContains(self.lakukan("dikirim"), "bukan Uji")
        self.assertEqual((self.status(), self.stok()), ("Dipesan", (10, 0)))

    def test_cancel(self):
        self.lakukan("dikirim")
        self.lakukan("batalkan")
        self.assertEqual((self.status(), self.stok()), ("Dibatalkan", (10, 0)))

    def test_cannot_cancel_after_goods_arrived(self):
        self.lakukan("dikirim")
        self.lakukan("terima", tiba_0=1, diterima_0=1)
        self.lakukan("batalkan")
        self.assertEqual((self.status(), self.stok()), ("Diterima Sebagian", (11, 19)))

    def test_table_screens_cannot_change_a_shipped_purchase(self):
        self.lakukan("dikirim")
        self.client.post(reverse("delete", args=["pembelian", self.ID]))
        self.client.post(reverse("delete", args=["detail-pembelian", _pk_url(self.po.detail.get())]))
        self.assertEqual((self.status(), self.po.detail.count()), ("Dikirim", 1))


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
