"""Smoke tests for every CRUD screen.  Run:  python manage.py test"""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from . import models as m
from .registry import TABLES


class CrudPagesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed", stdout=StringIO())

    def test_every_page_opens(self):
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        for slug, (model, _) in TABLES.items():
            pk = model.objects.first().pk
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
        self.assertEqual(s.saldo_deposit, sum(x.nominal for x in s.mutasi.all()))
        i = m.Inventaris.objects.first()
        self.assertEqual(i.stok_siap_jual, i.stok_fisik - i.stok_booked)
