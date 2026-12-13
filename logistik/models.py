"""ORM models for the Logistic Panel (fulfillment / 3PL).

One class per table in the 12-table ERD (docs/erd/erd.mmd).
docs/erd/erd-vs-models.md records the column-by-column comparison.
Table and column names match the ERD exactly, so the ERD and the real database
line up 1:1 for the Day 7 audit.

Lines marked "GUESS:" are decisions the ERD does not spell out. The team
(Orlando + Celestyne) should confirm or change them at schema freeze.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models


class Seller(models.Model):
    id_seller = models.CharField("ID Seller", max_length=20, primary_key=True)
    nama_bisnis = models.CharField("Nama Bisnis", max_length=100)
    email = models.EmailField("Email", unique=True)
    no_hp = models.CharField("No. HP", max_length=20)
    # saldo_deposit is NOT stored (it was removed in the corrected ERD because it
    # can be derived): it is the sum of this seller's MUTASI_TAGIHAN rows, i.e.
    # its own top-ups plus the fees charged on its Pesanan.

    def mutasi_semua(self):
        return MutasiTagihan.objects.filter(
            models.Q(seller=self) | models.Q(pesanan__toko__seller=self))

    @property
    def saldo_deposit(self):
        return self.mutasi_semua().aggregate(s=models.Sum("nominal"))["s"] or Decimal("0")

    class Meta:
        db_table = "seller"
        ordering = ["id_seller"]
        verbose_name = "Seller"
        verbose_name_plural = "Seller"

    def __str__(self):
        return f"{self.id_seller} - {self.nama_bisnis}"


class TokoIntegrasi(models.Model):
    PLATFORM = [
        ("Shopee", "Shopee"),
        ("Tokopedia", "Tokopedia"),
        ("TikTok Shop", "TikTok Shop"),
        ("Lazada", "Lazada"),
    ]  # GUESS: platform list
    STATUS = [("Terhubung", "Terhubung"), ("Terputus", "Terputus")]  # GUESS

    id_toko = models.CharField("ID Toko", max_length=20, primary_key=True)
    seller = models.ForeignKey(
        Seller, on_delete=models.CASCADE, db_column="id_seller",
        related_name="toko", verbose_name="Seller",
    )
    platform = models.CharField("Platform", max_length=30, choices=PLATFORM)
    nama_toko = models.CharField("Nama Toko", max_length=100)
    api_token = models.CharField("API Token", max_length=255)
    status_koneksi = models.CharField(
        "Status Koneksi", max_length=20, choices=STATUS, default="Terhubung"
    )

    class Meta:
        db_table = "toko_integrasi"
        ordering = ["id_toko"]
        verbose_name = "Toko Integrasi"
        verbose_name_plural = "Toko Integrasi"

    def __str__(self):
        return f"{self.nama_toko} ({self.platform})"


class Gudang(models.Model):
    id_gudang = models.CharField("ID Gudang", max_length=20, primary_key=True)
    nama_gudang = models.CharField("Nama Gudang", max_length=100)
    kota = models.CharField("Kota", max_length=50)
    alamat_lengkap = models.TextField("Alamat Lengkap")
    kapasitas_rak = models.PositiveIntegerField("Kapasitas Rak")

    class Meta:
        db_table = "gudang"
        ordering = ["id_gudang"]
        verbose_name = "Gudang"
        verbose_name_plural = "Gudang"

    def __str__(self):
        return f"{self.nama_gudang} ({self.kota})"


class Produk(models.Model):
    id_produk = models.CharField("ID Produk", max_length=20, primary_key=True)
    seller = models.ForeignKey(
        Seller, on_delete=models.CASCADE, db_column="id_seller",
        related_name="produk", verbose_name="Seller",
    )
    sku_kode = models.CharField("Kode SKU", max_length=50)
    nama_produk = models.CharField("Nama Produk", max_length=150)
    berat_gram = models.PositiveIntegerField("Berat (gram)")
    panjang_cm = models.PositiveIntegerField("Panjang (cm)")
    lebar_cm = models.PositiveIntegerField("Lebar (cm)")
    tinggi_cm = models.PositiveIntegerField("Tinggi (cm)")
    kategori = models.CharField("Kategori", max_length=50)
    is_bundling = models.BooleanField("Produk Bundling?", default=False)

    class Meta:
        db_table = "produk"
        ordering = ["id_produk"]
        verbose_name = "Produk"
        verbose_name_plural = "Produk"
        constraints = [
            models.UniqueConstraint(fields=["seller", "sku_kode"], name="uniq_sku_per_seller")
        ]

    def clean(self):
        # ERD: a bundling Produk has no INVENTARIS or DETAIL_INBOUND rows; its stock
        # comes from its KOMPONEN_BUNDLE components.
        if not self._state.adding:
            if self.is_bundling and (self.inventaris.exists() or self.detail_inbound.exists()):
                raise ValidationError(
                    "Produk ini masih punya Inventaris atau Detail Inbound, jadi tidak bisa dijadikan bundling.")
            if not self.is_bundling and self.komponen.exists():
                raise ValidationError(
                    "Produk ini masih punya Komponen Bundle, jadi harus tetap bundling.")

    def __str__(self):
        return f"{self.sku_kode} - {self.nama_produk}"


def _tolak_bundling(produk):
    if produk is not None and produk.is_bundling:
        raise ValidationError({"produk": "Produk bundling tidak punya stok sendiri; pakai produk komponennya."})


class KomponenBundle(models.Model):
    """One component of a bundling Produk: how many units go into 1 bundle."""
    pk = models.CompositePrimaryKey("bundle", "komponen")
    bundle = models.ForeignKey(
        Produk, on_delete=models.CASCADE, db_column="id_bundle",
        related_name="komponen", verbose_name="Produk Bundle",
    )
    komponen = models.ForeignKey(
        Produk, on_delete=models.PROTECT, db_column="id_komponen",
        related_name="dipakai_di_bundle", verbose_name="Produk Komponen",
    )
    qty = models.PositiveIntegerField("Qty per Bundle")

    class Meta:
        db_table = "komponen_bundle"
        ordering = ["bundle", "komponen"]
        verbose_name = "Komponen Bundle"
        verbose_name_plural = "Komponen Bundle"
        constraints = [
            models.CheckConstraint(condition=models.Q(qty__gt=0), name="komponen_qty_positif")
        ]

    def clean(self):
        errors = {}
        bundle = self.bundle if self.bundle_id else None
        komponen = self.komponen if self.komponen_id else None
        if bundle and not bundle.is_bundling:
            errors["bundle"] = "Produk bundle harus produk bundling."
        if komponen and komponen.is_bundling:
            errors["komponen"] = "Komponen tidak boleh produk bundling."
        if bundle and komponen and bundle.seller_id != komponen.seller_id:  # GUESS: same seller
            errors["komponen"] = "Komponen harus milik seller yang sama dengan bundle."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.bundle_id} ← {self.komponen_id} x{self.qty}"


class Inventaris(models.Model):
    id_inventaris = models.CharField("ID Inventaris", max_length=20, primary_key=True)
    gudang = models.ForeignKey(
        Gudang, on_delete=models.CASCADE, db_column="id_gudang",
        related_name="inventaris", verbose_name="Gudang",
    )
    produk = models.ForeignKey(
        Produk, on_delete=models.CASCADE, db_column="id_produk",
        related_name="inventaris", verbose_name="Produk",
    )
    stok_fisik = models.PositiveIntegerField("Stok Fisik", default=0)
    stok_booked = models.PositiveIntegerField("Stok Booked", default=0)

    @property
    def stok_siap_jual(self):
        # Derived, not stored (removed from the corrected ERD).
        return self.stok_fisik - self.stok_booked

    class Meta:
        db_table = "inventaris"
        ordering = ["id_inventaris"]
        verbose_name = "Inventaris"
        verbose_name_plural = "Inventaris"
        constraints = [
            models.UniqueConstraint(fields=["gudang", "produk"], name="uniq_produk_per_gudang")
        ]

    def clean(self):
        _tolak_bundling(self.produk if self.produk_id else None)
        if self.stok_booked is not None and self.stok_fisik is not None \
                and self.stok_booked > self.stok_fisik:
            raise ValidationError("Stok booked tidak boleh melebihi stok fisik.")

    def __str__(self):
        return f"{self.produk} @ {self.gudang}"


class Inbound(models.Model):
    STATUS = [
        ("Dikirim", "Dikirim"),
        ("Diterima", "Diterima"),
        ("QC Selesai", "QC Selesai"),
        ("Dibatalkan", "Dibatalkan"),
    ]  # GUESS

    id_inbound = models.CharField("ID Inbound", max_length=20, primary_key=True)
    seller = models.ForeignKey(
        Seller, on_delete=models.CASCADE, db_column="id_seller",
        related_name="inbound", verbose_name="Seller",
    )
    gudang = models.ForeignKey(
        Gudang, on_delete=models.PROTECT, db_column="id_gudang",
        related_name="inbound", verbose_name="Gudang",
    )
    tanggal_kirim = models.DateField("Tanggal Kirim")
    tanggal_diterima = models.DateField("Tanggal Diterima", null=True, blank=True)
    status_inbound = models.CharField("Status Inbound", max_length=20, choices=STATUS, default="Dikirim")

    class Meta:
        db_table = "inbound"
        ordering = ["-tanggal_kirim", "id_inbound"]
        verbose_name = "Inbound"
        verbose_name_plural = "Inbound"

    def clean(self):
        if self.tanggal_diterima and self.tanggal_kirim and self.tanggal_diterima < self.tanggal_kirim:
            raise ValidationError("Tanggal diterima tidak boleh sebelum tanggal kirim.")

    def __str__(self):
        return self.id_inbound


class DetailInbound(models.Model):
    id_detail_inbound = models.CharField("ID Detail Inbound", max_length=20, primary_key=True)
    inbound = models.ForeignKey(
        Inbound, on_delete=models.CASCADE, db_column="id_inbound",
        related_name="detail", verbose_name="Inbound",
    )
    produk = models.ForeignKey(
        Produk, on_delete=models.PROTECT, db_column="id_produk",
        related_name="detail_inbound", verbose_name="Produk",
    )
    jumlah_dikirim = models.PositiveIntegerField("Jumlah Dikirim")
    jumlah_lolos_qc = models.PositiveIntegerField("Jumlah Lolos QC", default=0)
    jumlah_rusak = models.PositiveIntegerField("Jumlah Rusak", default=0)

    class Meta:
        db_table = "detail_inbound"
        ordering = ["id_detail_inbound"]
        verbose_name = "Detail Inbound"
        verbose_name_plural = "Detail Inbound"
        constraints = [
            models.UniqueConstraint(fields=["inbound", "produk"], name="uniq_produk_per_inbound")
        ]

    def clean(self):
        _tolak_bundling(self.produk if self.produk_id else None)
        # GUESS: lolos QC + rusak must not exceed what was sent
        if None not in (self.jumlah_dikirim, self.jumlah_lolos_qc, self.jumlah_rusak) \
                and self.jumlah_lolos_qc + self.jumlah_rusak > self.jumlah_dikirim:
            raise ValidationError("Lolos QC + rusak tidak boleh melebihi jumlah dikirim.")

    def __str__(self):
        return f"{self.inbound_id} / {self.produk_id}"


class Pesanan(models.Model):
    PACKING = [("Standar", "Standar"), ("Bubble Wrap", "Bubble Wrap"), ("Kardus Tebal", "Kardus Tebal")]  # GUESS
    STATUS = [
        ("Baru", "Baru"),
        ("Diproses", "Diproses"),
        ("Dikemas", "Dikemas"),
        ("Dikirim", "Dikirim"),
        ("Selesai", "Selesai"),
        ("Dibatalkan", "Dibatalkan"),
    ]  # GUESS

    id_pesanan = models.CharField("ID Pesanan", max_length=20, primary_key=True)
    toko = models.ForeignKey(
        TokoIntegrasi, on_delete=models.PROTECT, db_column="id_toko",
        related_name="pesanan", verbose_name="Toko",
    )
    gudang = models.ForeignKey(
        Gudang, on_delete=models.PROTECT, db_column="id_gudang",
        related_name="pesanan", verbose_name="Gudang",
    )
    no_invoice_marketplace = models.CharField("No. Invoice Marketplace", max_length=50)
    nama_penerima = models.CharField("Nama Penerima", max_length=100)
    alamat_penerima = models.TextField("Alamat Penerima")
    tanggal_pesanan = models.DateField("Tanggal Pesanan")
    opsi_packing = models.CharField("Opsi Packing", max_length=20, choices=PACKING, default="Standar")
    status_pesanan = models.CharField("Status Pesanan", max_length=20, choices=STATUS, default="Baru")

    class Meta:
        db_table = "pesanan"
        ordering = ["-tanggal_pesanan", "id_pesanan"]
        verbose_name = "Pesanan"
        verbose_name_plural = "Pesanan"
        constraints = [
            models.UniqueConstraint(fields=["toko", "no_invoice_marketplace"], name="uniq_invoice_per_toko")
        ]

    def total_barang(self):
        return sum(d.jumlah * d.harga_satuan for d in self.detail.all())

    def __str__(self):
        return f"{self.id_pesanan} ({self.no_invoice_marketplace})"


class DetailPesanan(models.Model):
    id_detail_pesanan = models.CharField("ID Detail Pesanan", max_length=20, primary_key=True)
    pesanan = models.ForeignKey(
        Pesanan, on_delete=models.CASCADE, db_column="id_pesanan",
        related_name="detail", verbose_name="Pesanan",
    )
    produk = models.ForeignKey(
        Produk, on_delete=models.PROTECT, db_column="id_produk",
        related_name="detail_pesanan", verbose_name="Produk",
    )
    jumlah = models.PositiveIntegerField("Jumlah")
    harga_satuan = models.DecimalField("Harga Satuan", max_digits=14, decimal_places=2)

    class Meta:
        db_table = "detail_pesanan"
        ordering = ["id_detail_pesanan"]
        verbose_name = "Detail Pesanan"
        verbose_name_plural = "Detail Pesanan"
        constraints = [
            models.UniqueConstraint(fields=["pesanan", "produk"], name="uniq_produk_per_pesanan")
        ]

    def __str__(self):
        return f"{self.pesanan_id} / {self.produk_id} x{self.jumlah}"


class Pengiriman(models.Model):
    STATUS = [
        ("Menunggu Pickup", "Menunggu Pickup"),
        ("Diserahkan", "Diserahkan"),
        ("Dalam Perjalanan", "Dalam Perjalanan"),
        ("Terkirim", "Terkirim"),
        ("Retur", "Retur"),
    ]  # GUESS

    id_pengiriman = models.CharField("ID Pengiriman", max_length=20, primary_key=True)
    # ERD: PESANAN ||--o| PENGIRIMAN (1:0..1) -> OneToOneField = FK + UNIQUE
    pesanan = models.OneToOneField(
        Pesanan, on_delete=models.CASCADE, db_column="id_pesanan",
        related_name="pengiriman", verbose_name="Pesanan",
    )
    nama_ekspedisi = models.CharField("Nama Ekspedisi", max_length=50)
    layanan = models.CharField("Layanan", max_length=50)
    no_resi = models.CharField("No. Resi", max_length=50, unique=True, null=True, blank=True)  # GUESS: empty until pickup
    ongkir = models.DecimalField("Ongkir", max_digits=12, decimal_places=2)
    status_pengiriman = models.CharField(
        "Status Pengiriman", max_length=20, choices=STATUS, default="Menunggu Pickup"
    )
    waktu_handover = models.DateTimeField("Waktu Handover", null=True, blank=True)

    class Meta:
        db_table = "pengiriman"
        ordering = ["id_pengiriman"]
        verbose_name = "Pengiriman"
        verbose_name_plural = "Pengiriman"

    def __str__(self):
        return f"{self.id_pengiriman} - {self.nama_ekspedisi} {self.no_resi or ''}"


class MutasiTagihan(models.Model):
    JENIS = [
        ("Top Up Deposit", "Top Up Deposit"),
        ("Biaya Fulfillment", "Biaya Fulfillment"),
        ("Biaya Packing", "Biaya Packing"),
        ("Ongkir", "Ongkir"),
        ("Biaya Penyimpanan", "Biaya Penyimpanan"),
    ]  # GUESS

    id_mutasi = models.CharField("ID Mutasi", max_length=20, primary_key=True)
    # Exactly one of seller / pesanan (see docs/adr/0001): a top-up or storage fee
    # belongs to a Seller; an order fee belongs to a Pesanan (and through its Toko
    # to the Seller).
    seller = models.ForeignKey(
        Seller, on_delete=models.CASCADE, null=True, blank=True, db_column="id_seller",
        related_name="mutasi", verbose_name="Seller",
    )
    pesanan = models.ForeignKey(
        Pesanan, on_delete=models.PROTECT, null=True, blank=True, db_column="id_pesanan",
        related_name="mutasi", verbose_name="Pesanan",
    )
    jenis_mutasi = models.CharField("Jenis Mutasi", max_length=30, choices=JENIS)
    # Signed: positive = money in (top up), negative = charge
    nominal = models.DecimalField("Nominal", max_digits=14, decimal_places=2)
    tanggal_transaksi = models.DateField("Tanggal Transaksi")

    class Meta:
        db_table = "mutasi_tagihan"
        ordering = ["-tanggal_transaksi", "id_mutasi"]
        verbose_name = "Mutasi Tagihan"
        verbose_name_plural = "Mutasi Tagihan"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(seller__isnull=False, pesanan__isnull=True)
                | models.Q(seller__isnull=True, pesanan__isnull=False),
                name="mutasi_tepat_satu_pemilik",
            )
        ]

    def clean(self):
        if bool(self.seller_id) == bool(self.pesanan_id):
            raise ValidationError(
                "Isi tepat satu: Seller (untuk top up / biaya umum) atau Pesanan (untuk biaya pesanan).")

    def __str__(self):
        return f"{self.id_mutasi} {self.jenis_mutasi} {self.nominal}"
