"""Create two views: v_saran_pembelian and v_kartu_stok.

A view is a saved query: it stores no data, so the 17 ERD tables stay as they are.
Rules: .scratch/fitur-demo/spec.md

The SQL runs on PostgreSQL and SQLite; only the "30 days ago" expression differs.
"""
import django.db.models.deletion
from django.db import migrations, models

# Which SKUs to buy. All amounts are whole units; "+ hari_jual - 1) / hari_jual" is a division that rounds up.
SARAN_SQL = """
CREATE VIEW v_saran_pembelian {opsi} AS
WITH aturan AS (
  SELECT 30 AS hari_jual,   -- sales history looked at
         14 AS hari_tiba,   -- days until a purchase arrives
         30 AS hari_stok    -- days the purchase should last after that
),
penjualan AS (
  SELECT d.skugudang AS sku,
         SUM(CASE WHEN p.waktupesanan >= {batas} THEN d.jumlah ELSE 0 END) AS terjual,
         SUM(CASE WHEN p.statuspesanan = 'Baru' THEN d.jumlah ELSE 0 END) AS menunggu
  FROM outbound_detail_pesanan d
  JOIN outbound_pesanan p ON p.nomorpesanan = d.nomorpesanan
  WHERE p.statuspesanan <> 'Dibatalkan'
  GROUP BY d.skugudang
),
pembelian AS (
  SELECT d.nomor_sku AS sku, b.gudang_tujuan, b.pemasok, b.status, d.jumlah_pembelian,
         ROW_NUMBER() OVER (PARTITION BY d.nomor_sku, b.gudang_tujuan
                            ORDER BY b.waktu_dibuat DESC, b.nomor_pembelian DESC) AS urutan
  FROM inbound_detail_pembelian d
  JOIN inbound_pembelian b ON b.nomor_pembelian = d.nomor_pembelian
  WHERE b.status <> 'Dibatalkan'
),
ringkas_beli AS (
  SELECT sku, gudang_tujuan,
         SUM(CASE WHEN status = 'Dipesan' THEN jumlah_pembelian ELSE 0 END) AS dipesan,
         MAX(CASE WHEN urutan = 1 THEN pemasok END) AS pemasok
  FROM pembelian
  GROUP BY sku, gudang_tujuan
),
hitung AS (
  SELECT i.sku_name AS sku,
         i.available_for_warehouse AS available,
         i.on_the_way,
         COALESCE(b.dipesan, 0) AS dipesan,
         COALESCE(j.menunggu, 0) AS menunggu,
         COALESCE(j.terjual, 0) AS terjual,
         i.stock_alert,
         i.available_for_warehouse + i.on_the_way + COALESCE(b.dipesan, 0) - COALESCE(j.menunggu, 0) AS posisi,
         (COALESCE(j.terjual, 0) * a.hari_tiba + a.hari_jual - 1) / a.hari_jual + i.stock_alert AS titik_pesan,
         (COALESCE(j.terjual, 0) * (a.hari_tiba + a.hari_stok) + a.hari_jual - 1) / a.hari_jual
           + i.stock_alert AS target,
         b.pemasok
  FROM inventory_list i
  CROSS JOIN aturan a
  LEFT JOIN penjualan j ON j.sku = i.sku_name
  LEFT JOIN ringkas_beli b ON b.sku = i.sku_name AND b.gudang_tujuan = i.warehouse
  WHERE i.sales_status <> 'Tidak Dijual'
)
SELECT hitung.*, CASE WHEN posisi <= titik_pesan THEN target - posisi ELSE 0 END AS saran
FROM hitung
"""

