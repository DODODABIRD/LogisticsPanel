"""Drop the old 12-table (fulfillment / 3PL) schema, WITH ITS DATA. See docs/adr/0002.

The new ERD has no place for most of it, so nothing is converted. Back up a live
database before running this. Reversing it recreates the tables empty, with Row
Level Security on. Children are dropped before their parents.
"""
from importlib import import_module

from django.db import migrations

enable_rls = import_module("logistik.migrations.0002_enable_rls_supabase").enable_rls

LAMA = ["MutasiTagihan", "Pengiriman", "KomponenBundle", "DetailPesanan", "Pesanan", "DetailInbound", "Inbound",
        "Inventaris", "Produk", "TokoIntegrasi", "Gudang", "Seller"]


class Migration(migrations.Migration):
    dependencies = [("logistik", "0003_erd_12_tabel")]
    operations = [
        # Reversing runs bottom to top, so this locks the tables after they are recreated.
        migrations.RunPython(migrations.RunPython.noop, enable_rls),
        *(migrations.DeleteModel(name=nama) for nama in LAMA),
    ]
