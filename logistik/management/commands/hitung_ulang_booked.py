"""Recalculate Stok Booked from the Diproses and Dikemas orders.

    python manage.py hitung_ulang_booked            # only show the differences
    python manage.py hitung_ulang_booked --simpan   # save them
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from logistik.services import selisih_booked


class Command(BaseCommand):
    help = "Hitung ulang Stok Booked dari pesanan Diproses dan Dikemas (tanpa --simpan hanya menampilkan selisih)."

    def add_arguments(self, parser):
        parser.add_argument("--simpan", action="store_true", help="Simpan hasil hitungan ke database.")

    @transaction.atomic
    def handle(self, *args, simpan, **opts):
        beda, tanpa_stok = selisih_booked()
        masalah = bool(tanpa_stok)
        for inv, benar in beda:
            lebih = benar > inv.stok_fisik
            masalah |= lebih
            self.stdout.write(f"{inv.pk} {inv.produk_id} @ {inv.gudang_id}: {inv.stok_booked} -> {benar}"
                              + (f"  MELEBIHI stok fisik {inv.stok_fisik}" if lebih else ""))
        for (gudang, produk), n in tanpa_stok.items():
            self.stdout.write(f"{produk} @ {gudang}: butuh {n}, tetapi tidak ada Inventaris")
        if not beda and not masalah:
            self.stdout.write("Tidak ada selisih.")
            return
        if not simpan:
            self.stdout.write("Belum disimpan. Tambahkan --simpan untuk menyimpan.")
            return
        if masalah:
            raise CommandError("Tidak disimpan: perbaiki dulu baris yang bermasalah di atas.")
        for inv, benar in beda:
            inv.stok_booked = benar
            inv.save(update_fields=["stok_booked"])
        self.stdout.write(self.style.SUCCESS(f"{len(beda)} baris disimpan."))
