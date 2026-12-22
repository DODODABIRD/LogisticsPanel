"""ORM models for Panel Logistik: one class per table in the 15-table ERD (docs/erd/erd.mmd).

Attribute and database names are the ERD names in lowercase (NomorPesanan ->
nomorpesanan), so SQL written with the ERD's names works in PostgreSQL without
quotes. tests.ErdTest compares every table, column, PK and FK with the ERD.

Lines marked "GUESS:" are decisions the ERD does not spell out. The team should
confirm or change them.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CASCADE, PROTECT, Q
from django.utils import timezone


# ---------- column helpers ----------

def teks(label, panjang=100, **kw):
    return models.CharField(label, max_length=panjang, **kw)


def opsional(label, panjang=100):
    return teks(label, panjang, blank=True, default="")


def uang(label, **kw):
    return models.DecimalField(label, max_digits=19, decimal_places=2, **kw)


def rupiah(label, **kw):
    """Whole Rupiah (INT in the ERD)."""
    return models.IntegerField(label, default=0, **kw)


def ukuran(label, **kw):
    """A weight or dimension; 0 when nobody measured it."""
    return models.DecimalField(label, max_digits=19, decimal_places=2, default=0, **kw)


def catatan(label, panjang=255):
    """Optional text that may be NULL in the database."""
    return models.CharField(label, max_length=panjang, null=True, blank=True)


def jumlah(label, **kw):
    return models.PositiveIntegerField(label, **kw)


def waktu(label):
    """A NOT NULL time; starts as now and the purchase actions overwrite it."""
    return models.DateTimeField(label, default=timezone.now)


def fk(model, label, related_name, on_delete=PROTECT, db_column=None):
    return models.ForeignKey(model, on_delete=on_delete, db_column=db_column,
                             related_name=related_name, verbose_name=label)


def fk_rak(gudang, nama_rak, related_name, on_delete=PROTECT):
    """Link to RAK_AREA through its two-part key.

    A normal ForeignKey can't point at a composite key. This joins and enforces
    on_delete in Django; migration 0008 adds the real constraint in PostgreSQL.
    """
    return models.ForeignObject(
        RakArea, on_delete=on_delete, from_fields=[gudang, nama_rak], to_fields=["gudang", "nama_rak"],
        related_name=related_name, editable=False, verbose_name="Rak")


def fk_peristiwa(nodaftar, jenis, related_name, on_delete=CASCADE):
    """Link to PERISTIWA_STOK through its two-part key (same idea as fk_rak)."""
    return models.ForeignObject(
        PeristiwaStok, on_delete=on_delete, from_fields=[nodaftar, jenis], to_fields=["nodaftar", "jenis"],
        related_name=related_name, editable=False, verbose_name="Peristiwa Stok")


def _cek_rak(gudang_id, nama_rak, kolom):
    if gudang_id and nama_rak and not RakArea.objects.filter(gudang=gudang_id, nama_rak=nama_rak).exists():
        raise ValidationError({kolom: f"Rak {nama_rak} tidak ada di {gudang_id}."})


# ---------- Gudang ----------

class Gudang(models.Model):
    nama_gudang = teks("Nama Gudang", 50, primary_key=True)
    alamat = catatan("Alamat")

    class Meta:
        db_table = "gudang"
        ordering = ["nama_gudang"]
        verbose_name = verbose_name_plural = "Gudang"

    def __str__(self):
        return self.nama_gudang


class RakArea(models.Model):
    pk = models.CompositePrimaryKey("gudang", "nama_rak")
    gudang = fk(Gudang, "Gudang", "rak_area", db_column="gudang")
    nama_rak = teks("Nama Rak", 50)
    area_gudang = opsional("Area Gudang", 100)
    jenis_rak = opsional("Jenis Rak", 100)
    catatan = opsional("Catatan", 255)

    class Meta:
        db_table = "rak_area"
        ordering = ["gudang", "nama_rak"]
        verbose_name = verbose_name_plural = "Rak Area"

    def __str__(self):
        return f"{self.nama_rak} @ {self.gudang_id}"


# ---------- Produk ----------

class KategoriSekunder(models.Model):
    secondary_category = teks("Kategori Sekunder", 50, primary_key=True)
    primary_category = teks("Kategori Primer", 50)

    class Meta:
        db_table = "kategori_sekunder"
        ordering = ["secondary_category"]
        verbose_name = verbose_name_plural = "Kategori Sekunder"

    def __str__(self):
        return self.secondary_category


class KategoriTersier(models.Model):
    tertiary_category = teks("Kategori Tersier", 50, primary_key=True)
    secondary_category = fk(KategoriSekunder, "Kategori Sekunder", "tersier", db_column="secondary_category")

    class Meta:
        db_table = "kategori_tersier"
        ordering = ["tertiary_category"]
        verbose_name = verbose_name_plural = "Kategori Tersier"

    def __str__(self):
        return self.tertiary_category


class InventoryList(models.Model):
    SALES_STATUS = [(s, s) for s in ("Active", "Laris", "Lambat", "Tidak Dijual")]  # GUESS, except Active
    SKU_TYPE = [(s, s) for s in ("Single SKU", "Variasi")]  # GUESS, except Single SKU
    # Not columns: the ERD has no calculated columns. name -> label shown in the panel.
    TURUNAN = {"available_for_warehouse": "Available"}

    sku_name = teks("SKU", 100, primary_key=True)
    # The ERD links INVENTORY_LIST to RAK_AREA only (Warehouse + Shelf), not to GUDANG on its own.
    warehouse = teks("Gudang", 50)
    shelf = teks("Rak", 50)
    rak = fk_rak("warehouse", "shelf", "inventory")
    tertiary_category = fk(KategoriTersier, "Kategori Tersier", "inventory", db_column="tertiary_category")
    image_url = models.URLField("URL Gambar", max_length=255, blank=True, default="")
    title = teks("Judul", 255)
    weight_g = ukuran("Berat (g)")
    length_cm = ukuran("Panjang (cm)")
    width_cm = ukuran("Lebar (cm)")
    height_cm = ukuran("Tinggi (cm)")
    on_hand = jumlah("On Hand", default=0)
    order_allocated = jumlah("Order Allocated", default=0)
    promo_reserved = jumlah("Promo Reserved", default=0)
    on_the_way = jumlah("On The Way", default=0)
    stock_alert = jumlah("Stock Alert", default=0)
    forecasted_daily_sales = uang("Perkiraan Penjualan Harian", default=0)
    # Calculated in save(): available stock / forecast. Empty without a forecast.
    est_available_days = models.IntegerField("Perkiraan Hari Tersedia", null=True, blank=True, editable=False)
    sales_status = teks("Status Penjualan", 30, choices=SALES_STATUS, default="Active")
    sku_type = teks("Tipe SKU", 30, choices=SKU_TYPE, default="Single SKU")
    note = catatan("Catatan")

    @property
    def available_for_warehouse(self):
        """On Hand - Order Allocated - Promo Reserved. Not stored: the ERD has no such column."""
        return self.on_hand - self.order_allocated - self.promo_reserved

    tersedia = available_for_warehouse

    class Meta:
        db_table = "inventory_list"
        ordering = ["sku_name"]
        verbose_name = verbose_name_plural = "Inventory List"

    def clean(self):
        _cek_rak(self.warehouse, self.shelf, "shelf")
        if None not in (self.on_hand, self.promo_reserved) and self.tersedia < 0:
            raise ValidationError(
                f"Order Allocated ({self.order_allocated}) + Promo Reserved tidak boleh melebihi On Hand.")
        if self.forecasted_daily_sales is not None and self.forecasted_daily_sales < 0:
            raise ValidationError({"forecasted_daily_sales": "Tidak boleh negatif."})

    def save(self, *args, update_fields=None, **kw):
        laju = Decimal(str(self.forecasted_daily_sales))
        self.est_available_days = int(max(self.tersedia, 0) / laju) if laju > 0 else None
        if update_fields is not None:
            update_fields = {*update_fields, "est_available_days"}
        super().save(*args, update_fields=update_fields, **kw)

    def __str__(self):
        return f"{self.sku_name} - {self.title}"


# ---------- Pembelian (inbound) ----------

class Pemasok(models.Model):
    pemasok = teks("Pemasok", 100, primary_key=True)
    kontak = opsional("Kontak", 100)
    nomor_telepon = opsional("Nomor Telepon", 30)

    class Meta:
        db_table = "pemasok"
        ordering = ["pemasok"]
        verbose_name = verbose_name_plural = "Pemasok"

    def __str__(self):
        return self.pemasok


class InboundPembelian(models.Model):
    STATUS = [(s, s) for s in ("Dipesan", "Dikirim", "Diterima Sebagian", "Selesai", "Dibatalkan")]  # GUESS

    nomor_pembelian = teks("Nomor Pembelian", 30, primary_key=True)
    gudang_tujuan = fk(Gudang, "Gudang Tujuan", "pembelian", db_column="gudang_tujuan")
    pemasok = fk(Pemasok, "Pemasok", "pembelian", db_column="pemasok")
    nomor_pesanan_1688 = catatan("Nomor Pesanan 1688", 40)
    jumlah_barang = jumlah("Jumlah Barang", default=0)
    ongkos_kirim = rupiah("Ongkos Kirim")
    biaya_lainnya = rupiah("Biaya Lainnya")
    metode_pembayaran = opsional("Metode Pembayaran", 50)
    harga_total = rupiah("Harga Total")  # typed in: the ERD has no unit purchase price
    pembuat = opsional("Pembuat", 100)
    petugas_pembelian = opsional("Petugas Pembelian", 100)
    metode_pengiriman = opsional("Metode Pengiriman", 50)
    nomor_resi = opsional("Nomor Resi", 50)
    perkiraan_waktu_tiba = waktu("Perkiraan Waktu Tiba")
    waktu_konfirmasi = waktu("Waktu Konfirmasi")
    waktu_dikirim = waktu("Waktu Dikirim")
    waktu_diterima = waktu("Waktu Diterima")
    waktu_dibuat = waktu("Waktu Dibuat")
    waktu_pemesanan_marketplace = waktu("Waktu Pemesanan Marketplace")
    catatan = catatan("Catatan")
    status_pembelian = teks("Status", 30, choices=STATUS, default="Dipesan")

    class Meta:
        db_table = "inbound_pembelian"
        ordering = ["-waktu_dibuat", "nomor_pembelian"]
        verbose_name = verbose_name_plural = "Pembelian"

    def __str__(self):
        return self.nomor_pembelian


class InboundDetailPembelian(models.Model):
    pk = models.CompositePrimaryKey("nomor_pembelian", "nomor_sku")
    nomor_pembelian = fk(InboundPembelian, "Nomor Pembelian", "detail", CASCADE, db_column="nomor_pembelian")
    nomor_sku = fk(InventoryList, "Nomor SKU", "detail_pembelian", db_column="nomor_sku")
    jumlah_pembelian = jumlah("Jumlah Pembelian")
    biaya_dibagi_tunggal = rupiah("Biaya Dibagi (per unit)")
    # GUESS: "penerimaan" counts every unit that arrived, "diterima" the units accepted into stock.
    # The team's data (insertgroup4.sql) holds Rupiah in "penerimaan" and more units accepted than
    # bought, so the database can't check these two. services.terima still does.
    jumlah_diterima = jumlah("Jumlah Diterima (masuk stok)", default=0)
    jumlah_penerimaan_pembelian = jumlah("Jumlah Penerimaan (tiba)", default=0)

    class Meta:
        db_table = "inbound_detail_pembelian"
        ordering = ["nomor_pembelian", "nomor_sku"]
        verbose_name = verbose_name_plural = "Detail Pembelian"
        constraints = [
            models.CheckConstraint(condition=Q(jumlah_pembelian__gt=0), name="pembelian_jumlah_positif",
                                   violation_error_message="Jumlah pembelian harus lebih dari 0."),
        ]

    def __str__(self):
        return f"{self.nomor_pembelian_id} / {self.nomor_sku_id}"


# ---------- Penjualan (outbound) ----------

class TokoMarketplace(models.Model):
    MARKETPLACE = [(s, s) for s in ("Shopee", "Tokopedia", "TikTok", "Lazada")]  # GUESS

    idtoko = teks("ID Toko", 10, primary_key=True)
    nama_toko = teks("Nama Toko", 100)
    marketplace = teks("Marketplace", 50, choices=MARKETPLACE)

    class Meta:
        db_table = "toko_marketplace"
        ordering = ["idtoko"]
        verbose_name = verbose_name_plural = "Toko Marketplace"

    def __str__(self):
        return f"{self.nama_toko} ({self.marketplace})"


class ProdukMarketplace(models.Model):
    productid = teks("Product ID", 40, primary_key=True)
    namaproduk = teks("Nama Produk", 255)
    kategori = opsional("Kategori", 100)

    class Meta:
        db_table = "produk_marketplace"
        ordering = ["productid"]
        verbose_name = verbose_name_plural = "Produk Marketplace"

    def __str__(self):
        return f"{self.productid} - {self.namaproduk}"


class OutboundPesanan(models.Model):
    STATUS = [(s, s) for s in ("Baru", "Diproses", "Menunggu Pickup", "Sudah Dikirim", "Selesai",  # GUESS
                                "Dibatalkan")]

    nomorpesanan = teks("Nomor Pesanan", 40, primary_key=True)
    toko = fk(TokoMarketplace, "Toko", "pesanan", db_column="idtoko")
    statuspesanan = teks("Status Pesanan", 50, choices=STATUS, default="Baru")
    waktupesanan = models.DateTimeField("Waktu Pesanan", default=timezone.now)
    namapembeli = teks("Nama Pembeli", 100)
    voucher = uang("Voucher", default=0)
    totalpesanan = rupiah("Total Pesanan")  # typed in: the amount the marketplace reports
    metode_pembayaran = opsional("Metode Pembayaran", 50)

    class Meta:
        db_table = "outbound_pesanan"
        ordering = ["-waktupesanan", "nomorpesanan"]
        verbose_name = verbose_name_plural = "Pesanan"

    def __str__(self):
        return self.nomorpesanan


class OutboundDetailPesanan(models.Model):
    pk = models.CompositePrimaryKey("nomorpesanan", "skugudang")
    TURUNAN = {"subtotal_produk": "Subtotal Produk"}  # not a column: Jumlah x Harga Satuan

    nomorpesanan = fk(OutboundPesanan, "Nomor Pesanan", "detail", CASCADE, db_column="nomorpesanan")
    skugudang = fk(InventoryList, "SKU Gudang", "detail_pesanan", db_column="skugudang")
    jumlah = jumlah("Jumlah")
    hargasatuan = uang("Harga Satuan")
    productid = fk(ProdukMarketplace, "Produk Marketplace", "detail_pesanan", db_column="productid")

    @property
    def subtotal_produk(self):
        return self.jumlah * self.hargasatuan

    class Meta:
        db_table = "outbound_detail_pesanan"
        ordering = ["nomorpesanan", "skugudang"]
        verbose_name = verbose_name_plural = "Detail Pesanan"
        constraints = [
            models.CheckConstraint(condition=Q(jumlah__gt=0), name="pesanan_jumlah_positif",
                                   violation_error_message="Jumlah harus lebih dari 0."),
        ]

    def __str__(self):
        return f"{self.nomorpesanan_id} / {self.skugudang_id}"


# ---------- Riwayat stok ----------

class RiwayatStokMarketplace(models.Model):
    nodaftar = teks("No. Daftar", 40, primary_key=True)
    # Empty for an entry that isn't a sale, e.g. a Pembelian.
    nopaket = catatan("No. Paket", 40)
    toko = models.ForeignKey(
        TokoMarketplace, PROTECT, db_column="idtoko", related_name="riwayat", verbose_name="Toko",
        null=True, blank=True)

    class Meta:
        db_table = "riwayat_stok_marketplace"
        ordering = ["-nodaftar"]
        verbose_name = verbose_name_plural = "Riwayat Stok Marketplace"

    def __str__(self):
        return self.nodaftar


class PeristiwaStok(models.Model):
    JENIS = [(s, s) for s in ("Penjualan", "Pembelian")]  # GUESS: the two kinds in the team's data

    pk = models.CompositePrimaryKey("nodaftar", "jenis")
    nodaftar = fk(RiwayatStokMarketplace, "No. Daftar", "peristiwa", CASCADE, db_column="nodaftar")
    jenis = teks("Jenis", 30, choices=JENIS, default="Penjualan")
    akun = teks("Akun", 100)

    class Meta:
        db_table = "peristiwa_stok"
        ordering = ["-nodaftar", "jenis"]
        verbose_name = verbose_name_plural = "Peristiwa Stok"

    def __str__(self):
        return f"{self.nodaftar_id} {self.jenis}"


class RiwayatStokDetail(models.Model):
    pk = models.CompositePrimaryKey("nodaftar", "jenis", "nomor_sku")
    TURUNAN = {"stokbaru": "Stok Baru"}  # not a column: Stok Awal + Perubahan

    nodaftar = teks("No. Daftar", 40)
    jenis = teks("Jenis", 30)
    peristiwa = fk_peristiwa("nodaftar", "jenis", "detail")
    nomor_sku = fk(InventoryList, "Nomor SKU", "riwayat", db_column="nomor_sku")
    stok_awal = models.IntegerField("Stok Awal")
    perubahan = models.IntegerField("Perubahan")
    waktu = models.DateTimeField("Waktu", default=timezone.now)

    @property
    def stokbaru(self):
        return self.stok_awal + self.perubahan

    class Meta:
        db_table = "riwayat_stok_detail"
        ordering = ["-waktu", "nodaftar", "jenis", "nomor_sku"]
        verbose_name = verbose_name_plural = "Riwayat Stok Detail"

    def clean(self):
        if self.nodaftar and self.jenis and not PeristiwaStok.objects.filter(
                nodaftar=self.nodaftar, jenis=self.jenis).exists():
            raise ValidationError(f"Peristiwa Stok {self.nodaftar} / {self.jenis} tidak ada.")

    def __str__(self):
        return f"{self.nodaftar} {self.jenis} / {self.nomor_sku_id}"


# ---------- Views (read only) ----------
# Calculated by the database from the tables above; migration 0008 holds the SQL.
# They are not ERD tables, so they are not in registry.TABLES.

class SaranPembelian(models.Model):
    """One SKU with how many units to buy. Rules: .scratch/fitur-demo/spec.md"""
    sku = models.OneToOneField(InventoryList, models.DO_NOTHING, primary_key=True, db_column="sku", related_name="+")
    available = models.IntegerField()
    on_the_way = models.IntegerField()
    dipesan = models.IntegerField()       # bought, not shipped yet
    menunggu = models.IntegerField()      # in orders that are still Baru
    terjual = models.IntegerField()       # last 30 days
    stock_alert = models.IntegerField()
    posisi = models.IntegerField()
    titik_pesan = models.IntegerField()
    target = models.IntegerField()
    saran = models.IntegerField()
    pemasok = models.CharField(max_length=100, null=True)

    class Meta:
        managed = False
        db_table = "v_saran_pembelian"


class KartuStok(models.Model):
    """One stock history line, compared with the line before it of the same SKU."""
    pk = models.CompositePrimaryKey("nodaftar", "jenis", "nomor_sku")
    nodaftar = models.CharField(max_length=40)
    nomor_sku = models.CharField(max_length=100)
    waktu = models.DateTimeField()
    jenis = models.CharField(max_length=30)
    toko = models.CharField(max_length=100, null=True)  # empty for a purchase
    nopaket = models.CharField(max_length=40, null=True)
    akun = models.CharField(max_length=100)
    stok_awal = models.IntegerField()
    perubahan = models.IntegerField()
    stokbaru = models.IntegerField()
    stok_sebelumnya = models.IntegerField(null=True)  # empty on the first line
    selisih = models.IntegerField()       # units that changed in between without a history line
    urutan = models.IntegerField()        # 1 = newest

    class Meta:
        managed = False
        db_table = "v_kartu_stok"
