"""ORM models for Panel Logistik: one class per table in the 17-table ERD (docs/erd/erd.mmd).

Attribute and database names are the ERD names in lowercase (NomorPesanan ->
nomorpesanan), so SQL written with the ERD's names works in PostgreSQL without
quotes. tests.ErdTest compares every table, column, PK and FK with the ERD.

Lines marked "GUESS:" are decisions the ERD does not spell out. The team should
confirm or change them.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CASCADE, PROTECT, F, Q
from django.utils import timezone


# ---------- column helpers ----------

def teks(label, panjang=100, **kw):
    return models.CharField(label, max_length=panjang, **kw)


def opsional(label, panjang=100):
    return teks(label, panjang, blank=True, default="")


def uang(label, **kw):
    return models.DecimalField(label, max_digits=14, decimal_places=2, **kw)


def ukuran(label, **kw):
    """A weight or dimension, empty when nobody measured it."""
    return models.DecimalField(label, max_digits=10, decimal_places=2, null=True, blank=True, **kw)


def jumlah(label, **kw):
    return models.PositiveIntegerField(label, **kw)


def waktu(label):
    return models.DateTimeField(label, null=True, blank=True)


def fk(model, label, related_name, on_delete=PROTECT, db_column=None):
    return models.ForeignKey(model, on_delete=on_delete, db_column=db_column,
                             related_name=related_name, verbose_name=label)


def fk_rak(gudang, nama_rak, related_name, on_delete=PROTECT):
    """Link to RAK_AREA through its two-part key.

    A normal ForeignKey can't point at a composite key. This joins and enforces
    on_delete in Django; migration 0005 adds the real constraint in PostgreSQL.
    """
    return models.ForeignObject(
        RakArea, on_delete=on_delete, from_fields=[gudang, nama_rak], to_fields=["gudang", "nama_rak"],
        related_name=related_name, editable=False, verbose_name="Rak")


def _cek_rak(gudang_id, nama_rak, kolom):
    if gudang_id and nama_rak and not RakArea.objects.filter(gudang=gudang_id, nama_rak=nama_rak).exists():
        raise ValidationError({kolom: f"Rak {nama_rak} tidak ada di {gudang_id}."})


# ---------- Gudang ----------

class Gudang(models.Model):
    nama_gudang = teks("Nama Gudang", primary_key=True)
    alamat = models.TextField("Alamat")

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
    area_gudang = opsional("Area Gudang", 50)
    jenis_rak = opsional("Jenis Rak", 50)
    catatan = models.TextField("Catatan", blank=True, default="")

    class Meta:
        db_table = "rak_area"
        ordering = ["gudang", "nama_rak"]
        verbose_name = verbose_name_plural = "Rak Area"

    def __str__(self):
        return f"{self.nama_rak} @ {self.gudang_id}"


# ---------- Produk ----------

class KategoriSekunder(models.Model):
    secondary_category = teks("Kategori Sekunder", primary_key=True)
    primary_category = teks("Kategori Primer")

    class Meta:
        db_table = "kategori_sekunder"
        ordering = ["secondary_category"]
        verbose_name = verbose_name_plural = "Kategori Sekunder"

    def __str__(self):
        return self.secondary_category


class KategoriTersier(models.Model):
    tertiary_category = teks("Kategori Tersier", primary_key=True)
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

    sku_name = teks("SKU", primary_key=True)
    warehouse = fk(Gudang, "Gudang", "inventory", db_column="warehouse")
    shelf = teks("Rak", 50)
    rak = fk_rak("warehouse", "shelf", "inventory")
    tertiary_category = fk(KategoriTersier, "Kategori Tersier", "inventory", db_column="tertiary_category")
    image_url = models.URLField("URL Gambar", max_length=500, blank=True, default="")
    title = teks("Judul", 200)
    weight_g = ukuran("Berat (g)")
    length_cm = ukuran("Panjang (cm)")
    width_cm = ukuran("Lebar (cm)")
    height_cm = ukuran("Tinggi (cm)")
    on_hand = jumlah("On Hand", default=0)
    order_allocated = jumlah("Order Allocated", default=0)
    available_for_warehouse = models.GeneratedField(  # calculated by the database
        expression=F("on_hand") - F("order_allocated") - F("promo_reserved"),
        output_field=models.IntegerField(), db_persist=True, verbose_name="Available")
    promo_reserved = jumlah("Promo Reserved", default=0)
    on_the_way = jumlah("On The Way", default=0)
    stock_alert = jumlah("Stock Alert", default=0)
    forecasted_daily_sales = models.DecimalField(
        "Perkiraan Penjualan Harian", max_digits=10, decimal_places=2, default=0)
    # Calculated in save(): available stock / forecast. Empty without a forecast.
    est_available_days = models.IntegerField("Perkiraan Hari Tersedia", null=True, blank=True, editable=False)
    sales_status = teks("Status Penjualan", 20, choices=SALES_STATUS, default="Active")
    sku_type = teks("Tipe SKU", 20, choices=SKU_TYPE, default="Single SKU")
    note = models.TextField("Catatan", blank=True, default="")

    @property
    def tersedia(self):
        """Same as available_for_warehouse, but also right before the row is saved."""
        return self.on_hand - self.order_allocated - self.promo_reserved

    class Meta:
        db_table = "inventory_list"
        ordering = ["sku_name"]
        verbose_name = verbose_name_plural = "Inventory List"

    def clean(self):
        _cek_rak(self.warehouse_id, self.shelf, "shelf")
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


class RakSku(models.Model):
    pk = models.CompositePrimaryKey("gudang", "nama_rak", "sku_gudang")
    gudang = fk(Gudang, "Gudang", "rak_sku", CASCADE, db_column="gudang")
    nama_rak = teks("Nama Rak", 50)
    rak = fk_rak("gudang", "nama_rak", "rak_sku", CASCADE)
    sku_gudang = fk(InventoryList, "SKU Gudang", "rak_sku", CASCADE, db_column="sku_gudang")

    class Meta:
        db_table = "rak_sku"
        ordering = ["gudang", "nama_rak", "sku_gudang"]
        verbose_name = verbose_name_plural = "Rak SKU"

    def clean(self):
        _cek_rak(self.gudang_id, self.nama_rak, "nama_rak")

    def __str__(self):
        return f"{self.sku_gudang_id} di {self.nama_rak} @ {self.gudang_id}"


# ---------- Pembelian (inbound) ----------

class Pemasok(models.Model):
    pemasok = teks("Pemasok", primary_key=True)
    kontak = opsional("Kontak")
    nomor_telepon = opsional("Nomor Telepon", 30)

    class Meta:
        db_table = "pemasok"
        ordering = ["pemasok"]
        verbose_name = verbose_name_plural = "Pemasok"

    def __str__(self):
        return self.pemasok


class InboundProduct(models.Model):
    # The ERD has no link to INVENTORY_LIST: receiving matches the two by equal SKU code.
    nomor_sku = teks("Nomor SKU", primary_key=True)
    nama = teks("Nama", 200)
    tautan_gambar = models.URLField("Tautan Gambar", max_length=500, blank=True, default="")
    berat_g = ukuran("Berat (g)")
    panjang_cm = ukuran("Panjang (cm)")
    lebar_cm = ukuran("Lebar (cm)")
    tinggi_cm = ukuran("Tinggi (cm)")

    class Meta:
        db_table = "inbound_product"
        ordering = ["nomor_sku"]
        verbose_name = verbose_name_plural = "Produk Pembelian"

    def __str__(self):
        return f"{self.nomor_sku} - {self.nama}"


class InboundPembelian(models.Model):
    STATUS = [(s, s) for s in ("Dipesan", "Dikirim", "Diterima Sebagian", "Selesai", "Dibatalkan")]  # GUESS

    nomor_pembelian = teks("Nomor Pembelian", 50, primary_key=True)
    gudang_tujuan = fk(Gudang, "Gudang Tujuan", "pembelian", db_column="gudang_tujuan")
    pemasok = fk(Pemasok, "Pemasok", "pembelian", db_column="pemasok")
    nomor_pesanan_1688 = opsional("Nomor Pesanan 1688", 50)
    jumlah_barang = jumlah("Jumlah Barang", default=0)
    ongkos_kirim = uang("Ongkos Kirim", default=0)
    biaya_lainnya = uang("Biaya Lainnya", default=0)
    metode_pembayaran = opsional("Metode Pembayaran", 50)
    harga_total = uang("Harga Total", default=0)  # typed in: the ERD has no unit purchase price
    pembuat = opsional("Pembuat")
    petugas_pembelian = opsional("Petugas Pembelian")
    metode_pengiriman = opsional("Metode Pengiriman", 50)
    nomor_resi = opsional("Nomor Resi", 50)
    perkiraan_waktu_tiba = waktu("Perkiraan Waktu Tiba")
    waktu_konfirmasi = waktu("Waktu Konfirmasi")
    waktu_dikirim = waktu("Waktu Dikirim")
    waktu_diterima = waktu("Waktu Diterima")
    waktu_dibuat = models.DateTimeField("Waktu Dibuat", default=timezone.now)
    waktu_pemesanan_marketplace = waktu("Waktu Pemesanan Marketplace")
    catatan = models.TextField("Catatan", blank=True, default="")
    status = teks("Status", 20, choices=STATUS, default="Dipesan")

    class Meta:
        db_table = "inbound_pembelian"
        ordering = ["-waktu_dibuat", "nomor_pembelian"]
        verbose_name = verbose_name_plural = "Pembelian"

    def __str__(self):
        return self.nomor_pembelian


class InboundDetailPembelian(models.Model):
    pk = models.CompositePrimaryKey("nomor_pembelian", "nomor_sku")
    nomor_pembelian = fk(InboundPembelian, "Nomor Pembelian", "detail", CASCADE, db_column="nomor_pembelian")
    nomor_sku = fk(InboundProduct, "Nomor SKU", "detail", db_column="nomor_sku")
    jumlah_pembelian = jumlah("Jumlah Pembelian")
    biaya_dibagi_tunggal = uang("Biaya Dibagi (per unit)", default=0)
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

    nama_toko = teks("Nama Toko", primary_key=True)
    marketplace = teks("Marketplace", 30, choices=MARKETPLACE)

    class Meta:
        db_table = "toko_marketplace"
        ordering = ["nama_toko"]
        verbose_name = verbose_name_plural = "Toko Marketplace"

    def __str__(self):
        return f"{self.nama_toko} ({self.marketplace})"


class ProdukMarketplace(models.Model):
    productid = teks("Product ID", 50, primary_key=True)
    namaproduk = teks("Nama Produk", 200)
    kategori = opsional("Kategori")

    class Meta:
        db_table = "produk_marketplace"
        ordering = ["productid"]
        verbose_name = verbose_name_plural = "Produk Marketplace"

    def __str__(self):
        return f"{self.productid} - {self.namaproduk}"


class OutboundPesanan(models.Model):
    STATUS = [(s, s) for s in ("Baru", "Diproses", "Menunggu Pickup", "Sudah Dikirim", "Selesai",  # GUESS
                                "Dibatalkan")]

    nomorpesanan = teks("Nomor Pesanan", 50, primary_key=True)
    namatoko = fk(TokoMarketplace, "Toko", "pesanan", db_column="namatoko")
    statuspesanan = teks("Status Pesanan", 20, choices=STATUS, default="Baru")
    waktupesanan = models.DateTimeField("Waktu Pesanan", default=timezone.now)
    namapembeli = teks("Nama Pembeli")
    voucher = uang("Voucher", default=0)
    totalpesanan = uang("Total Pesanan", default=0)  # typed in: the amount the marketplace reports
    metode_pembayaran = opsional("Metode Pembayaran", 50)

    class Meta:
        db_table = "outbound_pesanan"
        ordering = ["-waktupesanan", "nomorpesanan"]
        verbose_name = verbose_name_plural = "Pesanan"

    def __str__(self):
        return self.nomorpesanan


class OutboundDetailPesanan(models.Model):
    pk = models.CompositePrimaryKey("nomorpesanan", "skugudang")
    nomorpesanan = fk(OutboundPesanan, "Nomor Pesanan", "detail", CASCADE, db_column="nomorpesanan")
    skugudang = fk(InventoryList, "SKU Gudang", "detail_pesanan", db_column="skugudang")
    jumlah = jumlah("Jumlah")
    hargasatuan = uang("Harga Satuan")
    subtotal_produk = models.GeneratedField(  # calculated by the database
        expression=F("jumlah") * F("hargasatuan"),
        output_field=models.DecimalField(max_digits=14, decimal_places=2), db_persist=True,
        verbose_name="Subtotal Produk")
    productid = fk(ProdukMarketplace, "Produk Marketplace", "detail_pesanan", db_column="productid")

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

class RiwayatStokSku(models.Model):
    nomor_sku = teks("Nomor SKU", primary_key=True)
    nomorrak = teks("Nomor Rak", 50)
    gudang = fk(Gudang, "Gudang", "riwayat_sku", db_column="gudang")
    rak = fk_rak("gudang", "nomorrak", "riwayat_sku")
    judul_sku = teks("Judul SKU", 200)

    class Meta:
        db_table = "riwayat_stok_sku"
        ordering = ["nomor_sku"]
        verbose_name = verbose_name_plural = "Riwayat Stok SKU"

    def clean(self):
        _cek_rak(self.gudang_id, self.nomorrak, "nomorrak")

    def __str__(self):
        return f"{self.nomor_sku} - {self.judul_sku}"


class RiwayatStokMarketplace(models.Model):
    nodaftar = teks("No. Daftar", 50, primary_key=True)
    # Empty for an entry that isn't a sale, e.g. a Pembelian.
    nama_toko_marketplace = models.ForeignKey(
        TokoMarketplace, PROTECT, db_column="nama_toko_marketplace", related_name="riwayat", verbose_name="Toko",
        null=True, blank=True)
    nopaket = opsional("No. Paket", 50)
    akun = opsional("Akun", 150)
    jenis = teks("Jenis", 30, default="Penjualan")

    class Meta:
        db_table = "riwayat_stok_marketplace"
        ordering = ["-nodaftar"]
        verbose_name = verbose_name_plural = "Riwayat Stok Marketplace"

    def __str__(self):
        return f"{self.nodaftar} {self.jenis}"


class RiwayatStokDetail(models.Model):
    pk = models.CompositePrimaryKey("nodaftar", "nomor_sku")
    nodaftar = fk(RiwayatStokMarketplace, "No. Daftar", "detail", CASCADE, db_column="nodaftar")
    nomor_sku = fk(RiwayatStokSku, "Nomor SKU", "detail", db_column="nomor_sku")
    stok_awal = models.IntegerField("Stok Awal")
    perubahan = models.IntegerField("Perubahan")
    stokbaru = models.GeneratedField(  # calculated by the database
        expression=F("stok_awal") + F("perubahan"), output_field=models.IntegerField(), db_persist=True,
        verbose_name="Stok Baru")
    waktu = models.DateTimeField("Waktu", default=timezone.now)

    class Meta:
        db_table = "riwayat_stok_detail"
        ordering = ["-waktu", "nodaftar", "nomor_sku"]
        verbose_name = verbose_name_plural = "Riwayat Stok Detail"

    def __str__(self):
        return f"{self.nodaftar_id} / {self.nomor_sku_id}"


# ---------- Views (read only) ----------
# Calculated by the database from the tables above; migration 0006 holds the SQL.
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
    pk = models.CompositePrimaryKey("nodaftar", "nomor_sku")
    nodaftar = models.CharField(max_length=50)
    nomor_sku = models.CharField(max_length=100)
    waktu = models.DateTimeField()
    jenis = models.CharField(max_length=30)
    toko = models.CharField(max_length=100, null=True)  # empty for a purchase
    nopaket = models.CharField(max_length=50)
    akun = models.CharField(max_length=150)
    stok_awal = models.IntegerField()
    perubahan = models.IntegerField()
    stokbaru = models.IntegerField()
    stok_sebelumnya = models.IntegerField(null=True)  # empty on the first line
    selisih = models.IntegerField()       # units that changed in between without a history line
    urutan = models.IntegerField()        # 1 = newest

    class Meta:
        managed = False
        db_table = "v_kartu_stok"