# No. Daftar is handed out in the order stock changes. Longer numbers are newer (RWY-9999, RWY-10000).
KARTU_SQL = """
CREATE VIEW v_kartu_stok {opsi} AS
WITH baris AS (
  SELECT d.nodaftar, d.nomor_sku, d.waktu, h.jenis, h.nama_toko_marketplace AS toko, h.nopaket, h.akun,
         d.stok_awal, d.perubahan, d.stokbaru,
         LAG(d.stokbaru) OVER (PARTITION BY d.nomor_sku
                               ORDER BY LENGTH(d.nodaftar), d.nodaftar) AS stok_sebelumnya,
         ROW_NUMBER() OVER (PARTITION BY d.nomor_sku
                            ORDER BY LENGTH(d.nodaftar) DESC, d.nodaftar DESC) AS urutan
  FROM riwayat_stok_detail d
  JOIN riwayat_stok_marketplace h ON h.nodaftar = d.nodaftar
)
SELECT baris.*, COALESCE(stok_awal - stok_sebelumnya, 0) AS selisih
FROM baris
"""

# Supabase publishes the public schema through its REST API. A view skips Row Level Security
# unless it has security_invoker; the API roles also lose all rights to it. Those roles only
# exist on Supabase.
TUTUP_API_SQL = """
DO $$
DECLARE peran text;
BEGIN
  FOREACH peran IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = peran) THEN
      EXECUTE format('REVOKE ALL ON v_saran_pembelian, v_kartu_stok FROM %I', peran);
    END IF;
  END LOOP;
END $$;
"""


def buat_view(apps, schema_editor):
    postgres = schema_editor.connection.vendor == "postgresql"
    opsi = "WITH (security_invoker = true)" if postgres else ""
    batas = "CURRENT_TIMESTAMP - INTERVAL '30 days'" if postgres else "datetime('now', '-30 days')"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(SARAN_SQL.format(opsi=opsi, batas=batas))
        cursor.execute(KARTU_SQL.format(opsi=opsi))
        if postgres:
            cursor.execute(TUTUP_API_SQL)


def hapus_view(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DROP VIEW v_saran_pembelian")
        cursor.execute("DROP VIEW v_kartu_stok")


class Migration(migrations.Migration):

    dependencies = [
        ("logistik", "0005_erd_17_tabel"),
    ]

    operations = [
        migrations.CreateModel(
            name="KartuStok",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "nodaftar",
                        "nomor_sku",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("nodaftar", models.CharField(max_length=50)),
                ("nomor_sku", models.CharField(max_length=100)),
                ("waktu", models.DateTimeField()),
                ("jenis", models.CharField(max_length=30)),
                ("toko", models.CharField(max_length=100)),
                ("nopaket", models.CharField(max_length=50)),
                ("akun", models.CharField(max_length=150)),
                ("stok_awal", models.IntegerField()),
                ("perubahan", models.IntegerField()),
                ("stokbaru", models.IntegerField()),
                ("stok_sebelumnya", models.IntegerField(null=True)),
                ("selisih", models.IntegerField()),
                ("urutan", models.IntegerField()),
            ],
            options={
                "db_table": "v_kartu_stok",
                "managed": False,
            },
        ),
        migrations.CreateModel(
            name="SaranPembelian",
            fields=[
                (
                    "sku",
                    models.OneToOneField(
                        db_column="sku",
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        primary_key=True,
                        related_name="+",
                        serialize=False,
                        to="logistik.inventorylist",
                    ),
                ),
                ("available", models.IntegerField()),
                ("on_the_way", models.IntegerField()),
                ("dipesan", models.IntegerField()),
                ("menunggu", models.IntegerField()),
                ("terjual", models.IntegerField()),
                ("stock_alert", models.IntegerField()),
                ("posisi", models.IntegerField()),
                ("titik_pesan", models.IntegerField()),
                ("target", models.IntegerField()),
                ("saran", models.IntegerField()),
                ("pemasok", models.CharField(max_length=100, null=True)),
            ],
            options={
                "db_table": "v_saran_pembelian",
                "managed": False,
            },
        ),
        migrations.RunPython(buat_view, hapus_view),
    ]
