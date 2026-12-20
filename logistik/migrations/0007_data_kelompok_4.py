"""Make room for the team's own data (logistik/data/insertgroup4.sql).

- A stock history entry no longer needs a shop, because purchases have none.
- Status and choice names become the ones in the data; existing rows are renamed.
- The check on received quantities goes, because the data doesn't follow it.
- v_kartu_stok orders by time: No. Daftar can be an order number, which has no order of its own.

The views are dropped first and created again at the end, because SQLite can't change a table a view uses.
"""
from importlib import import_module

import django.db.models.deletion
from django.db import migrations, models

view_0006 = import_module("logistik.migrations.0006_view_saran_dan_kartu_stok")

KARTU_SQL = """
CREATE VIEW v_kartu_stok {opsi} AS
WITH baris AS (
  SELECT d.nodaftar, d.nomor_sku, d.waktu, h.jenis, h.nama_toko_marketplace AS toko, h.nopaket, h.akun,
         d.stok_awal, d.perubahan, d.stokbaru,
         LAG(d.stokbaru) OVER (PARTITION BY d.nomor_sku
                               ORDER BY d.waktu, LENGTH(d.nodaftar), d.nodaftar) AS stok_sebelumnya,
         ROW_NUMBER() OVER (PARTITION BY d.nomor_sku
                            ORDER BY d.waktu DESC, LENGTH(d.nodaftar) DESC, d.nodaftar DESC) AS urutan
  FROM riwayat_stok_detail d
  JOIN riwayat_stok_marketplace h ON h.nodaftar = d.nodaftar
)
SELECT baris.*, COALESCE(stok_awal - stok_sebelumnya, 0) AS selisih
FROM baris
"""

# (model, column, old name, new name)
NAMA_BARU = [
    ("OutboundPesanan", "statuspesanan", "Dikemas", "Menunggu Pickup"),
    ("OutboundPesanan", "statuspesanan", "Dikirim", "Sudah Dikirim"),
    ("InventoryList", "sales_status", "Normal", "Active"),
    ("InventoryList", "sku_type", "Tunggal", "Single SKU"),
    ("TokoMarketplace", "marketplace", "TikTok Shop", "TikTok"),
]


def ganti_nama(apps, schema_editor):
    for model, kolom, lama, baru in NAMA_BARU:
        apps.get_model("logistik", model).objects.filter(**{kolom: lama}).update(**{kolom: baru})


def kembalikan_nama(apps, schema_editor):
    for model, kolom, lama, baru in NAMA_BARU:
        apps.get_model("logistik", model).objects.filter(**{kolom: baru}).update(**{kolom: lama})


def buat_view(apps, schema_editor):
    """Same as 0006, with the new v_kartu_stok."""
    view_0006.buat_view(apps, schema_editor)
    postgres = schema_editor.connection.vendor == "postgresql"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DROP VIEW v_kartu_stok")
        cursor.execute(KARTU_SQL.format(opsi="WITH (security_invoker = true)" if postgres else ""))
        if postgres:
            cursor.execute(view_0006.TUTUP_API_SQL)


class Migration(migrations.Migration):

    dependencies = [
        ("logistik", "0006_view_saran_dan_kartu_stok"),
    ]

    operations = [
        migrations.RunPython(view_0006.hapus_view, view_0006.buat_view),
        migrations.RemoveConstraint(
            model_name="inbounddetailpembelian",
            name="pembelian_diterima_lte_tiba_lte_beli",
        ),
        migrations.AlterField(
            model_name="inventorylist",
            name="sales_status",
            field=models.CharField(
                choices=[
                    ("Active", "Active"),
                    ("Laris", "Laris"),
                    ("Lambat", "Lambat"),
                    ("Tidak Dijual", "Tidak Dijual"),
                ],
                default="Active",
                max_length=20,
                verbose_name="Status Penjualan",
            ),
        ),
        migrations.AlterField(
            model_name="inventorylist",
            name="sku_type",
            field=models.CharField(
                choices=[("Single SKU", "Single SKU"), ("Variasi", "Variasi")],
                default="Single SKU",
                max_length=20,
                verbose_name="Tipe SKU",
            ),
        ),
        migrations.AlterField(
            model_name="outboundpesanan",
            name="statuspesanan",
            field=models.CharField(
                choices=[
                    ("Baru", "Baru"),
                    ("Diproses", "Diproses"),
                    ("Menunggu Pickup", "Menunggu Pickup"),
                    ("Sudah Dikirim", "Sudah Dikirim"),
                    ("Selesai", "Selesai"),
                    ("Dibatalkan", "Dibatalkan"),
                ],
                default="Baru",
                max_length=20,
                verbose_name="Status Pesanan",
            ),
        ),
        migrations.AlterField(
            model_name="riwayatstokmarketplace",
            name="nama_toko_marketplace",
            field=models.ForeignKey(
                blank=True,
                db_column="nama_toko_marketplace",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="riwayat",
                to="logistik.tokomarketplace",
                verbose_name="Toko",
            ),
        ),
        migrations.AlterField(
            model_name="tokomarketplace",
            name="marketplace",
            field=models.CharField(
                choices=[
                    ("Shopee", "Shopee"),
                    ("Tokopedia", "Tokopedia"),
                    ("TikTok", "TikTok"),
                    ("Lazada", "Lazada"),
                ],
                max_length=30,
                verbose_name="Marketplace",
            ),
        ),
        migrations.RunPython(ganti_nama, kembalikan_nama),
        migrations.RunPython(buat_view, view_0006.hapus_view),
    ]
