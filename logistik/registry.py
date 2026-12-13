"""Which tables appear in the panel, in what order, and which columns the list shows.

Add or remove a table here and the menu, list, detail, create, edit and delete
pages all follow. No other file needs to change.
"""
from . import models as m

# slug in URL -> (model, columns shown on the list page)
# A column can also be a computed @property (saldo_deposit, stok_siap_jual); add
# its label to COMPUTED_LABELS.
TABLES = {
    "seller": (m.Seller, ["id_seller", "nama_bisnis", "email", "no_hp", "saldo_deposit"]),
    "toko": (m.TokoIntegrasi, ["id_toko", "seller", "platform", "nama_toko", "status_koneksi"]),
    "gudang": (m.Gudang, ["id_gudang", "nama_gudang", "kota", "kapasitas_rak"]),
    "produk": (m.Produk, ["id_produk", "seller", "sku_kode", "nama_produk", "kategori", "berat_gram", "is_bundling"]),
    "komponen-bundle": (m.KomponenBundle, ["bundle", "komponen", "qty"]),
    "inventaris": (m.Inventaris, ["id_inventaris", "gudang", "produk", "stok_fisik", "stok_booked", "stok_siap_jual"]),
    "inbound": (m.Inbound, ["id_inbound", "seller", "gudang", "tanggal_kirim", "tanggal_diterima", "status_inbound"]),
    "detail-inbound": (m.DetailInbound, ["id_detail_inbound", "inbound", "produk", "jumlah_dikirim", "jumlah_lolos_qc", "jumlah_rusak"]),
    "pesanan": (m.Pesanan, ["id_pesanan", "toko", "gudang", "no_invoice_marketplace", "nama_penerima", "tanggal_pesanan", "status_pesanan"]),
    "detail-pesanan": (m.DetailPesanan, ["id_detail_pesanan", "pesanan", "produk", "jumlah", "harga_satuan"]),
    "pengiriman": (m.Pengiriman, ["id_pengiriman", "pesanan", "nama_ekspedisi", "layanan", "no_resi", "ongkir", "status_pengiriman"]),
    "mutasi": (m.MutasiTagihan, ["id_mutasi", "seller", "pesanan", "jenis_mutasi", "nominal", "tanggal_transaksi"]),
}

SLUG_BY_MODEL = {model: slug for slug, (model, _) in TABLES.items()}

COMPUTED_LABELS = {"saldo_deposit": "Saldo Deposit (dihitung)", "stok_siap_jual": "Stok Siap Jual (dihitung)"}
