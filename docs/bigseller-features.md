# BigSeller features and the 17-table ERD

Covered by the ERD ([`erd/erd.mmd`](erd/erd.mmd)):

- Marketplace products and the stock SKU each order line takes, across Shopee, Tokopedia, TikTok Shop and Lazada (`TOKO_MARKETPLACE`, `PRODUK_MARKETPLACE`, `OUTBOUND_DETAIL_PESANAN`).
- Shelf and area locations with shelf notes for picking (`GUDANG`, `RAK_AREA`, `RAK_SKU`).
- Available stock, low-stock alerts and days-of-stock forecast by category (`INVENTORY_LIST`, `KATEGORI_TERSIER`, `KATEGORI_SEKUNDER`).
- Stock history for sales (`RIWAYAT_STOK_MARKETPLACE`, `RIWAYAT_STOK_DETAIL`, `RIWAYAT_STOK_SKU`).
- 1688 purchases, partial and damaged receiving, shared cost per unit (`PEMASOK`, `INBOUND_PEMBELIAN`, `INBOUND_DETAIL_PEMBELIAN`, `INBOUND_PRODUCT`).
- One order queue, COD/Prepaid split and sales per shop (`OUTBOUND_PESANAN`, `OUTBOUND_DETAIL_PESANAN`).

Not possible with this ERD:

- Stock history for purchases (every entry needs a marketplace shop).
- Courier tracking and handover status.
- Bundle SKUs that take component stock.
- The same SKU in more than one warehouse.
