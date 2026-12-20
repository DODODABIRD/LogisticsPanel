"""Fill the database with sample data through the ORM.

    python manage.py seed           # add sample data (wipes the 17 tables first)

Placeholder data for the demo. Juleo can replace the lists at the top with the
team's own records; the rest of the script does not need to change.
Orders and purchases go through the real actions in services.py, so stock,
allocations and stock history always agree.
"""
import random
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from logistik import models as m
from logistik import services
from logistik.registry import TABLES

GUDANG = [("Gudang Cakung", "Jl. Raya Bekasi KM 21, Cakung, Jakarta Timur"),
          ("Gudang Rungkut", "Jl. Rungkut Industri III No. 12, Surabaya")]
RAK = [("A-01", "Area A", "Rak Besi", "Barang cepat laku"), ("A-02", "Area A", "Rak Besi", ""),
       ("B-01", "Area B", "Rak Kayu", ""), ("B-02", "Area B", "Pallet", "Barang besar")]
KATEGORI = {  # (primer, sekunder) -> [tersier]
    ("Elektronik", "Aksesoris HP"): ["Kabel & Charger", "Powerbank", "Audio"],
    ("Rumah Tangga", "Perlengkapan Dapur"): ["Botol Minum", "Alat Masak"],
    ("Fashion", "Tas"): ["Tas Ransel", "Tas Selempang"],
}
PRODUK = [  # (sku, judul, kategori tersier, berat g, "PxLxT" cm, harga)
    ("CBL-C-1M", "Kabel Data Type-C 1m", "Kabel & Charger", 60, "12x8x2", 25000),
    ("CHG-20W", "Charger Fast Charging 20W", "Kabel & Charger", 110, "10x6x4", 79000),
    ("PWB-10K", "Powerbank 10000mAh", "Powerbank", 250, "15x8x3", 185000),
    ("PWB-20K", "Powerbank 20000mAh", "Powerbank", 420, "16x8x4", 249000),
    ("TWS-BT5", "Earbuds TWS Bluetooth 5.3", "Audio", 120, "10x10x4", 149000),
    ("SPK-MINI", "Speaker Bluetooth Mini", "Audio", 310, "12x12x8", 120000),
    ("BTL-1L", "Botol Minum Motivasi 1L", "Botol Minum", 180, "28x8x8", 45000),
    ("BTL-TMB-500", "Tumbler Stainless 500ml", "Botol Minum", 290, "24x7x7", 79000),
    ("DPR-SPT-SET", "Set Spatula Silikon 5 pcs", "Alat Masak", 380, "33x12x6", 65000),
    ("DPR-PAN-24", "Wajan Anti Lengket 24cm", "Alat Masak", 850, "42x26x8", 135000),
    ("TAS-RSL-HTM", "Tas Ransel Laptop Hitam", "Tas Ransel", 700, "45x30x12", 189000),
    ("TAS-SLP-NVY", "Tas Selempang Navy", "Tas Selempang", 320, "25x18x8", 99000),
]
PEMASOK = [("Shenzhen Anda Electronics", "Ms. Lin", "+86 755 8000 1001"),
           ("Yiwu Home Goods", "Mr. Chen", "+86 579 8000 2002"),
           ("CV Tas Bandung Jaya", "Pak Dedi", "081234567801")]
TOKO = [("JWK Gadget Official", "Shopee"), ("JWK Store", "Tokopedia"), ("JWK Living", "TikTok Shop"),
        ("JWK Mall", "Lazada")]
NAMA = ["Budi Santoso", "Siti Rahma", "Andi Wijaya", "Dewi Lestari", "Rizky Pratama", "Putri Ayu",
        "Agus Setiawan", "Nur Aini", "Fajar Nugroho", "Intan Permata", "Yoga Saputra", "Rina Marlina"]

# The actions that bring a document from its first status to the wanted one.
LANGKAH_PESANAN = {"Baru": [], "Diproses": ["proses"], "Dikemas": ["proses", "kemas"],
                   "Dikirim": ["proses", "kemas", "kirim"], "Selesai": ["proses", "kemas", "kirim", "selesai"],
                   "Dibatalkan": ["batalkan"]}
