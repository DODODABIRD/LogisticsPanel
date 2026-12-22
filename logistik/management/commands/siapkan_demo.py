"""Rows for the database demo (docs/demo-database.md), always with the same numbers.

    python manage.py siapkan_demo           # create them, or reset them after a rehearsal
    python manage.py siapkan_demo --hapus   # remove them

Everything lives in its own Gudang, Toko, Pemasok and category, so no other row is touched.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from logistik import models as m
from logistik import services

GUDANG, TOKO, PEMASOK, KATEGORI = "Gudang Demo", "Toko Demo", "Pemasok Demo", "Kategori Demo"
IDTOKO = "DEMO"  # Toko Demo's ID Toko
AKUN = "demo"


def hapus():
    """Children first, because PROTECT blocks the other way around."""
    # Deleting a history entry also deletes its Peristiwa Stok and lines. A purchase's has no shop,
    # so those are found through the demo SKUs they changed.
    m.RiwayatStokMarketplace.objects.filter(
        Q(toko_id=IDTOKO) | Q(peristiwa__detail__nomor_sku__warehouse=GUDANG)).delete()
    m.OutboundPesanan.objects.filter(toko_id=IDTOKO).delete()
    m.InboundPembelian.objects.filter(gudang_tujuan=GUDANG).delete()
    m.ProdukMarketplace.objects.filter(pk="DEMO-PRODUK").delete()
    m.InventoryList.objects.filter(warehouse=GUDANG).delete()
    m.RakArea.objects.filter(gudang=GUDANG).delete()
    for model, pk in ((m.Gudang, GUDANG), (m.TokoMarketplace, IDTOKO), (m.Pemasok, PEMASOK),
                      (m.KategoriTersier, KATEGORI), (m.KategoriSekunder, KATEGORI)):
        model.objects.filter(pk=pk).delete()


def sku(kode, judul, on_hand, stock_alert=0):
    m.InventoryList.objects.create(sku_name=kode, title=judul, warehouse=GUDANG, shelf="D-01",
                                   tertiary_category_id=KATEGORI, on_hand=on_hand, stock_alert=stock_alert)


def pesanan(id_, kode, jumlah, hari_lalu=0, menit=0, kirim=False):
    waktu = timezone.now() - timedelta(days=hari_lalu, minutes=menit)
    m.OutboundPesanan.objects.create(nomorpesanan=id_, toko_id=IDTOKO, namapembeli="Pembeli Demo",
                                     waktupesanan=waktu, totalpesanan=jumlah * 10000)
    m.OutboundDetailPesanan.objects.create(nomorpesanan_id=id_, skugudang_id=kode, jumlah=jumlah,
                                           hargasatuan=10000, productid_id="DEMO-PRODUK")
    if kirim:
        services.proses(id_, akun=AKUN)
        services.kemas(id_, akun=AKUN)
        services.kirim(id_, akun=AKUN, no_paket=f"PKT-{id_}")
        m.RiwayatStokDetail.objects.filter(
            nodaftar__in=m.RiwayatStokMarketplace.objects.filter(nopaket=f"PKT-{id_}")).update(waktu=waktu)


def pembelian(id_, jumlah, hari_lalu):
    m.InboundPembelian.objects.create(nomor_pembelian=id_, gudang_tujuan_id=GUDANG, pemasok_id=PEMASOK,
                                      jumlah_barang=jumlah, waktu_dibuat=timezone.now() - timedelta(days=hari_lalu))
    m.InboundDetailPembelian.objects.create(nomor_pembelian_id=id_, nomor_sku_id="DEMO-SARAN",
                                            jumlah_pembelian=jumlah)


def buat():
    m.Gudang.objects.create(nama_gudang=GUDANG, alamat="Hanya untuk demo")
    m.RakArea.objects.create(gudang_id=GUDANG, nama_rak="D-01")
    m.KategoriSekunder.objects.create(secondary_category=KATEGORI, primary_category="Demo")
    m.KategoriTersier.objects.create(tertiary_category=KATEGORI, secondary_category_id=KATEGORI)
    m.TokoMarketplace.objects.create(idtoko=IDTOKO, nama_toko=TOKO, marketplace="Shopee")
    m.Pemasok.objects.create(pemasok=PEMASOK)
    m.ProdukMarketplace.objects.create(productid="DEMO-PRODUK", namaproduk="Produk Demo")

    # Two orders, one unit.
    sku("DEMO-REBUTAN", "Stok tinggal satu", on_hand=1)
    pesanan("DEMO-A", "DEMO-REBUTAN", 1, menit=2)
    pesanan("DEMO-B", "DEMO-REBUTAN", 1, menit=1)

    # Ten orders, seven units.
    sku("DEMO-MASSAL", "Cukup untuk tujuh pesanan", on_hand=7)
    for n in range(1, 11):
        pesanan(f"DEMO-M{n:02}", "DEMO-MASSAL", 1, menit=30 - n)

    # Three sales, with 20 units added before the third that no history line explains.
    sku("DEMO-KARTU", "Riwayat dengan selisih", on_hand=60)
    pesanan("DEMO-K1", "DEMO-KARTU", 5, hari_lalu=6, kirim=True)
    pesanan("DEMO-K2", "DEMO-KARTU", 3, hari_lalu=4, kirim=True)
    inv = m.InventoryList.objects.get(pk="DEMO-KARTU")
    inv.on_hand += 20
    inv.save(update_fields=["on_hand"])
    pesanan("DEMO-K3", "DEMO-KARTU", 4, hari_lalu=2, kirim=True)

    # 30 sold, 12 left, 8 shipped by the supplier and 3 only ordered.
    sku("DEMO-SARAN", "Perlu dibeli lagi", on_hand=42, stock_alert=10)
    for n, hari in enumerate((20, 12, 5), 1):
        pesanan(f"DEMO-S{n}", "DEMO-SARAN", 10, hari_lalu=hari, kirim=True)
    pembelian("DEMO-PO1", 8, hari_lalu=10)
    services.tandai_dikirim("DEMO-PO1", akun=AKUN)
    pembelian("DEMO-PO2", 3, hari_lalu=1)


class Command(BaseCommand):
    help = "Siapkan atau reset data demo database. Data lain tidak disentuh."

    def add_arguments(self, parser):
        parser.add_argument("--hapus", action="store_true", help="Hapus data demo saja.")

    @transaction.atomic
    def handle(self, *args, **opts):
        self.stdout.write(f"Database: {connection.vendor} ({connection.settings_dict['HOST'] or 'file di laptop ini'})")
        hapus()
        if opts["hapus"]:
            self.stdout.write(self.style.SUCCESS("Data demo dihapus."))
            return
        buat()
        self.stdout.write(self.style.SUCCESS("Data demo siap."))
