"""Smoke tests for every CRUD screen, the order and purchase flows, the ERD and the login wall.

Run:  python manage.py test
"""
import re
import threading
from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import skipUnless
from urllib.parse import quote

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from . import denah
from . import models as m
from . import services
from .middleware import GRUP_HANYA_BACA, HALAMAN_UBAH
from .registry import TABLES, UTAMA
from .views import _kode, _pk_url

# Test-only account; real accounts are created by hand, never in code.
STAFF = {"username": "staf-uji", "password": "uji-Sandi-123"}


def buka_kunci():
    """Processed orders and purchases lock their rows; put them all back to the first status."""
    m.OutboundPesanan.objects.update(statuspesanan="Baru")
    m.InboundPembelian.objects.update(status_pembelian="Dipesan")


def panel_urls():
    """Every panel page: the dashboard, both flows, the reports, and each table's list/create/detail/update/delete."""
    yield reverse("dashboard")
    yield reverse("saran-pembelian")
    yield reverse("kartu-stok")
    yield reverse("denah-gudang")
    yield reverse("denah-gudang") + "?rute=1&metrik=laku"
    yield reverse("kartu-stok-sku", args=[_pk_url(m.InventoryList.objects.first())])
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
        self.assertEqual(len(self.tabel), 15)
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
        self.assertEqual(ada, self.relasi)

    def test_no_calculated_columns(self):
        """The ERD has no calculated columns: they are Python properties, not database columns."""
        for model in (m.InventoryList, m.OutboundDetailPesanan, m.RiwayatStokDetail):
            for nama in model.TURUNAN:
                with self.assertRaises(Exception):
                    model._meta.get_field(nama)

    @skipUnless(connection.vendor == "postgresql", "SQLite has no composite foreign keys here")
    def test_postgres_constraints(self):
        with connection.cursor() as c:
            c.execute("SELECT conrelid::regclass::text FROM pg_constraint WHERE conname LIKE '%_rak_fk'")
            self.assertEqual({r[0] for r in c.fetchall()}, {"inventory_list"})
            c.execute("SELECT conrelid::regclass::text FROM pg_constraint WHERE conname LIKE '%_peristiwa_fk'")
            self.assertEqual({r[0] for r in c.fetchall()}, {"riwayat_stok_detail"})
            c.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity"
                      " AND tablename <> 'django_migrations'")
            self.assertEqual(c.fetchone()[0], 0)
            c.execute("SELECT count(*) FROM pg_class WHERE relname IN ('v_saran_pembelian', 'v_kartu_stok')"
                      " AND 'security_invoker=true' = ANY(reloptions)")
            self.assertEqual(c.fetchone()[0], 2)
            c.execute("SELECT count(*) FROM information_schema.role_table_grants"
                      " WHERE table_name IN ('v_saran_pembelian', 'v_kartu_stok')"
                      " AND grantee IN ('anon', 'authenticated')")  # these roles only exist on Supabase
            self.assertEqual(c.fetchone()[0], 0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            m.RiwayatStokDetail.objects.create(nodaftar="TIDAK-ADA", jenis="Penjualan",
                                               nomor_sku=m.InventoryList.objects.first(), stok_awal=1, perubahan=1)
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

    def test_add_link_prefills_both_parts_of_a_key(self):
        peristiwa = m.PeristiwaStok.objects.first()
        r = self.client.get(reverse("detail", args=["peristiwa-stok", _pk_url(peristiwa)]))
        self.assertContains(r, f"nodaftar={peristiwa.nodaftar_id}")
        self.assertContains(r, f"jenis={peristiwa.jenis}")
        r = self.client.get(reverse("create", args=["riwayat-detail"]),
                            {"nodaftar": peristiwa.nodaftar_id, "jenis": peristiwa.jenis})
        self.assertContains(r, f'value="{peristiwa.nodaftar_id}"')
        self.assertContains(r, f'value="{peristiwa.jenis}"')

    def test_protected_delete_is_refused(self):
        inv = m.InventoryList.objects.first()
        for slug, obj in (("gudang", m.Gudang.objects.get(pk=inv.warehouse)), ("rak-area", inv.rak)):
            with self.subTest(slug=slug):
                r = self.client.post(reverse("delete", args=[slug, _pk_url(obj)]), follow=True)
                self.assertContains(r, "Tidak bisa dihapus")
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())

    def ubah_inventory(self, inv, **data):
        kolom = ["sku_name", "shelf", "title", "on_hand", "promo_reserved", "stock_alert", "forecasted_daily_sales",
                 "sales_status", "sku_type", "image_url", "weight_g", "length_cm", "width_cm", "height_cm"]
        return self.client.post(reverse("update", args=["inventory", _pk_url(inv)]), {
            **{k: getattr(inv, k) for k in kolom}, "warehouse": inv.warehouse,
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
        self.assertContains(self.client.get(reverse("list", args=["detail-pesanan"])), "Subtotal Produk")
        self.assertContains(self.client.get(reverse("detail", args=["inventory", inv.pk])), "<dt>Available</dt>")
        self.assertContains(self.client.get(reverse("list", args=["riwayat-detail"])), "Stok Baru")

    def test_rupiah_only_for_money(self):
        inv = m.InventoryList.objects.get(pk="5RHR1TSV")  # 60 g
        r = self.client.get(reverse("detail", args=["inventory", inv.pk]))
        self.assertContains(r, "<dt>Berat (g)</dt><dd>60\n")
        self.assertContains(self.client.get(reverse("list", args=["detail-pesanan"])), "Rp ")

    def test_image_preview(self):
        link = "https://cdn.example.com/kabel.jpg"
        m.InventoryList.objects.update(image_url="")
        for slug, kolom in (("inventory", "image_url"),):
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
        r = self.client.get(reverse("list", args=["detail-pembelian"]), {"q": "POKDN0027965"})
        self.assertContains(r, "1 data")
        r = self.client.get(reverse("list", args=["pesanan"]), {"q": "TK01"})  # the shop's ID Toko
        self.assertContains(r, "2 data")

    def test_dashboard_shows_essential_tables_first(self):
        r = self.client.get(reverse("dashboard"))
        utama = [s for s, *_ in r.context["counts_utama"]]
        lain = [s for s, *_ in r.context["counts_lain"]]
        self.assertEqual(set(utama), set(UTAMA))
        self.assertEqual(set(utama) | set(lain), set(TABLES))
        self.assertContains(r, "Tampilkan semua tabel")
        # Every table is still reachable from the dashboard.
        for slug in TABLES:
            self.assertContains(r, f'href="{reverse("list", args=[slug])}"')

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

    def setUp(self):
        self.client.force_login(self.user)

    def aksi(self, alur, id_, aksi, **data):
        return self.client.post(reverse(f"{alur}-aksi", args=[_kode(id_), aksi]), data, follow=True)


class DashboardTest(AlurTest):
    """Pipeline, Perlu tindakan, low stock and filters of the dashboard."""

    def pesanan(self, id_, status="Baru", hari_lalu=0, sku="UJI-A", toko=None):
        p = m.OutboundPesanan.objects.create(
            nomorpesanan=id_, toko=toko or m.TokoMarketplace.objects.first(), namapembeli="Uji",
            statuspesanan=status, waktupesanan=timezone.now() - timedelta(days=hari_lalu))
        m.OutboundDetailPesanan.objects.create(nomorpesanan=p, skugudang_id=sku, jumlah=1, hargasatuan=1,
                                               productid=m.ProdukMarketplace.objects.first())

    def buka(self, **q):
        return self.client.get(reverse("dashboard"), q)

    def test_pipeline_links_every_status_in_flow_order(self):
        self.pesanan("D1", "Diproses")
        r = self.buka()
        self.assertEqual([s for s, *_ in r.context["pipeline"]], [s for s, _ in m.OutboundPesanan.STATUS])
        for s, _ in m.OutboundPesanan.STATUS:
            self.assertContains(r, f'href="{reverse("proses-pesanan")}?status={quote(s)}"'.replace("%20", "+"))
        self.assertContains(r, "Lihat denah")
        self.assertNotContains(r, "↗")

    def test_perlu_tindakan_lines(self):
        self.pesanan("D1", "Baru", hari_lalu=3)
        self.pesanan("D2", "Baru")
        self.pesanan("D3", "Diproses")
        t = services.perlu_tindakan(gudang="Uji")
        self.assertEqual(t[0].teks, "2 pesanan Baru menunggu diproses, tertua 3 hari")
        self.assertEqual(t[1].teks, "1 pesanan Diproses belum dikemas, tertua hari ini")
        self.pesanan("D4", "Menunggu Pickup")
        m.InventoryList.objects.filter(pk="UJI-A").update(stock_alert=25)  # a third line: SKU perlu dibeli
        t = services.perlu_tindakan(gudang="Uji")
        self.assertEqual(len(t), 3)  # capped: Menunggu Pickup gives way to the more urgent lines
        self.assertNotIn("Menunggu Pickup", [x.tujuan for x in t])
        self.assertContains(self.buka(), "tertua 3 hari")

    def test_nothing_to_do(self):
        m.OutboundPesanan.objects.all().delete()
        m.InventoryList.objects.update(stock_alert=0)
        self.assertEqual(services.perlu_tindakan(), [])
        self.assertContains(self.buka(), "Semua beres.")

    def test_low_stock_uses_saran_pembelian_not_stock_alert_zero(self):
        # Stock Alert 0 and nothing available, but no sales: Saran Pembelian lists nothing.
        m.InventoryList.objects.filter(pk="UJI-B").update(on_hand=0)
        self.assertFalse(services.saran_pembelian().filter(pk="UJI-B").exists())
        self.assertNotContains(self.buka(), "UJI-B")
        # A real alert shows up with its reason, the buy link and the history link.
        m.InventoryList.objects.filter(pk="UJI-A").update(stock_alert=25)
        r = self.buka()
        self.assertContains(r, "Tersisa 10, batas minimum 25")
        self.assertContains(r, reverse("kartu-stok-sku", args=["UJI-A"]))
        self.assertContains(r, "gudang_tujuan=Uji")
        self.assertEqual([x["s"].sku for x in self.buka(gudang="Uji").context["stok_menipis"]], ["UJI-A"])
        self.assertContains(r, "Perlu tindakan")
        self.assertTrue(any(t.tujuan == "saran" for t in services.perlu_tindakan(gudang="Uji")))

    def test_out_of_stock_reason(self):
        m.InventoryList.objects.filter(pk="UJI-A").update(on_hand=0, stock_alert=5)
        r = self.buka()
        self.assertEqual(r.context["stok_menipis"][0]["s"].alasan, "Habis")
        self.assertContains(r, 'class="qty-low"')

    def test_filters(self):
        toko = list(m.TokoMarketplace.objects.order_by("pk")[:2])
        self.pesanan("F1", "Baru", toko=toko[0])
        self.pesanan("F2", "Baru", toko=toko[1])
        self.assertEqual(dict(services.pipeline_pesanan(toko=toko[0].pk))["Baru"], 1)
        self.assertEqual(dict(services.pipeline_pesanan(gudang="Uji"))["Baru"], 2)
        self.assertEqual(dict(services.pipeline_pesanan(gudang=self.gudang.pk, toko="tidak ada"))["Baru"], 0)
        r = self.buka(toko=toko[0].pk)
        ids = [o.id for _, o in r.context["pesanan_terbaru"]]  # F1 and the seeded orders of the same shop
        self.assertEqual(ids[0], "F1")
        self.assertNotIn("F2", ids)
        # An unknown value is ignored instead of hiding everything.
        self.assertEqual(self.buka(gudang="Tidak ada").context["gudang"], "")
        m.InventoryList.objects.filter(pk="UJI-A").update(stock_alert=25)
        self.assertEqual(len(self.buka(gudang="Uji").context["stok_menipis"]), 1)
        self.assertEqual(self.buka(gudang=m.Gudang.objects.exclude(pk="Uji").first().pk).context["stok_menipis"], [])

    def test_order_number_with_slash(self):
        self.pesanan("INV/2026/DASH", "Baru")
        r = self.buka()
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse("detail", args=["pesanan", _kode("INV/2026/DASH")]))

    def test_recent_orders_columns(self):
        self.pesanan("R1", "Selesai")
        r = self.buka()
        self.assertContains(r, 'data-status="Selesai"')
        self.assertContains(r, "Hari ini")
        self.assertContains(r, "Lihat semua pesanan")

    def test_proses_list_lands_on_first_tab_with_work(self):
        self.pesanan("L1", "Diproses")
        r = self.client.get(reverse("proses-pesanan"))
        self.assertEqual(r.context["status"], "Diproses")
        self.assertEqual(self.client.get(reverse("proses-pesanan"), {"status": "Baru"}).context["status"], "Baru")
        # No work anywhere: the first tab.
        m.OutboundPesanan.objects.all().delete()
        self.assertEqual(self.client.get(reverse("proses-pesanan")).context["status"], "Baru")
        self.pesanan("L2", "Selesai")  # finished orders are not work
        self.assertEqual(self.client.get(reverse("proses-pesanan")).context["status"], "Baru")
        # Purchases work the same way.
        m.InboundDetailPembelian.objects.all().delete()
        m.InboundPembelian.objects.all().delete()
        self.assertEqual(self.client.get(reverse("proses-pembelian")).context["status"], "Dipesan")
        m.InboundPembelian.objects.create(nomor_pembelian="PX", gudang_tujuan=self.gudang,
                                          pemasok=m.Pemasok.objects.get_or_create(pemasok="P1")[0],
                                          status_pembelian="Dikirim")
        self.assertEqual(self.client.get(reverse("proses-pembelian")).context["status"], "Dikirim")


class ProsesPesananTest(AlurTest):
    ID = "INV/2026/UJI"  # Tokopedia invoice numbers have slashes

    def pesanan(self, **barang):
        p = m.OutboundPesanan.objects.create(nomorpesanan=self.ID, toko=m.TokoMarketplace.objects.first(),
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
        self.assertEqual((self.status(), self.stok()), ("Menunggu Pickup", (10, 3)))
        self.lakukan("kirim", no_paket="PKT-UJI")
        self.assertEqual((self.status(), self.stok(), self.stok("B")), ("Sudah Dikirim", (7, 0), (9, 0)))
        riwayat = m.RiwayatStokMarketplace.objects.get(nopaket="PKT-UJI")
        peristiwa = riwayat.peristiwa.get()
        self.assertEqual((riwayat.toko_id, peristiwa.jenis, peristiwa.akun),
                         (p.toko_id, "Penjualan", STAFF["username"]))
        self.assertEqual(
            [(d.nomor_sku_id, d.stok_awal, d.perubahan, d.stokbaru) for d in peristiwa.detail.order_by("nomor_sku")],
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
        self.assertEqual((self.status(), self.stok()), ("Sudah Dikirim", (7, 0)))

    def test_failed_shipping_leaves_no_history(self):
        self.pesanan(A=3)
        self.lakukan("proses")
        self.lakukan("kemas")
        m.InventoryList.objects.filter(pk="UJI-A").update(order_allocated=0)
        self.assertContains(self.lakukan("kirim", no_paket="PKT-UJI"), "tidak cocok")
        self.assertEqual((self.status(), self.stok()), ("Menunggu Pickup", (10, 0)))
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
            "nomorpesanan": p.pk, "toko": p.toko_id, "waktupesanan": "2026-12-13T10:00",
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
        self.hitung_ulang("--simpan")  # the team's data doesn't follow the rule everywhere
        self.assertIn("Tidak ada selisih", self.hitung_ulang())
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


class ProsesBanyakTest(AlurTest):
    def pesanan(self, id_, jumlah, umur):
        p = m.OutboundPesanan.objects.create(
            nomorpesanan=id_, toko=m.TokoMarketplace.objects.first(), namapembeli="Uji",
            waktupesanan=timezone.now() - timedelta(hours=umur))
        m.OutboundDetailPesanan.objects.create(nomorpesanan=p, skugudang_id="UJI-A", jumlah=jumlah, hargasatuan=1,
                                               productid=m.ProdukMarketplace.objects.first())

    def kirim(self, *id_):
        return self.client.post(reverse("proses-banyak"), {"pilih": id_}, follow=True)

    def status(self, id_):
        return m.OutboundPesanan.objects.get(pk=id_).statuspesanan

    def test_refused_order_does_not_stop_the_rest(self):
        self.pesanan("A-BARU", 4, umur=1)
        self.pesanan("B/TERLAMA", 6, umur=3)
        self.pesanan("C-TERLALU-BANYAK", 11, umur=2)
        r = self.kirim("A-BARU", "B/TERLAMA", "C-TERLALU-BANYAK")
        self.assertEqual([self.status(x) for x in ("A-BARU", "B/TERLAMA", "C-TERLALU-BANYAK")],
                         ["Diproses", "Diproses", "Baru"])
        self.assertContains(r, "2 pesanan sekarang berstatus Diproses")
        self.assertContains(r, "C-TERLALU-BANYAK: Stok tidak cukup")
        self.assertEqual(m.InventoryList.objects.get(pk="UJI-A").order_allocated, 10)

    def test_the_older_order_gets_the_last_stock(self):
        self.pesanan("A-BARU", 10, umur=1)
        self.pesanan("B-LAMA", 10, umur=3)
        self.kirim("A-BARU", "B-LAMA")
        self.assertEqual((self.status("A-BARU"), self.status("B-LAMA")), ("Baru", "Diproses"))

    def test_processed_order_and_empty_choice(self):
        self.pesanan("A", 2, umur=1)
        self.kirim("A")
        self.assertContains(self.kirim("A"), "tidak bisa dilakukan")
        self.assertEqual(m.InventoryList.objects.get(pk="UJI-A").order_allocated, 2)
        self.assertContains(self.kirim(), "Pilih minimal satu pesanan")
        self.assertEqual(self.client.get(reverse("proses-banyak")).status_code, 405)

    def test_checkboxes_only_on_baru(self):
        self.pesanan("A", 2, umur=1)
        url = reverse("proses-pesanan")
        self.assertContains(self.client.get(url, {"status": "Baru"}), 'name="pilih" value="A"')
        self.assertNotContains(self.client.get(url, {"status": "Diproses"}), 'name="pilih"')


class SaranPembelianTest(AlurTest):
    """UJI-A has 10 available. Selling 30 in 30 days is one a day."""

    def jual(self, jumlah, hari_lalu=1, status="Selesai"):
        p = m.OutboundPesanan.objects.create(
            nomorpesanan=f"S{m.OutboundPesanan.objects.count()}", toko=m.TokoMarketplace.objects.first(),
            namapembeli="Uji", statuspesanan=status, waktupesanan=timezone.now() - timedelta(days=hari_lalu))
        m.OutboundDetailPesanan.objects.create(nomorpesanan=p, skugudang_id="UJI-A", jumlah=jumlah, hargasatuan=1,
                                               productid=m.ProdukMarketplace.objects.first())

    def beli(self, jumlah, status="Dipesan", pemasok="P1", hari_lalu=1, gudang=None):
        po = m.InboundPembelian.objects.create(
            nomor_pembelian=f"PO{m.InboundPembelian.objects.count()}", gudang_tujuan=gudang or self.gudang,
            pemasok=m.Pemasok.objects.get_or_create(pemasok=pemasok)[0], status_pembelian=status,
            waktu_dibuat=timezone.now() - timedelta(days=hari_lalu))
        m.InboundDetailPembelian.objects.create(nomor_pembelian=po, nomor_sku_id="UJI-A", jumlah_pembelian=jumlah)

    def saran(self):
        return m.SaranPembelian.objects.get(pk="UJI-A")

    def stok(self, **kw):
        m.InventoryList.objects.filter(pk="UJI-A").update(**kw)

    def test_amount(self):
        self.jual(30)
        s = self.saran()
        self.assertEqual((s.terjual, s.posisi, s.titik_pesan, s.target, s.saran), (30, 10, 14, 44, 34))
        self.assertContains(self.client.get(reverse("saran-pembelian")), "UJI-A")

    def test_rounds_up(self):
        self.jual(1)
        self.stok(on_hand=0)
        self.assertEqual((self.saran().titik_pesan, self.saran().saran), (1, 2))

    def test_enough_stock_gives_zero(self):
        self.jual(30)
        self.stok(on_hand=15)
        self.assertEqual(self.saran().saran, 0)
        self.assertNotContains(self.client.get(reverse("saran-pembelian")), "UJI-A")

    def test_old_and_cancelled_sales_do_not_count(self):
        self.jual(30, hari_lalu=31)
        self.jual(30, status="Dibatalkan")
        self.assertEqual((self.saran().terjual, self.saran().saran), (0, 0))

    def test_goods_already_bought_count(self):
        self.jual(30)
        self.beli(3)
        self.beli(50, status="Dibatalkan")
        self.beli(50, gudang=m.Gudang.objects.exclude(pk="Uji").first())
        self.stok(on_the_way=1)
        s = self.saran()
        self.assertEqual((s.dipesan, s.posisi, s.saran), (3, 14, 30))
        self.beli(1)
        self.assertEqual(self.saran().saran, 0)

    def test_waiting_orders_use_up_stock(self):
        self.jual(12, status="Baru")
        self.assertEqual((self.saran().menunggu, self.saran().posisi), (12, -2))

    def test_stock_alert_without_sales(self):
        self.stok(stock_alert=25)
        self.assertEqual(self.saran().saran, 15)

    def test_unsold_sku_is_left_out(self):
        self.stok(stock_alert=25, sales_status="Tidak Dijual")
        self.assertFalse(m.SaranPembelian.objects.filter(pk="UJI-A").exists())

    def test_latest_supplier(self):
        self.assertIsNone(self.saran().pemasok)
        self.beli(1, pemasok="Lama", hari_lalu=9)
        self.beli(1, pemasok="Baru", hari_lalu=5)
        self.beli(1, pemasok="Batal", hari_lalu=1, status="Dibatalkan")
        self.assertEqual(self.saran().pemasok, "Baru")


class KartuStokTest(AlurTest):
    def catat(self, nodaftar, awal, perubahan, hari_lalu):
        h = m.RiwayatStokMarketplace.objects.create(nodaftar=nodaftar, toko=m.TokoMarketplace.objects.first())
        m.PeristiwaStok.objects.create(nodaftar=h, jenis="Penjualan", akun="uji")
        m.RiwayatStokDetail.objects.create(nodaftar=nodaftar, jenis="Penjualan", nomor_sku_id="UJI-A", stok_awal=awal,
                                           perubahan=perubahan, waktu=timezone.now() - timedelta(days=hari_lalu))

    def test_gap_between_lines_and_after_the_last(self):
        self.catat("Z", 20, -5, 3)  # time decides the order, not No. Daftar
        self.catat("M", 15, -5, 2)
        self.catat("A", 17, -3, 1)  # 10 -> 17
        self.assertEqual(list(m.KartuStok.objects.filter(nomor_sku="UJI-A").order_by("urutan")
                              .values_list("nodaftar", "stok_sebelumnya", "selisih")),
                         [("A", 10, 7), ("M", 15, 0), ("Z", None, 0)])
        kartu, _ = services.kartu_stok("UJI-A")
        self.assertEqual((kartu.entri, kartu.celah, kartu.belum_tercatat), (3, 1, -4))  # 14 -> On Hand 10
        r = self.client.get(reverse("kartu-stok-sku", args=["UJI-A"]))
        self.assertContains(r, "Selisih +7")
        self.assertContains(r, "Selisih -4")

    def test_sku_without_history(self):
        kartu, baris = services.kartu_stok("UJI-B")
        self.assertEqual((kartu.entri, kartu.celah, kartu.belum_tercatat, len(baris)), (0, 0, 0, 0))
        self.assertEqual(self.client.get(reverse("kartu-stok-sku", args=["TIDAK-ADA"])).status_code, 404)

    def test_purchase_without_shop(self):
        r = self.client.get(reverse("kartu-stok-sku", args=["HalluxKain"]))
        self.assertContains(r, "POKDN0027978")
        self.assertNotContains(r, "None")

    def test_list_search(self):
        r = self.client.get(reverse("kartu-stok"), {"q": "uji-a"})
        self.assertContains(r, "UJI-A")
        self.assertNotContains(r, "UJI-B")


class DenahTest(AlurTest):
    def test_shelf_names(self):
        self.assertEqual(denah.baca_nama("24d-1-E1-3-2"), denah.Posisi("24D", 1, "E", 1, 3, 2))
        for nama in ("D-01", "U-1", "24D-1-E1-3"):
            self.assertIsNone(denah.baca_nama(nama))

    def test_walking_order_snakes_through_the_aisles(self):
        acak = ["X-9", "24D-2-E1-1-1", "24D-1-E2-1-1", "24D-1-E1-2-1", "24D-2-E2-1-1", "24D-1-E1-1-1"]
        self.assertEqual(denah.urutan_jalan(acak),
                         ["24D-1-E1-1-1", "24D-1-E1-2-1", "24D-1-E2-1-1",   # aisle 1, forwards
                          "24D-2-E2-1-1", "24D-2-E1-1-1",                   # aisle 2, backwards
                          "X-9"])                                           # unknown format last

    def susun(self):
        for nama in ("24D-1-E1-1-1", "24D-1-E2-3-1"):
            m.RakArea.objects.create(gudang=self.gudang, nama_rak=nama)
        m.InventoryList.objects.filter(pk="UJI-A").update(shelf="24D-1-E2-3-1", stock_alert=20)
        toko, produk = m.TokoMarketplace.objects.first(), m.ProdukMarketplace.objects.first()
        for id_, status, barang in (("P-1", "Diproses", {"A": 2, "B": 1}), ("P-2", "Diproses", {"A": 1}),
                                    ("P-3", "Baru", {"B": 5})):
            p = m.OutboundPesanan.objects.create(nomorpesanan=id_, toko=toko, namapembeli="Uji",
                                                 statuspesanan=status)
            for x, n in barang.items():
                m.OutboundDetailPesanan.objects.create(nomorpesanan=p, skugudang_id=f"UJI-{x}", jumlah=n,
                                                       hargasatuan=1000, productid=produk)

    def test_layout_status_and_route(self):
        self.susun()
        d = denah.denah("Uji", rute=True)
        [lorong] = d.lorong
        self.assertEqual([b.label for b in lorong.bay], ["E1", "E2"])
        self.assertEqual([t for t, _ in lorong.bay[0].baris], [3, 2, 1])  # every bay as tall as the aisle
        sel = {s.nama: s for s in d.sel}
        self.assertEqual(sel["24D-1-E2-3-1"].status, "menipis")  # 10 available, alert 20
        self.assertEqual(sel["24D-1-E1-1-1"].status, "kosong")
        self.assertEqual(sel["U-1"].status, "aman")
        self.assertEqual(sel["24D-1-E2-3-1"].laku, 3)          # P-1 and P-2
        self.assertEqual([s.nama for s in d.lain], ["U-1"])
        # Baru orders aren't picked yet; known positions first, the unknown format last.
        self.assertEqual([(s.rak, s.unit) for s in d.rute], [("24D-1-E2-3-1", 3), ("U-1", 1)])
        self.assertEqual(d.rute[0].barang[0]["pesanan"], ["P-1", "P-2"])
        self.assertEqual((sel["24D-1-E2-3-1"].stop, sel["U-1"].stop), (1, 2))
        self.assertEqual(denah.ringkas_rute(d), {"rak": 2, "unit": 4, "pesanan": 2, "sku": 2})

        satu = denah.denah("Uji", pesanan="P-3")
        self.assertEqual([(s.rak, s.unit) for s in satu.rute], [("U-1", 5)])

    def test_history_frames(self):
        for nodaftar, awal, ubah, hari in (("Z", 20, -5, 3), ("M", 15, -5, 2), ("A", 17, -3, 1)):
            h = m.RiwayatStokMarketplace.objects.create(nodaftar=nodaftar, toko=m.TokoMarketplace.objects.first())
            m.PeristiwaStok.objects.create(nodaftar=h, jenis="Penjualan", akun="uji")
            m.RiwayatStokDetail.objects.create(nodaftar=nodaftar, jenis="Penjualan", nomor_sku_id="UJI-A",
                                               stok_awal=awal, perubahan=ubah,
                                               waktu=timezone.now() - timedelta(days=hari))
        r = denah.riwayat("Uji")
        self.assertEqual({k: v["awal"] for k, v in r["sku"].items()}, {"UJI-A": 20, "UJI-B": 10})  # B: no history
        self.assertEqual([f["keterangan"].split(" · ")[-1] for f in r["frame"][1:-1]], ["No. Z", "No. M", "No. A"])
        # 10 -> 17 before A happened without a line of its own: the same gap Kartu Stok shows.
        self.assertEqual(r["frame"][3]["ubah"], [{"sku": "UJI-A", "n": -3, "baru": 14, "selisih": 7}])
        self.assertEqual(r["frame"][-1]["ubah"], [{"sku": "UJI-A", "n": -4, "baru": 10, "selisih": 0}])  # On Hand 10

    def test_page(self):
        self.susun()
        r = self.client.get(reverse("denah-gudang"), {"gudang": "Uji", "rute": "1"})
        self.assertContains(r, "Daftar ambil")
        self.assertContains(r, 'data-rak="24D-1-E2-3-1" data-status="menipis"')
        self.assertContains(r, "P-2")
        self.assertNotContains(r, "P-3")
        r = self.client.get(reverse("denah-gudang"), {"gudang": "Tidak ada", "metrik": "salah"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="metrik-status"')
        r = self.client.get(reverse("proses-pesanan"), {"status": "Diproses"})
        self.assertContains(r, "Rute ambil barang di denah")


class DenahTest(AlurTest):
    def test_shelf_names(self):
        self.assertEqual(denah.baca_nama("24d-1-E1-3-2"), denah.Posisi("24D", 1, "E", 1, 3, 2))
        for nama in ("D-01", "U-1", "24D-1-E1-3"):
            self.assertIsNone(denah.baca_nama(nama))

    def test_walking_order_snakes_through_the_aisles(self):
        acak = ["X-9", "24D-2-E1-1-1", "24D-1-E2-1-1", "24D-1-E1-2-1", "24D-2-E2-1-1", "24D-1-E1-1-1"]
        self.assertEqual(denah.urutan_jalan(acak),
                         ["24D-1-E1-1-1", "24D-1-E1-2-1", "24D-1-E2-1-1",   # aisle 1, forwards
                          "24D-2-E2-1-1", "24D-2-E1-1-1",                   # aisle 2, backwards
                          "X-9"])                                           # unknown format last

    def susun(self):
        for nama in ("24D-1-E1-1-1", "24D-1-E2-3-1"):
            m.RakArea.objects.create(gudang=self.gudang, nama_rak=nama)
        m.InventoryList.objects.filter(pk="UJI-A").update(shelf="24D-1-E2-3-1", stock_alert=20)
        toko, produk = m.TokoMarketplace.objects.first(), m.ProdukMarketplace.objects.first()
        for id_, status, barang in (("P-1", "Diproses", {"A": 2, "B": 1}), ("P-2", "Diproses", {"A": 1}),
                                    ("P-3", "Baru", {"B": 5})):
            p = m.OutboundPesanan.objects.create(nomorpesanan=id_, toko=toko, namapembeli="Uji",
                                                 statuspesanan=status)
            for x, n in barang.items():
                m.OutboundDetailPesanan.objects.create(nomorpesanan=p, skugudang_id=f"UJI-{x}", jumlah=n,
                                                       hargasatuan=1000, productid=produk)

    def test_layout_status_and_route(self):
        self.susun()
        d = denah.denah("Uji", rute=True)
        [lorong] = d.lorong
        self.assertEqual([b.label for b in lorong.bay], ["E1", "E2"])
        self.assertEqual([t for t, _ in lorong.bay[0].baris], [3, 2, 1])  # every bay as tall as the aisle
        sel = {s.nama: s for s in d.sel}
        self.assertEqual(sel["24D-1-E2-3-1"].status, "menipis")  # 10 available, alert 20
        self.assertEqual(sel["24D-1-E1-1-1"].status, "kosong")
        self.assertEqual(sel["U-1"].status, "aman")
        self.assertEqual(sel["24D-1-E2-3-1"].laku, 3)          # P-1 and P-2
        self.assertEqual([s.nama for s in d.lain], ["U-1"])
        # Baru orders aren't picked yet; known positions first, the unknown format last.
        self.assertEqual([(s.rak, s.unit) for s in d.rute], [("24D-1-E2-3-1", 3), ("U-1", 1)])
        self.assertEqual(d.rute[0].barang[0]["pesanan"], ["P-1", "P-2"])
        self.assertEqual((sel["24D-1-E2-3-1"].stop, sel["U-1"].stop), (1, 2))
        self.assertEqual(denah.ringkas_rute(d), {"rak": 2, "unit": 4, "pesanan": 2, "sku": 2})

        satu = denah.denah("Uji", pesanan="P-3")
        self.assertEqual([(s.rak, s.unit) for s in satu.rute], [("U-1", 5)])

    def test_history_frames(self):
        for nodaftar, awal, ubah, hari in (("Z", 20, -5, 3), ("M", 15, -5, 2), ("A", 17, -3, 1)):
            h = m.RiwayatStokMarketplace.objects.create(nodaftar=nodaftar, toko=m.TokoMarketplace.objects.first())
            m.PeristiwaStok.objects.create(nodaftar=h, jenis="Penjualan", akun="uji")
            m.RiwayatStokDetail.objects.create(nodaftar=nodaftar, jenis="Penjualan", nomor_sku_id="UJI-A",
                                               stok_awal=awal, perubahan=ubah,
                                               waktu=timezone.now() - timedelta(days=hari))
        r = denah.riwayat("Uji")
        self.assertEqual({k: v["awal"] for k, v in r["sku"].items()}, {"UJI-A": 20, "UJI-B": 10})  # B: no history
        self.assertEqual([f["keterangan"].split(" · ")[-1] for f in r["frame"][1:-1]], ["No. Z", "No. M", "No. A"])
        # 10 -> 17 before A happened without a line of its own: the same gap Kartu Stok shows.
        self.assertEqual(r["frame"][3]["ubah"], [{"sku": "UJI-A", "n": -3, "baru": 14, "selisih": 7}])
        self.assertEqual(r["frame"][-1]["ubah"], [{"sku": "UJI-A", "n": -4, "baru": 10, "selisih": 0}])  # On Hand 10

    def test_page(self):
        self.susun()
        r = self.client.get(reverse("denah-gudang"), {"gudang": "Uji", "rute": "1"})
        self.assertContains(r, "Daftar ambil")
        self.assertContains(r, 'data-rak="24D-1-E2-3-1" data-status="menipis"')
        self.assertContains(r, "P-2")
        self.assertNotContains(r, "P-3")
        r = self.client.get(reverse("denah-gudang"), {"gudang": "Tidak ada", "metrik": "salah"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="metrik-status"')
        r = self.client.get(reverse("proses-pesanan"), {"status": "Diproses"})
        self.assertContains(r, "Rute ambil barang di denah")


class SeedTest(TestCase):
    """The tables hold what insertgroup4.sql says."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())

    def test_row_counts(self):
        self.assertEqual([model.objects.count() for model in (
            m.Gudang, m.RakArea, m.KategoriSekunder, m.KategoriTersier, m.InventoryList, m.TokoMarketplace,
            m.Pemasok, m.InboundPembelian, m.InboundDetailPembelian, m.ProdukMarketplace,
            m.OutboundPesanan, m.OutboundDetailPesanan, m.RiwayatStokMarketplace, m.PeristiwaStok,
            m.RiwayatStokDetail)], [5, 7, 5, 8, 11, 5, 5, 5, 6, 7, 5, 8, 9, 9, 13])

    def test_values_are_kept_as_written(self):
        i = m.InventoryList.objects.get(pk="maskDuckbillHitam")
        self.assertEqual((i.on_hand, i.order_allocated, i.available_for_warehouse, i.est_available_days,
                          i.sales_status, i.note), (810, 1, 809, 711, "Active", None))
        self.assertIsNone(m.InventoryList.objects.get(pk="HalluxKain").est_available_days)
        d = m.InboundDetailPembelian.objects.get(nomor_pembelian="POKDN0027992", nomor_sku="maskDuckbill")
        self.assertEqual((d.jumlah_pembelian, d.jumlah_diterima, d.jumlah_penerimaan_pembelian), (2, 3, 600))
        beli = m.RiwayatStokMarketplace.objects.get(pk="POKDN0027992")
        self.assertEqual((beli.toko, beli.nopaket), (None, None))
        self.assertEqual(m.PeristiwaStok.objects.get(pk=("POKDN0027992", "Pembelian")).jenis, "Pembelian")
        self.assertEqual(m.RiwayatStokDetail.objects.get(
            nodaftar="POKDN0027992", jenis="Pembelian", nomor_sku="maskDuckbill").stokbaru, 743)
        self.assertEqual(m.TokoMarketplace.objects.get(pk="TK02").nama_toko, "Uenake")
        waktu = m.OutboundPesanan.objects.order_by("-waktupesanan").first().waktupesanan
        self.assertEqual(timezone.localtime(waktu).isoformat(), "2026-12-18T16:24:00+07:00")
        self.assertEqual(m.RakArea.objects.get(nama_rak="24D-1-E2-5-1").catatan, "DK2FG L; DK2FG M")

    def test_choices_cover_the_data(self):
        for model, _ in TABLES.values():
            for f in model._meta.fields:
                if f.choices:
                    ada = set(model.objects.values_list(f.name, flat=True))
                    self.assertLessEqual(ada, {k for k, _ in f.choices}, f"{model.__name__}.{f.name}")


class SiapkanDemoTest(TestCase):
    """The numbers here are the ones in docs/demo-database.md."""

    def jumlah(self):
        return {slug: model.objects.count() for slug, (model, _) in TABLES.items()}

    def demo(self, *args):
        call_command("siapkan_demo", *args, stdout=StringIO())

    def test_numbers_reset_and_removal(self):
        call_command("seed", stdout=StringIO())
        semula = self.jumlah()
        for _ in range(2):  # the second run resets
            self.demo()
            s = m.SaranPembelian.objects.get(pk="DEMO-SARAN")
            self.assertEqual((s.terjual, s.available, s.on_the_way, s.dipesan, s.posisi, s.titik_pesan, s.target,
                              s.saran, s.pemasok), (30, 12, 8, 3, 23, 24, 54, 31, "Pemasok Demo"))
            kartu, baris = services.kartu_stok("DEMO-KARTU")
            self.assertEqual((kartu.on_hand, kartu.celah, kartu.belum_tercatat), (68, 1, 0))
            self.assertEqual([b.selisih for b in baris], [20, 0, 0])
            berhasil, ditolak = services.proses_banyak([f"DEMO-M{n:02}" for n in range(1, 11)])
            self.assertEqual((berhasil, [x for x, _ in ditolak]),
                             ([f"DEMO-M{n:02}" for n in range(1, 8)], ["DEMO-M08", "DEMO-M09", "DEMO-M10"]))
        self.demo("--hapus")
        self.assertEqual(self.jumlah(), semula)


@skipUnless(connection.vendor == "postgresql", "SQLite has no row locks")
class RebutanStokTest(TransactionTestCase):
    def test_only_one_of_two_simultaneous_orders_gets_the_last_unit(self):
        call_command("siapkan_demo", stdout=StringIO())
        hasil, mulai = {}, threading.Barrier(3)

        def jalankan(id_):
            try:
                mulai.wait()
                hasil[id_] = services.proses(id_)
            except services.AksiDitolak as e:
                hasil[id_] = str(e)
            finally:
                connection.close()

        utas = [threading.Thread(target=jalankan, args=[x]) for x in ("DEMO-A", "DEMO-B")]
        with transaction.atomic():  # hold the row, as in the demo, so both really wait for it
            m.InventoryList.objects.select_for_update().get(pk="DEMO-REBUTAN")
            for t in utas:
                t.start()
            mulai.wait()
            utas[0].join(1)
            self.assertEqual(hasil, {})
        for t in utas:
            t.join(10)
        self.assertEqual(sorted(x.startswith("Stok tidak cukup") for x in hasil.values()), [False, True])
        self.assertEqual(m.InventoryList.objects.get(pk="DEMO-REBUTAN").order_allocated, 1)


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
        return self.po.status_pembelian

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
        # Each receipt writes a Pembelian history entry without a shop, with the units accepted into stock.
        baru = m.RiwayatStokDetail.objects.filter(nomor_sku="UJI-A").order_by("waktu", "nodaftar")
        self.assertEqual(m.RiwayatStokDetail.objects.count(), riwayat + 2)
        self.assertEqual([(d.jenis, d.stok_awal, d.perubahan) for d in baru], [("Pembelian", 10, 10), ("Pembelian", 20, 8)])
        entri = m.RiwayatStokMarketplace.objects.filter(peristiwa__detail__nomor_sku="UJI-A")
        self.assertEqual({(e.toko_id, e.nopaket) for e in entri}, {(None, None)})
        self.assertEqual({p.akun for p in m.PeristiwaStok.objects.filter(detail__nomor_sku="UJI-A")}, {STAFF["username"]})

    def test_wrong_quantities_change_nothing(self):
        self.lakukan("dikirim")
        for tiba, diterima in ((21, 20), (5, 6), (0, 0)):
            with self.subTest(tiba=tiba, diterima=diterima):
                self.lakukan("terima", tiba_0=tiba, diterima_0=diterima)
                self.assertEqual((self.status(), self.stok()), ("Dikirim", (10, 20)))
        with self.assertRaises(services.AksiDitolak):  # past the form's own limit
            services.terima(self.ID, jumlah={"UJI-A": (21, 20)})

    def test_unknown_sku_cannot_be_added(self):
        # Detail Pembelian points straight to Inventory List now, so the form refuses an unknown SKU.
        r = self.client.post(reverse("create", args=["detail-pembelian"]),
                             {"nomor_pembelian": self.ID, "nomor_sku": "TAK-ADA", "jumlah_pembelian": 5,
                              "biaya_dibagi_tunggal": 0})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(m.InboundDetailPembelian.objects.filter(nomor_sku="TAK-ADA").exists())

    def test_sku_in_other_warehouse_is_refused(self):
        self.detail("7RHX24MC", 5)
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


class HanyaBacaTest(TestCase):
    """A user in the "Hanya Baca" group sees every page but can change nothing."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())
        cls.staf = get_user_model().objects.create_user(**STAFF)
        cls.tamu = get_user_model().objects.create_user("tamu-uji")
        cls.tamu.groups.add(Group.objects.create(name=GRUP_HANYA_BACA))

    def setUp(self):
        self.client.force_login(self.tamu)
        buka_kunci()

    def test_every_page_opens_except_the_forms(self):
        for url in panel_urls():
            with self.subTest(url=url):
                r = self.client.get(url)
                if resolve(url.split("?")[0]).url_name in HALAMAN_UBAH:
                    self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)
                else:
                    self.assertEqual(r.status_code, 200)

    def test_blocked_page_says_why_and_goes_back(self):
        asal = reverse("list", args=["gudang"])
        r = self.client.get(reverse("create", args=["gudang"]), HTTP_REFERER=f"http://testserver{asal}", follow=True)
        self.assertRedirects(r, f"http://testserver{asal}")
        self.assertContains(r, "Akun tamu hanya bisa melihat data")
        r = self.client.get(reverse("create", args=["gudang"]), HTTP_REFERER="https://contoh.com/")
        self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_posts_change_nothing(self):
        gudang = m.Gudang.objects.first()
        jumlah = m.Gudang.objects.count()
        self.client.post(reverse("create", args=["gudang"]), {"nama_gudang": "Tamu", "alamat": "Tamu"})
        self.client.post(reverse("update", args=["gudang", _pk_url(gudang)]), {"nama_gudang": gudang.pk, "alamat": "Diubah"})
        self.client.post(reverse("delete", args=["gudang", _pk_url(gudang)]))
        self.assertEqual(m.Gudang.objects.count(), jumlah)
        self.assertEqual(m.Gudang.objects.get(pk=gudang.pk).alamat, gudang.alamat)
        p = m.OutboundPesanan.objects.first()
        self.client.post(reverse("proses-banyak"), {"pilih": [p.pk]})
        aksi = next(iter(services.PESANAN.aksi))
        self.client.post(reverse("proses-pesanan-aksi", args=[_pk_url(p), aksi]))
        self.assertEqual(m.OutboundPesanan.objects.get(pk=p.pk).statuspesanan, "Baru")

    def test_write_buttons_hidden_for_guest_only(self):
        gudang = m.Gudang.objects.first()
        halaman = [reverse("list", args=["gudang"]), reverse("detail", args=["gudang", _pk_url(gudang)]),
                   reverse("saran-pembelian"), reverse("proses-pesanan") + "?status=Baru"]
        tanda = ["/tambah/", "/ubah/", "/hapus/", reverse("proses-banyak"), 'name="pilih"']
        for url in halaman:
            with self.subTest(url=url):
                teks = self.client.get(url).content.decode()
                self.assertFalse([t for t in tanda if t in teks])
                self.assertIn("Tamu (hanya baca)", teks)
        self.client.force_login(self.staf)
        teks = "".join(self.client.get(url).content.decode() for url in halaman)
        for t in tanda:
            self.assertIn(t, teks)
        self.assertNotIn("Tamu (hanya baca)", teks)

    def test_guest_can_log_out(self):
        r = self.client.post(reverse("logout"))
        self.assertRedirects(r, reverse("login"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)


class LoginTamuTest(TestCase):
    @override_settings(DEMO_LOGIN=False)
    def test_off_by_default(self):
        self.assertNotContains(self.client.get(reverse("login")), "Masuk sebagai Tamu")
        self.assertEqual(self.client.post(reverse("login-tamu")).status_code, 404)
        self.assertFalse(get_user_model().objects.filter(username="tamu").exists())

    @override_settings(DEMO_LOGIN=True)
    def test_guest_button_logs_in_read_only(self):
        self.assertContains(self.client.get(reverse("login")), "Masuk sebagai Tamu")
        self.assertEqual(self.client.get(reverse("login-tamu")).status_code, 405)
        for _ in range(2):  # a second guest reuses the same account
            r = self.client.post(reverse("login-tamu"))
            self.assertRedirects(r, reverse("dashboard"))
        tamu = get_user_model().objects.get(username="tamu")
        self.assertTrue(tamu.groups.filter(name=GRUP_HANYA_BACA).exists())
        self.assertFalse(tamu.has_usable_password() or tamu.is_staff or tamu.is_superuser)
        self.assertContains(self.client.get(reverse("dashboard")), "Tamu (hanya baca)")
