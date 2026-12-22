"""The team's new 15-table ERD (docs/erd/erd.mmd).

Removed: RAK_SKU, INBOUND_PRODUCT, RIWAYAT_STOK_SKU, and the calculated columns (available_for_warehouse,
subtotal_produk, stokbaru): the ERD has none, so models.py calculates them in Python.
Added: PERISTIWA_STOK. Changed: TOKO_MARKETPLACE gets IDToko as its key, OUTBOUND_PESANAN and
RIWAYAT_STOK_MARKETPLACE point to it, RIWAYAT_STOK_DETAIL hangs under PERISTIWA_STOK, every column
gets the type and length of the team's DDL.

Nearly every table changes, so all of them are dropped and created again, WITH THEIR ROWS. Reload the
data with `python manage.py seed`. Back up a live database first.

The views are dropped first and created again at the end (SQLite can't change a table a view uses).
Two steps at the end only run on PostgreSQL:
1. Real foreign keys to the two-part keys of RAK_AREA and PERISTIWA_STOK. Django joins on them
   (ForeignObject) but can't create the constraints itself.
2. Row Level Security on every table (same as 0002), and the views closed to the Supabase API roles.
"""
from importlib import import_module

from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone

view_0006 = import_module("logistik.migrations.0006_view_saran_dan_kartu_stok")

FK_SQL = """
ALTER TABLE {tabel} ADD CONSTRAINT {nama} FOREIGN KEY ({kolom}) REFERENCES {ke} ({ke_kolom}){hapus}
  DEFERRABLE INITIALLY DEFERRED
"""
FK_POSTGRES = [
    dict(tabel="inventory_list", nama="inventory_list_rak_fk", kolom="warehouse, shelf", ke="rak_area",
         ke_kolom="gudang, nama_rak", hapus=""),
    dict(tabel="riwayat_stok_detail", nama="riwayat_stok_detail_peristiwa_fk", kolom="nodaftar, jenis",
         ke="peristiwa_stok", ke_kolom="nodaftar, jenis", hapus=" ON DELETE CASCADE"),
]

RLS_SQL = """
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;
"""