# Enough of each, so every screen has something to show.
STATUS_PESANAN = ["Selesai"] * 9 + ["Dikirim"] * 6 + ["Dikemas"] * 4 + ["Diproses"] * 5 + ["Baru"] * 5 + ["Dibatalkan"]
STATUS_PEMBELIAN = ["Selesai", "Selesai", "Selesai", "Diterima Sebagian", "Dikirim", "Dikirim", "Dipesan",
                    "Dipesan", "Dibatalkan"]
AKUN = "seed"


class Command(BaseCommand):
    help = "Isi database dengan data contoh (menghapus data lama di 17 tabel)."

    @transaction.atomic
    def handle(self, *args, **opts):
        rnd = random.Random(42)  # same data every run
        hari_ini = timezone.make_aware(datetime(2026, 12, 20, 9, 0))

        # Wipe children first so PROTECT foreign keys don't block.
        for model in [m.RiwayatStokDetail, m.RiwayatStokMarketplace, m.RiwayatStokSku,
                      m.OutboundDetailPesanan, m.OutboundPesanan, m.ProdukMarketplace, m.TokoMarketplace,
                      m.InboundDetailPembelian, m.InboundPembelian, m.InboundProduct, m.Pemasok,
                      m.RakSku, m.InventoryList, m.KategoriTersier, m.KategoriSekunder, m.RakArea, m.Gudang]:
            model.objects.all().delete()

        gudang = [m.Gudang.objects.create(nama_gudang=n, alamat=a) for n, a in GUDANG]
        for g in gudang:
            for nama, area, jenis, catatan in RAK:
                m.RakArea.objects.create(gudang=g, nama_rak=nama, area_gudang=area, jenis_rak=jenis, catatan=catatan)
        for (primer, sekunder), tersier in KATEGORI.items():
            ks = m.KategoriSekunder.objects.create(secondary_category=sekunder, primary_category=primer)
            for t in tersier:
                m.KategoriTersier.objects.create(tertiary_category=t, secondary_category=ks)
        pemasok = [m.Pemasok.objects.create(pemasok=n, kontak=k, nomor_telepon=t) for n, k, t in PEMASOK]
        toko = [m.TokoMarketplace.objects.create(nama_toko=n, marketplace=p) for n, p in TOKO]

        # Every product exists as stock SKU, as purchase product (same code) and as marketplace listing.
        harga, listing = {}, {}
        for i, (sku, judul, kategori, berat, dimensi, hrg) in enumerate(PRODUK):
            g = gudang[i % len(gudang)]
            rak = rnd.choice(RAK)[0]
            p, l, t = dimensi.split("x")
            inv = m.InventoryList.objects.create(
                sku_name=sku, warehouse=g, shelf=rak, tertiary_category_id=kategori, title=judul,
                weight_g=berat, length_cm=p, width_cm=l, height_cm=t, on_hand=rnd.choice([30, 40, 60, 90]),
                promo_reserved=rnd.choice([0, 0, 0, 5]), stock_alert=rnd.choice([15, 15, 40]),
                forecasted_daily_sales=Decimal(rnd.randint(5, 60)) / 10,
                sales_status=rnd.choice(["Normal", "Normal", "Laris", "Lambat"]))
            m.RakSku.objects.create(gudang=g, nama_rak=rak, sku_gudang=inv)
            m.InboundProduct.objects.create(nomor_sku=sku, nama=judul, berat_g=berat, panjang_cm=p, lebar_cm=l,
                                            tinggi_cm=t)
            listing[sku] = m.ProdukMarketplace.objects.create(
                productid=str(rnd.randint(10**10, 10**11 - 1)), namaproduk=judul, kategori=kategori)
            harga[sku] = Decimal(hrg)

        # Purchases: goods for one warehouse each.
        for n, status in enumerate(STATUS_PEMBELIAN, 1):
            g = rnd.choice(gudang)
            dibuat = hari_ini - timedelta(days=35 - 3 * n)
            sku_gudang = sorted(m.InventoryList.objects.filter(warehouse=g).values_list("pk", flat=True))
            beli = {sku: rnd.choice([20, 30, 50]) for sku in rnd.sample(sku_gudang, rnd.randint(2, 3))}
            ongkir = Decimal(rnd.choice([150000, 250000, 400000]))
            total = sum(j * harga[s] * Decimal("0.4") for s, j in beli.items())
            id_ = f"PO-{n:04}"
            m.InboundPembelian.objects.create(
                nomor_pembelian=id_, gudang_tujuan=g, pemasok=rnd.choice(pemasok),
                nomor_pesanan_1688=str(rnd.randint(10**15, 10**16 - 1)), jumlah_barang=sum(beli.values()),
                ongkos_kirim=ongkir, metode_pembayaran="Transfer Bank", harga_total=total + ongkir, pembuat="Juleo",
                petugas_pembelian="Juleo", metode_pengiriman=rnd.choice(["Laut", "Udara"]), waktu_dibuat=dibuat,
                waktu_konfirmasi=dibuat + timedelta(hours=5), waktu_pemesanan_marketplace=dibuat,
                perkiraan_waktu_tiba=dibuat + timedelta(days=14))
            for sku, j in beli.items():
                m.InboundDetailPembelian.objects.create(
                    nomor_pembelian_id=id_, nomor_sku_id=sku, jumlah_pembelian=j,
                    biaya_dibagi_tunggal=(ongkir / sum(beli.values())).quantize(Decimal("0.01")))
            waktu = {}
            if status in ("Dikirim", "Diterima Sebagian", "Selesai"):
                services.tandai_dikirim(id_, nomor_resi=f"CN{rnd.randint(10**9, 10**10 - 1)}")
                waktu["waktu_dikirim"] = dibuat + timedelta(days=2)
            if status in ("Diterima Sebagian", "Selesai"):
                tiba = {s: j if status == "Selesai" else j // 2 for s, j in beli.items()}
                services.terima(id_, jumlah={s: (j, j - rnd.randint(0, 2)) for s, j in tiba.items()})
                waktu["waktu_diterima"] = dibuat + timedelta(days=12)
            if status == "Dibatalkan":
                services.batalkan_pembelian(id_)
            if waktu:
                m.InboundPembelian.objects.filter(pk=id_).update(**waktu)

        # Orders, oldest first.
        for n, status in enumerate(STATUS_PESANAN, 1):
            t = rnd.choice(toko)
            waktu = hari_ini - timedelta(days=(len(STATUS_PESANAN) - n) // 2, minutes=rnd.randint(0, 600))
            id_ = f"INV/2026/{100000 + n}" if t.marketplace == "Tokopedia" else f"2612{rnd.randint(10**9, 10**10 - 1)}"
            beli = {sku: rnd.randint(1, 3) for sku in rnd.sample(list(harga), rnd.randint(1, 3))}
            voucher = Decimal(rnd.choice([0, 0, 5000, 10000]))
            m.OutboundPesanan.objects.create(
                nomorpesanan=id_, namatoko=t, waktupesanan=waktu, namapembeli=rnd.choice(NAMA), voucher=voucher,
                totalpesanan=sum(j * harga[s] for s, j in beli.items()) - voucher,
                metode_pembayaran=rnd.choice(["COD", "Prepaid"]))
            for sku, j in beli.items():
                m.OutboundDetailPesanan.objects.create(nomorpesanan_id=id_, skugudang_id=sku, jumlah=j,
                                                       hargasatuan=harga[sku], productid=listing[sku])
            for langkah in LANGKAH_PESANAN[status]:
                data = {"no_paket": f"PKT-{n:05}"} if langkah == "kirim" else {}
                services.PESANAN.jalankan[langkah](id_, akun=AKUN, **data)
                if langkah == "kirim":
                    m.RiwayatStokDetail.objects.filter(nodaftar__nopaket=data["no_paket"]).update(
                        waktu=waktu + timedelta(hours=20))

        for model, _ in TABLES.values():
            self.stdout.write(f"{model._meta.db_table:26} {model.objects.count():4} baris")
        self.stdout.write(self.style.SUCCESS("Seed selesai."))
