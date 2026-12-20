"""Fill the database with sample data through the ORM.

    python manage.py seed           # add sample data (wipes the 12 tables first)

Placeholder data for the demo. Juleo can replace the lists at the top with the
team's own records; the rest of the script does not need to change.
"""
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from logistik import models as m

SELLERS = [
    ("SLR-001", "Kopi Nusantara", "halo@kopinusantara.id", "081234567801"),
    ("SLR-002", "Batik Sekar Ayu", "admin@sekarayu.id", "081234567802"),
    ("SLR-003", "Skincare Glow Lab", "cs@glowlab.id", "081234567803"),
    ("SLR-004", "Snack Mak Ijah", "order@makijah.id", "081234567804"),
    ("SLR-005", "Gadget Murah Jaya", "info@gmjaya.id", "081234567805"),
]
GUDANG = [
    ("GDG-JKT", "Gudang Cakung", "Jakarta Timur", "Jl. Raya Bekasi KM 21, Cakung, Jakarta Timur", 1200),
    ("GDG-SBY", "Gudang Rungkut", "Surabaya", "Jl. Rungkut Industri III No. 12, Surabaya", 800),
    ("GDG-MDN", "Gudang Tanjung Morawa", "Medan", "Jl. Pelita No. 5, Tanjung Morawa, Deli Serdang", 500),
]
PRODUK = {  # seller -> [(sku, nama, berat, "PxLxT" cm, kategori, bundling)]
    "SLR-001": [("KOPI-ARB-250", "Kopi Arabika Gayo 250g", 260, "15x8x5", "Makanan & Minuman", False),
                ("KOPI-ROB-500", "Kopi Robusta Lampung 500g", 510, "20x10x6", "Makanan & Minuman", False),
                ("KOPI-PAKET", "Paket Sampler 3 Kopi", 800, "25x15x8", "Makanan & Minuman", True)],
    "SLR-002": [("BTK-KMJ-M", "Kemeja Batik Parang M", 300, "30x25x3", "Fashion", False),
                ("BTK-KMJ-L", "Kemeja Batik Parang L", 320, "30x25x3", "Fashion", False),
                ("BTK-KAIN", "Kain Batik Tulis 2m", 400, "35x25x4", "Fashion", False)],
    "SLR-003": [("GLW-SRM-30", "Serum Niacinamide 30ml", 120, "12x5x5", "Kecantikan", False),
                ("GLW-SUN-50", "Sunscreen SPF50 50ml", 90, "14x5x4", "Kecantikan", False),
                ("GLW-BNDL", "Paket Glowing (Serum + Sunscreen)", 220, "15x10x6", "Kecantikan", True)],
    "SLR-004": [("SNK-KRP-200", "Keripik Pedas Level 5 200g", 210, "25x18x6", "Makanan & Minuman", False),
                ("SNK-BSG-150", "Basreng Original 150g", 160, "22x15x5", "Makanan & Minuman", False)],
    "SLR-005": [("GMJ-CBL-C", "Kabel Data Type-C 1m", 60, "12x8x2", "Elektronik", False),
                ("GMJ-PWB-10K", "Powerbank 10000mAh", 250, "15x8x3", "Elektronik", False),
                ("GMJ-TWS", "Earbuds TWS Bluetooth", 120, "10x10x4", "Elektronik", False)],
}
# bundle sku -> [(component sku, qty per bundle)]. Same recipes as migration 0003.
BUNDLES = {"KOPI-PAKET": [("KOPI-ARB-250", 2), ("KOPI-ROB-500", 1)],
           "GLW-BNDL": [("GLW-SRM-30", 1), ("GLW-SUN-50", 1)]}
PLATFORMS = ["Shopee", "Tokopedia", "TikTok Shop", "Lazada"]
NAMA = ["Budi Santoso", "Siti Rahma", "Andi Wijaya", "Dewi Lestari", "Rizky Pratama", "Putri Ayu",
        "Agus Setiawan", "Nur Aini", "Fajar Nugroho", "Intan Permata", "Yoga Saputra", "Rina Marlina"]
ALAMAT = ["Jl. Melati No. 3, Bandung", "Jl. Diponegoro 45, Semarang", "Perum Griya Asri B2/7, Bekasi",
          "Jl. Ahmad Yani 120, Makassar", "Jl. Gajah Mada 9, Denpasar", "Jl. Sudirman 77, Pekanbaru",
          "Jl. Kaliurang KM 5, Sleman", "Jl. Veteran 15, Malang"]
EKSPEDISI = [("JNE", "REG"), ("J&T Express", "EZ"), ("SiCepat", "BEST"), ("AnterAja", "Reguler"), ("Ninja Xpress", "Standard")]