# Which SKUs to buy. All amounts are whole units; "+ hari_jual - 1) / hari_jual" is a division that rounds up.
# Available = On Hand - Order Allocated - Promo Reserved (not a column any more).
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
  SELECT d.nomor_sku AS sku, b.gudang_tujuan, b.pemasok, b.status_pembelian, d.jumlah_pembelian,
         ROW_NUMBER() OVER (PARTITION BY d.nomor_sku, b.gudang_tujuan
                            ORDER BY b.waktu_dibuat DESC, b.nomor_pembelian DESC) AS urutan
  FROM inbound_detail_pembelian d
  JOIN inbound_pembelian b ON b.nomor_pembelian = d.nomor_pembelian
  WHERE b.status_pembelian <> 'Dibatalkan'
),
ringkas_beli AS (
  SELECT sku, gudang_tujuan,
         SUM(CASE WHEN status_pembelian = 'Dipesan' THEN jumlah_pembelian ELSE 0 END) AS dipesan,
         MAX(CASE WHEN urutan = 1 THEN pemasok END) AS pemasok
  FROM pembelian
  GROUP BY sku, gudang_tujuan
),
stok AS (
  SELECT sku_name, warehouse, on_the_way, stock_alert, sales_status,
         on_hand - order_allocated - promo_reserved AS available
  FROM inventory_list
),
hitung AS (
  SELECT i.sku_name AS sku,
         i.available,
         i.on_the_way,
         COALESCE(b.dipesan, 0) AS dipesan,
         COALESCE(j.menunggu, 0) AS menunggu,
         COALESCE(j.terjual, 0) AS terjual,
         i.stock_alert,
         i.available + i.on_the_way + COALESCE(b.dipesan, 0) - COALESCE(j.menunggu, 0) AS posisi,
         (COALESCE(j.terjual, 0) * a.hari_tiba + a.hari_jual - 1) / a.hari_jual + i.stock_alert AS titik_pesan,
         (COALESCE(j.terjual, 0) * (a.hari_tiba + a.hari_stok) + a.hari_jual - 1) / a.hari_jual
           + i.stock_alert AS target,
         b.pemasok
  FROM stok i
  CROSS JOIN aturan a
  LEFT JOIN penjualan j ON j.sku = i.sku_name
  LEFT JOIN ringkas_beli b ON b.sku = i.sku_name AND b.gudang_tujuan = i.warehouse
  WHERE i.sales_status <> 'Tidak Dijual'
)
SELECT hitung.*, CASE WHEN posisi <= titik_pesan THEN target - posisi ELSE 0 END AS saran
FROM hitung
"""

# Lines are ordered by time; No. Daftar can be an order number, which has no order of its own.
# Stok Baru = Stok Awal + Perubahan (not a column any more).
KARTU_SQL = """
CREATE VIEW v_kartu_stok {opsi} AS
WITH baris AS (
  SELECT d.nodaftar, d.jenis, d.nomor_sku, d.waktu, t.nama_toko AS toko, h.nopaket, p.akun,
         d.stok_awal, d.perubahan, d.stok_awal + d.perubahan AS stokbaru,
         LAG(d.stok_awal + d.perubahan) OVER (PARTITION BY d.nomor_sku
              ORDER BY d.waktu, LENGTH(d.nodaftar), d.nodaftar, d.jenis) AS stok_sebelumnya,
         ROW_NUMBER() OVER (PARTITION BY d.nomor_sku
              ORDER BY d.waktu DESC, LENGTH(d.nodaftar) DESC, d.nodaftar DESC, d.jenis DESC) AS urutan
  FROM riwayat_stok_detail d
  JOIN peristiwa_stok p ON p.nodaftar = d.nodaftar AND p.jenis = d.jenis
  JOIN riwayat_stok_marketplace h ON h.nodaftar = d.nodaftar
  LEFT JOIN toko_marketplace t ON t.idtoko = h.idtoko
)
SELECT baris.*, COALESCE(stok_awal - stok_sebelumnya, 0) AS selisih
FROM baris
"""

SEMUA_MODEL = [
    # the views, then children before parents
    "SaranPembelian", "KartuStok", "RiwayatStokDetail", "RiwayatStokMarketplace", "RakSku", "RiwayatStokSku",
    "OutboundDetailPesanan", "OutboundPesanan", "ProdukMarketplace", "TokoMarketplace", "InboundDetailPembelian",
    "InboundPembelian", "InboundProduct", "Pemasok", "InventoryList", "KategoriTersier", "KategoriSekunder",
    "RakArea", "Gudang",
]


def khusus_postgres(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        with schema_editor.connection.cursor() as cursor:
            for fk in FK_POSTGRES:
                cursor.execute(FK_SQL.format(**fk))
            cursor.execute(RLS_SQL)


def buat_view(apps, schema_editor):
    postgres = schema_editor.connection.vendor == "postgresql"
    opsi = "WITH (security_invoker = true)" if postgres else ""
    batas = "CURRENT_TIMESTAMP - INTERVAL '30 days'" if postgres else "datetime('now', '-30 days')"
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(SARAN_SQL.format(opsi=opsi, batas=batas))
        cursor.execute(KARTU_SQL.format(opsi=opsi))
        if postgres:
            cursor.execute(view_0006.TUTUP_API_SQL)


def hapus_view(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("DROP VIEW v_saran_pembelian")
        cursor.execute("DROP VIEW v_kartu_stok")


class Migration(migrations.Migration):

    dependencies = [
        ("logistik", "0007_data_kelompok_4"),
    ]

    operations = [
        migrations.RunPython(hapus_view, migrations.RunPython.noop),
        *(migrations.DeleteModel(name=nama) for nama in SEMUA_MODEL),
        migrations.CreateModel(
            name='Gudang',
            fields=[
                ('nama_gudang', models.CharField(max_length=50, primary_key=True, serialize=False, verbose_name='Nama Gudang')),
                ('alamat', models.CharField(blank=True, max_length=255, null=True, verbose_name='Alamat')),
            ],
            options={
                'verbose_name': 'Gudang',
                'verbose_name_plural': 'Gudang',
                'db_table': 'gudang',
                'ordering': ['nama_gudang'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='KategoriSekunder',
            fields=[
                ('secondary_category', models.CharField(max_length=50, primary_key=True, serialize=False, verbose_name='Kategori Sekunder')),
                ('primary_category', models.CharField(max_length=50, verbose_name='Kategori Primer')),
            ],
            options={
                'verbose_name': 'Kategori Sekunder',
                'verbose_name_plural': 'Kategori Sekunder',
                'db_table': 'kategori_sekunder',
                'ordering': ['secondary_category'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='KategoriTersier',
            fields=[
                ('tertiary_category', models.CharField(max_length=50, primary_key=True, serialize=False, verbose_name='Kategori Tersier')),
                ('secondary_category', models.ForeignKey(db_column='secondary_category', on_delete=django.db.models.deletion.PROTECT, related_name='tersier', to='logistik.kategorisekunder', verbose_name='Kategori Sekunder')),
            ],
            options={
                'verbose_name': 'Kategori Tersier',
                'verbose_name_plural': 'Kategori Tersier',
                'db_table': 'kategori_tersier',
                'ordering': ['tertiary_category'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='Pemasok',
            fields=[
                ('pemasok', models.CharField(max_length=100, primary_key=True, serialize=False, verbose_name='Pemasok')),
                ('kontak', models.CharField(blank=True, default='', max_length=100, verbose_name='Kontak')),
                ('nomor_telepon', models.CharField(blank=True, default='', max_length=30, verbose_name='Nomor Telepon')),
            ],
            options={
                'verbose_name': 'Pemasok',
                'verbose_name_plural': 'Pemasok',
                'db_table': 'pemasok',
                'ordering': ['pemasok'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='ProdukMarketplace',
            fields=[
                ('productid', models.CharField(max_length=40, primary_key=True, serialize=False, verbose_name='Product ID')),
                ('namaproduk', models.CharField(max_length=255, verbose_name='Nama Produk')),
                ('kategori', models.CharField(blank=True, default='', max_length=100, verbose_name='Kategori')),
            ],
            options={
                'verbose_name': 'Produk Marketplace',
                'verbose_name_plural': 'Produk Marketplace',
                'db_table': 'produk_marketplace',
                'ordering': ['productid'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='TokoMarketplace',
            fields=[
                ('idtoko', models.CharField(max_length=10, primary_key=True, serialize=False, verbose_name='ID Toko')),
                ('nama_toko', models.CharField(max_length=100, verbose_name='Nama Toko')),
                ('marketplace', models.CharField(choices=[('Shopee', 'Shopee'), ('Tokopedia', 'Tokopedia'), ('TikTok', 'TikTok'), ('Lazada', 'Lazada')], max_length=50, verbose_name='Marketplace')),
            ],
            options={
                'verbose_name': 'Toko Marketplace',
                'verbose_name_plural': 'Toko Marketplace',
                'db_table': 'toko_marketplace',
                'ordering': ['idtoko'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='RakArea',
            fields=[
                ('pk', models.CompositePrimaryKey('gudang', 'nama_rak', blank=True, editable=False, primary_key=True, serialize=False)),
                ('gudang', models.ForeignKey(db_column='gudang', on_delete=django.db.models.deletion.PROTECT, related_name='rak_area', to='logistik.gudang', verbose_name='Gudang')),
                ('nama_rak', models.CharField(max_length=50, verbose_name='Nama Rak')),
                ('area_gudang', models.CharField(blank=True, default='', max_length=100, verbose_name='Area Gudang')),
                ('jenis_rak', models.CharField(blank=True, default='', max_length=100, verbose_name='Jenis Rak')),
                ('catatan', models.CharField(blank=True, default='', max_length=255, verbose_name='Catatan')),
            ],
            options={
                'verbose_name': 'Rak Area',
                'verbose_name_plural': 'Rak Area',
                'db_table': 'rak_area',
                'ordering': ['gudang', 'nama_rak'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='InventoryList',
            fields=[
                ('sku_name', models.CharField(max_length=100, primary_key=True, serialize=False, verbose_name='SKU')),
                ('warehouse', models.CharField(max_length=50, verbose_name='Gudang')),
                ('shelf', models.CharField(max_length=50, verbose_name='Rak')),
                ('rak', models.ForeignObject(editable=False, from_fields=['warehouse', 'shelf'], on_delete=django.db.models.deletion.PROTECT, related_name='inventory', to='logistik.rakarea', to_fields=['gudang', 'nama_rak'], verbose_name='Rak')),
                ('tertiary_category', models.ForeignKey(db_column='tertiary_category', on_delete=django.db.models.deletion.PROTECT, related_name='inventory', to='logistik.kategoritersier', verbose_name='Kategori Tersier')),
                ('image_url', models.URLField(blank=True, default='', max_length=255, verbose_name='URL Gambar')),
                ('title', models.CharField(max_length=255, verbose_name='Judul')),
                ('weight_g', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Berat (g)')),
                ('length_cm', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Panjang (cm)')),
                ('width_cm', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Lebar (cm)')),
                ('height_cm', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Tinggi (cm)')),
                ('on_hand', models.PositiveIntegerField(default=0, verbose_name='On Hand')),
                ('order_allocated', models.PositiveIntegerField(default=0, verbose_name='Order Allocated')),
                ('promo_reserved', models.PositiveIntegerField(default=0, verbose_name='Promo Reserved')),
                ('on_the_way', models.PositiveIntegerField(default=0, verbose_name='On The Way')),
                ('stock_alert', models.PositiveIntegerField(default=0, verbose_name='Stock Alert')),
                ('forecasted_daily_sales', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Perkiraan Penjualan Harian')),
                ('est_available_days', models.IntegerField(blank=True, editable=False, null=True, verbose_name='Perkiraan Hari Tersedia')),
                ('sales_status', models.CharField(choices=[('Active', 'Active'), ('Laris', 'Laris'), ('Lambat', 'Lambat'), ('Tidak Dijual', 'Tidak Dijual')], default='Active', max_length=30, verbose_name='Status Penjualan')),
                ('sku_type', models.CharField(choices=[('Single SKU', 'Single SKU'), ('Variasi', 'Variasi')], default='Single SKU', max_length=30, verbose_name='Tipe SKU')),
                ('note', models.CharField(blank=True, max_length=255, null=True, verbose_name='Catatan')),
            ],
            options={
                'verbose_name': 'Inventory List',
                'verbose_name_plural': 'Inventory List',
                'db_table': 'inventory_list',
                'ordering': ['sku_name'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='InboundPembelian',
            fields=[
                ('nomor_pembelian', models.CharField(max_length=30, primary_key=True, serialize=False, verbose_name='Nomor Pembelian')),
                ('gudang_tujuan', models.ForeignKey(db_column='gudang_tujuan', on_delete=django.db.models.deletion.PROTECT, related_name='pembelian', to='logistik.gudang', verbose_name='Gudang Tujuan')),
                ('pemasok', models.ForeignKey(db_column='pemasok', on_delete=django.db.models.deletion.PROTECT, related_name='pembelian', to='logistik.pemasok', verbose_name='Pemasok')),
                ('nomor_pesanan_1688', models.CharField(blank=True, max_length=40, null=True, verbose_name='Nomor Pesanan 1688')),
                ('jumlah_barang', models.PositiveIntegerField(default=0, verbose_name='Jumlah Barang')),
                ('ongkos_kirim', models.IntegerField(default=0, verbose_name='Ongkos Kirim')),
                ('biaya_lainnya', models.IntegerField(default=0, verbose_name='Biaya Lainnya')),
                ('metode_pembayaran', models.CharField(blank=True, default='', max_length=50, verbose_name='Metode Pembayaran')),
                ('harga_total', models.IntegerField(default=0, verbose_name='Harga Total')),
                ('pembuat', models.CharField(blank=True, default='', max_length=100, verbose_name='Pembuat')),
                ('petugas_pembelian', models.CharField(blank=True, default='', max_length=100, verbose_name='Petugas Pembelian')),
                ('metode_pengiriman', models.CharField(blank=True, default='', max_length=50, verbose_name='Metode Pengiriman')),
                ('nomor_resi', models.CharField(blank=True, default='', max_length=50, verbose_name='Nomor Resi')),
                ('perkiraan_waktu_tiba', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Perkiraan Waktu Tiba')),
                ('waktu_konfirmasi', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Konfirmasi')),
                ('waktu_dikirim', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Dikirim')),
                ('waktu_diterima', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Diterima')),
                ('waktu_dibuat', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Dibuat')),
                ('waktu_pemesanan_marketplace', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Pemesanan Marketplace')),
                ('catatan', models.CharField(blank=True, max_length=255, null=True, verbose_name='Catatan')),
                ('status_pembelian', models.CharField(choices=[('Dipesan', 'Dipesan'), ('Dikirim', 'Dikirim'), ('Diterima Sebagian', 'Diterima Sebagian'), ('Selesai', 'Selesai'), ('Dibatalkan', 'Dibatalkan')], default='Dipesan', max_length=30, verbose_name='Status')),
            ],
            options={
                'verbose_name': 'Pembelian',
                'verbose_name_plural': 'Pembelian',
                'db_table': 'inbound_pembelian',
                'ordering': ['-waktu_dibuat', 'nomor_pembelian'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='InboundDetailPembelian',
            fields=[
                ('pk', models.CompositePrimaryKey('nomor_pembelian', 'nomor_sku', blank=True, editable=False, primary_key=True, serialize=False)),
                ('nomor_pembelian', models.ForeignKey(db_column='nomor_pembelian', on_delete=django.db.models.deletion.CASCADE, related_name='detail', to='logistik.inboundpembelian', verbose_name='Nomor Pembelian')),
                ('nomor_sku', models.ForeignKey(db_column='nomor_sku', on_delete=django.db.models.deletion.PROTECT, related_name='detail_pembelian', to='logistik.inventorylist', verbose_name='Nomor SKU')),
                ('jumlah_pembelian', models.PositiveIntegerField(verbose_name='Jumlah Pembelian')),
                ('biaya_dibagi_tunggal', models.IntegerField(default=0, verbose_name='Biaya Dibagi (per unit)')),
                ('jumlah_diterima', models.PositiveIntegerField(default=0, verbose_name='Jumlah Diterima (masuk stok)')),
                ('jumlah_penerimaan_pembelian', models.PositiveIntegerField(default=0, verbose_name='Jumlah Penerimaan (tiba)')),
            ],
            options={
                'verbose_name': 'Detail Pembelian',
                'verbose_name_plural': 'Detail Pembelian',
                'db_table': 'inbound_detail_pembelian',
                'ordering': ['nomor_pembelian', 'nomor_sku'],
                'constraints': [models.CheckConstraint(condition=models.Q(('jumlah_pembelian__gt', 0)), name='pembelian_jumlah_positif', violation_error_message='Jumlah pembelian harus lebih dari 0.')],
                'indexes': [],
            },
        ),
        migrations.CreateModel(
            name='OutboundPesanan',
            fields=[
                ('nomorpesanan', models.CharField(max_length=40, primary_key=True, serialize=False, verbose_name='Nomor Pesanan')),
                ('toko', models.ForeignKey(db_column='idtoko', on_delete=django.db.models.deletion.PROTECT, related_name='pesanan', to='logistik.tokomarketplace', verbose_name='Toko')),
                ('statuspesanan', models.CharField(choices=[('Baru', 'Baru'), ('Diproses', 'Diproses'), ('Menunggu Pickup', 'Menunggu Pickup'), ('Sudah Dikirim', 'Sudah Dikirim'), ('Selesai', 'Selesai'), ('Dibatalkan', 'Dibatalkan')], default='Baru', max_length=50, verbose_name='Status Pesanan')),
                ('waktupesanan', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu Pesanan')),
                ('namapembeli', models.CharField(max_length=100, verbose_name='Nama Pembeli')),
                ('voucher', models.DecimalField(decimal_places=2, default=0, max_digits=19, verbose_name='Voucher')),
                ('totalpesanan', models.IntegerField(default=0, verbose_name='Total Pesanan')),
                ('metode_pembayaran', models.CharField(blank=True, default='', max_length=50, verbose_name='Metode Pembayaran')),
            ],
            options={
                'verbose_name': 'Pesanan',
                'verbose_name_plural': 'Pesanan',
                'db_table': 'outbound_pesanan',
                'ordering': ['-waktupesanan', 'nomorpesanan'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='OutboundDetailPesanan',
            fields=[
                ('pk', models.CompositePrimaryKey('nomorpesanan', 'skugudang', blank=True, editable=False, primary_key=True, serialize=False)),
                ('nomorpesanan', models.ForeignKey(db_column='nomorpesanan', on_delete=django.db.models.deletion.CASCADE, related_name='detail', to='logistik.outboundpesanan', verbose_name='Nomor Pesanan')),
                ('skugudang', models.ForeignKey(db_column='skugudang', on_delete=django.db.models.deletion.PROTECT, related_name='detail_pesanan', to='logistik.inventorylist', verbose_name='SKU Gudang')),
                ('jumlah', models.PositiveIntegerField(verbose_name='Jumlah')),
                ('hargasatuan', models.DecimalField(decimal_places=2, max_digits=19, verbose_name='Harga Satuan')),
                ('productid', models.ForeignKey(db_column='productid', on_delete=django.db.models.deletion.PROTECT, related_name='detail_pesanan', to='logistik.produkmarketplace', verbose_name='Produk Marketplace')),
            ],
            options={
                'verbose_name': 'Detail Pesanan',
                'verbose_name_plural': 'Detail Pesanan',
                'db_table': 'outbound_detail_pesanan',
                'ordering': ['nomorpesanan', 'skugudang'],
                'constraints': [models.CheckConstraint(condition=models.Q(('jumlah__gt', 0)), name='pesanan_jumlah_positif', violation_error_message='Jumlah harus lebih dari 0.')],
                'indexes': [],
            },
        ),
        migrations.CreateModel(
            name='RiwayatStokMarketplace',
            fields=[
                ('nodaftar', models.CharField(max_length=40, primary_key=True, serialize=False, verbose_name='No. Daftar')),
                ('nopaket', models.CharField(blank=True, max_length=40, null=True, verbose_name='No. Paket')),
                ('toko', models.ForeignKey(blank=True, db_column='idtoko', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='riwayat', to='logistik.tokomarketplace', verbose_name='Toko')),
            ],
            options={
                'verbose_name': 'Riwayat Stok Marketplace',
                'verbose_name_plural': 'Riwayat Stok Marketplace',
                'db_table': 'riwayat_stok_marketplace',
                'ordering': ['-nodaftar'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='PeristiwaStok',
            fields=[
                ('pk', models.CompositePrimaryKey('nodaftar', 'jenis', blank=True, editable=False, primary_key=True, serialize=False)),
                ('nodaftar', models.ForeignKey(db_column='nodaftar', on_delete=django.db.models.deletion.CASCADE, related_name='peristiwa', to='logistik.riwayatstokmarketplace', verbose_name='No. Daftar')),
                ('jenis', models.CharField(choices=[('Penjualan', 'Penjualan'), ('Pembelian', 'Pembelian')], default='Penjualan', max_length=30, verbose_name='Jenis')),
                ('akun', models.CharField(max_length=100, verbose_name='Akun')),
            ],
            options={
                'verbose_name': 'Peristiwa Stok',
                'verbose_name_plural': 'Peristiwa Stok',
                'db_table': 'peristiwa_stok',
                'ordering': ['-nodaftar', 'jenis'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='RiwayatStokDetail',
            fields=[
                ('pk', models.CompositePrimaryKey('nodaftar', 'jenis', 'nomor_sku', blank=True, editable=False, primary_key=True, serialize=False)),
                ('nodaftar', models.CharField(max_length=40, verbose_name='No. Daftar')),
                ('jenis', models.CharField(max_length=30, verbose_name='Jenis')),
                ('peristiwa', models.ForeignObject(editable=False, from_fields=['nodaftar', 'jenis'], on_delete=django.db.models.deletion.CASCADE, related_name='detail', to='logistik.peristiwastok', to_fields=['nodaftar', 'jenis'], verbose_name='Peristiwa Stok')),
                ('nomor_sku', models.ForeignKey(db_column='nomor_sku', on_delete=django.db.models.deletion.PROTECT, related_name='riwayat', to='logistik.inventorylist', verbose_name='Nomor SKU')),
                ('stok_awal', models.IntegerField(verbose_name='Stok Awal')),
                ('perubahan', models.IntegerField(verbose_name='Perubahan')),
                ('waktu', models.DateTimeField(default=django.utils.timezone.now, verbose_name='Waktu')),
            ],
            options={
                'verbose_name': 'Riwayat Stok Detail',
                'verbose_name_plural': 'Riwayat Stok Detail',
                'db_table': 'riwayat_stok_detail',
                'ordering': ['-waktu', 'nodaftar', 'jenis', 'nomor_sku'],
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='SaranPembelian',
            fields=[
                ('sku', models.OneToOneField(db_column='sku', on_delete=django.db.models.deletion.DO_NOTHING, primary_key=True, related_name='+', serialize=False, to='logistik.inventorylist')),
                ('available', models.IntegerField()),
                ('on_the_way', models.IntegerField()),
                ('dipesan', models.IntegerField()),
                ('menunggu', models.IntegerField()),
                ('terjual', models.IntegerField()),
                ('stock_alert', models.IntegerField()),
                ('posisi', models.IntegerField()),
                ('titik_pesan', models.IntegerField()),
                ('target', models.IntegerField()),
                ('saran', models.IntegerField()),
                ('pemasok', models.CharField(max_length=100, null=True)),
            ],
            options={
                'db_table': 'v_saran_pembelian',
                'managed': False,
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.CreateModel(
            name='KartuStok',
            fields=[
                ('pk', models.CompositePrimaryKey('nodaftar', 'jenis', 'nomor_sku', blank=True, editable=False, primary_key=True, serialize=False)),
                ('nodaftar', models.CharField(max_length=40)),
                ('nomor_sku', models.CharField(max_length=100)),
                ('waktu', models.DateTimeField()),
                ('jenis', models.CharField(max_length=30)),
                ('toko', models.CharField(max_length=100, null=True)),
                ('nopaket', models.CharField(max_length=40, null=True)),
                ('akun', models.CharField(max_length=100)),
                ('stok_awal', models.IntegerField()),
                ('perubahan', models.IntegerField()),
                ('stokbaru', models.IntegerField()),
                ('stok_sebelumnya', models.IntegerField(null=True)),
                ('selisih', models.IntegerField()),
                ('urutan', models.IntegerField()),
            ],
            options={
                'db_table': 'v_kartu_stok',
                'managed': False,
                'indexes': [],
                'constraints': [],
            },
        ),
        migrations.RunPython(khusus_postgres, migrations.RunPython.noop),
        migrations.RunPython(buat_view, hapus_view),
    ]
