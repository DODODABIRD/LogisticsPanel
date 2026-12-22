"""Which tables appear in the panel, in what order, and which columns the list shows.

Add or remove a table here and the menu, list, detail, create, edit and delete
pages all follow. No other file needs to change.
"""
from . import models as m

# menu group -> {slug in URL: (model, columns shown on the list page)}
GRUP = {
    "Gudang": {
        "gudang": (m.Gudang, ["nama_gudang", "alamat"]),
        "rak-area": (m.RakArea, ["nama_rak", "gudang", "area_gudang", "jenis_rak", "catatan"]),
    },
    "Produk": {
        "inventory": (m.InventoryList, ["sku_name", "image_url", "title", "warehouse", "shelf", "on_hand",
                                        "order_allocated", "promo_reserved", "available_for_warehouse", "on_the_way",
                                        "est_available_days", "sales_status"]),
        "kategori-sekunder": (m.KategoriSekunder, ["secondary_category", "primary_category"]),
        "kategori-tersier": (m.KategoriTersier, ["tertiary_category", "secondary_category"]),
    },
    "Pembelian": {
        "pemasok": (m.Pemasok, ["pemasok", "kontak", "nomor_telepon"]),
        "pembelian": (m.InboundPembelian, ["nomor_pembelian", "pemasok", "gudang_tujuan", "jumlah_barang",
                                           "harga_total", "waktu_dibuat", "status_pembelian"]),
        "detail-pembelian": (m.InboundDetailPembelian, ["nomor_pembelian", "nomor_sku", "jumlah_pembelian",
                                                        "jumlah_penerimaan_pembelian", "jumlah_diterima",
                                                        "biaya_dibagi_tunggal"]),
    },
    "Penjualan": {
        "toko": (m.TokoMarketplace, ["idtoko", "nama_toko", "marketplace"]),
        "produk-marketplace": (m.ProdukMarketplace, ["productid", "namaproduk", "kategori"]),
        "pesanan": (m.OutboundPesanan, ["nomorpesanan", "toko", "namapembeli", "waktupesanan", "totalpesanan",
                                        "statuspesanan"]),
        "detail-pesanan": (m.OutboundDetailPesanan, ["nomorpesanan", "skugudang", "productid", "jumlah",
                                                     "hargasatuan", "subtotal_produk"]),
    },
    "Riwayat": {
        "riwayat-marketplace": (m.RiwayatStokMarketplace, ["nodaftar", "toko", "nopaket"]),
        "peristiwa-stok": (m.PeristiwaStok, ["nodaftar", "jenis", "akun"]),
        "riwayat-detail": (m.RiwayatStokDetail, ["nodaftar", "jenis", "nomor_sku", "stok_awal", "perubahan",
                                                 "stokbaru", "waktu"]),
    },
}

TABLES = {slug: isi for tabel in GRUP.values() for slug, isi in tabel.items()}
SLUG_BY_MODEL = {model: slug for slug, (model, _) in TABLES.items()}

# Tables whose count the dashboard shows up front; the rest sit behind "Tampilkan semua tabel".
UTAMA = ["gudang", "inventory", "pemasok", "pembelian", "toko", "pesanan"]

# Decimal columns shown as Rupiah; other decimals are weights, sizes and rates.
KOLOM_RUPIAH = {"ongkos_kirim", "biaya_lainnya", "harga_total", "biaya_dibagi_tunggal", "voucher", "totalpesanan",
                "hargasatuan", "subtotal_produk"}


def label_kolom(model, nama):
    """The header of a column; calculated columns (model.TURUNAN) are not fields."""
    turunan = getattr(model, "TURUNAN", {})
    return turunan[nama] if nama in turunan else model._meta.get_field(nama).verbose_name
