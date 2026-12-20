"""Recalculate Order Allocated from the Diproses and Menunggu Pickup orders.

    python manage.py hitung_ulang_allocated            # only show the differences
    python manage.py hitung_ulang_allocated --simpan   # save them
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from logistik.services import selisih_allocated


class Command(BaseCommand):
    help = "Hitung ulang Order Allocated dari pesanan Diproses dan Menunggu Pickup (tanpa --simpan hanya menampilkan selisih)."

    def add_arguments(self, parser):
        parser.add_argument("--simpan", action="store_true", help="Simpan hasil hitungan ke database.")

    @transaction.atomic
    def handle(self, *args, simpan, **opts):
        beda = selisih_allocated()
        if not beda:
            self.stdout.write("Tidak ada selisih.")
            return
        masalah = False
        for inv, benar in beda:
            lebih = benar > inv.on_hand
            masalah |= lebih
            self.stdout.write(f"{inv.pk}: {inv.order_allocated} -> {benar}"
                              + (f"  MELEBIHI On Hand {inv.on_hand}" if lebih else ""))
        if not simpan:
            self.stdout.write("Belum disimpan. Tambahkan --simpan untuk menyimpan.")
            return
        if masalah:
            raise CommandError("Tidak disimpan: perbaiki dulu baris yang bermasalah di atas.")
        for inv, benar in beda:
            inv.order_allocated = benar
            inv.save(update_fields=["order_allocated"])
        self.stdout.write(self.style.SUCCESS(f"{len(beda)} baris disimpan."))