class Command(BaseCommand):
    help = "Isi database dengan data contoh (menghapus data lama di 12 tabel)."

    @transaction.atomic
    def handle(self, *args, **opts):
        rnd = random.Random(42)  # same data every run
        today = date(2026, 12, 13)

        # Wipe children first so PROTECT foreign keys don't block.
        for model in [m.MutasiTagihan, m.Pengiriman, m.KomponenBundle, m.DetailPesanan, m.Pesanan, m.DetailInbound,
                      m.Inbound, m.Inventaris, m.Produk, m.TokoIntegrasi, m.Gudang, m.Seller]:
            model.objects.all().delete()

        sellers = [m.Seller.objects.create(id_seller=i, nama_bisnis=n, email=e, no_hp=h)
                   for i, n, e, h in SELLERS]
        gudang = [m.Gudang.objects.create(id_gudang=i, nama_gudang=n, kota=k, alamat_lengkap=a, kapasitas_rak=c)
                  for i, n, k, a, c in GUDANG]

        toko, produk = [], []
        t = p = 0
        for s in sellers:
            for plat in rnd.sample(PLATFORMS, 2):
                t += 1
                toko.append(m.TokoIntegrasi.objects.create(
                    id_toko=f"TKO-{t:03}", seller=s, platform=plat,
                    nama_toko=f"{s.nama_bisnis} Official", api_token=f"tok_{rnd.getrandbits(64):016x}",
                    status_koneksi="Terhubung" if rnd.random() > 0.15 else "Terputus"))
            for sku, nama, berat, dim, kat, bundling in PRODUK[s.id_seller]:
                p += 1
                pj, lb, tg = (int(x) for x in dim.split("x"))
                produk.append(m.Produk.objects.create(
                    id_produk=f"PRD-{p:03}", seller=s, sku_kode=sku, nama_produk=nama, berat_gram=berat,
                    panjang_cm=pj, lebar_cm=lb, tinggi_cm=tg, kategori=kat, is_bundling=bundling))

        # A bundle has no stock of its own: it is made of its components.
        by_sku = {pr.sku_kode: pr for pr in produk}
        resep = {}  # bundle produk -> [(component produk, qty per bundle)]
        for sku, parts in BUNDLES.items():
            bundle = by_sku[sku]
            for part_sku, qty in parts:
                m.KomponenBundle.objects.create(bundle=bundle, komponen=by_sku[part_sku], qty=qty)
            resep[bundle] = [(by_sku[ps], q) for ps, q in parts]

        def stock_lines(pr, qty):
            """The stock rows one order line touches: a bundle line touches its components."""
            return [(part, qty * q) for part, q in resep[pr]] if pr.is_bundling else [(pr, qty)]

        # Inbound: each seller sends stock to 1-2 warehouses, QC'd on arrival.
        stock = {}  # (gudang, produk) -> stok fisik
        ib = di = 0
        for s in sellers:
            for g in rnd.sample(gudang, rnd.randint(1, 2)):
                ib += 1
                kirim = today - timedelta(days=rnd.randint(10, 40))
                inbound = m.Inbound.objects.create(
                    id_inbound=f"INB-{ib:03}", seller=s, gudang=g, tanggal_kirim=kirim,
                    tanggal_diterima=kirim + timedelta(days=rnd.randint(1, 4)), status_inbound="QC Selesai")
                for pr in [x for x in produk if x.seller_id == s.id_seller and not x.is_bundling]:
                    di += 1
                    kirim_qty = rnd.choice([50, 100, 150, 200])
                    rusak = rnd.randint(0, 5)
                    m.DetailInbound.objects.create(
                        id_detail_inbound=f"DIN-{di:03}", inbound=inbound, produk=pr,
                        jumlah_dikirim=kirim_qty, jumlah_lolos_qc=kirim_qty - rusak, jumlah_rusak=rusak)
                    stock[(g, pr)] = stock.get((g, pr), 0) + kirim_qty - rusak
        # One inbound still on the way (no receive date yet)
        ib += 1
        m.Inbound.objects.create(id_inbound=f"INB-{ib:03}", seller=sellers[0], gudang=gudang[0],
                                 tanggal_kirim=today - timedelta(days=1), status_inbound="Dikirim")

        # Orders: only from a warehouse that actually holds the seller's stock.
        booked = {}
        od = dod = kr = mt = 0
        for _ in range(30):
            s = rnd.choice(sellers)
            stocked = [(g, pr) for (g, pr) in stock if pr.seller_id == s.id_seller]
            g = rnd.choice(stocked)[0]
            # Sellable here: stocked singles, plus bundles whose components are all stocked here.
            here = {pr for (gg, pr) in stocked if gg == g}
            sellable = sorted(here | {b for b in resep if b.seller_id == s.id_seller
                                      and all(part in here for part, _ in resep[b])},
                              key=lambda pr: pr.id_produk)
            items = rnd.sample(sellable, k=min(len(sellable), rnd.randint(1, 2)))
            od += 1
            status = rnd.choices(["Baru", "Diproses", "Dikemas", "Dikirim", "Selesai", "Dibatalkan"],
                                 weights=[3, 3, 2, 4, 6, 1])[0]
            order = m.Pesanan.objects.create(
                id_pesanan=f"PSN-{od:04}", toko=rnd.choice([x for x in toko if x.seller_id == s.id_seller]),
                gudang=g, no_invoice_marketplace=f"INV/2026/{rnd.randint(100000, 999999)}",
                nama_penerima=rnd.choice(NAMA), alamat_penerima=rnd.choice(ALAMAT),
                tanggal_pesanan=today - timedelta(days=rnd.randint(0, 14)),
                opsi_packing=rnd.choice(["Standar", "Standar", "Bubble Wrap", "Kardus Tebal"]),
                status_pesanan=status)
            for pr in items:
                dod += 1
                qty = rnd.randint(1, 3)
                harga = Decimal(rnd.choice([25000, 45000, 79000, 120000, 185000, 249000]))
                m.DetailPesanan.objects.create(id_detail_pesanan=f"DPS-{dod:04}", pesanan=order, produk=pr,
                                             jumlah=qty, harga_satuan=harga)
                for part, n in stock_lines(pr, qty):
                    if status in ("Diproses", "Dikemas"):  # Baru has not booked yet, see services.py
                        booked[(g, part)] = booked.get((g, part), 0) + n   # reserved, not yet out
                    elif status in ("Dikirim", "Selesai"):
                        stock[(g, part)] -= n                             # physically left the warehouse
            if status in ("Dikemas", "Dikirim", "Selesai"):
                kr += 1
                eksp, layanan = rnd.choice(EKSPEDISI)
                ongkir = Decimal(rnd.choice([9000, 12000, 15000, 18000, 24000]))
                shipped = status != "Dikemas"
                m.Pengiriman.objects.create(
                    id_pengiriman=f"KRM-{kr:04}", pesanan=order, nama_ekspedisi=eksp, layanan=layanan,
                    no_resi=f"{eksp[:2].upper()}{rnd.randint(10**9, 10**10 - 1)}" if shipped else None,
                    ongkir=ongkir,
                    status_pengiriman={"Dikemas": "Menunggu Pickup", "Dikirim": "Dalam Perjalanan",
                                       "Selesai": "Terkirim"}[status],
                    waktu_handover=timezone.make_aware(datetime.combine(order.tanggal_pesanan + timedelta(days=1),
                                                                        time(14, 30))) if shipped else None)
                for jenis, nominal in [("Biaya Fulfillment", Decimal("3500")),
                                       ("Biaya Packing", Decimal("2000") if order.opsi_packing == "Standar" else Decimal("5000")),
                                       ("Ongkir", ongkir)]:
                    mt += 1
                    # An order fee belongs to the Pesanan only (its Seller is reached via Toko).
                    m.MutasiTagihan.objects.create(id_mutasi=f"MUT-{mt:04}", pesanan=order,
                                                   jenis_mutasi=jenis, nominal=-nominal,
                                                   tanggal_transaksi=order.tanggal_pesanan)

        inv = 0
        for (g, pr), fisik in stock.items():
            inv += 1
            m.Inventaris.objects.create(id_inventaris=f"INV-{inv:03}", gudang=g, produk=pr,
                                        stok_fisik=fisik, stok_booked=booked.get((g, pr), 0))
        # Make a couple of rows low on stock so the dashboard warning has something to show.
        for row in m.Inventaris.objects.order_by("?")[:3]:
            row.stok_fisik = row.stok_booked + rnd.randint(0, 6)
            row.save()

        # Each seller topped up a deposit (Seller.saldo_deposit is computed from these rows).
        for s in sellers:
            mt += 1
            m.MutasiTagihan.objects.create(id_mutasi=f"MUT-{mt:04}", seller=s, jenis_mutasi="Top Up Deposit",
                                           nominal=Decimal("1000000"), tanggal_transaksi=today - timedelta(days=45))

        for model in [m.Seller, m.TokoIntegrasi, m.Gudang, m.Produk, m.KomponenBundle, m.Inventaris, m.Inbound,
                      m.DetailInbound, m.Pesanan, m.DetailPesanan, m.Pengiriman, m.MutasiTagihan]:
            self.stdout.write(f"{model._meta.db_table:16} {model.objects.count():4} baris")
        self.stdout.write(self.style.SUCCESS("Seed selesai."))
