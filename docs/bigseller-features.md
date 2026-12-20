# BigSeller Features for the 15-Table 3NF ERD

- Multi-store listing mapping & SKU sync across Shopee, TikTok, and Lazada (`TOKO`, `PRODUK_MARKETPLACE`, `PRODUK`).
- Shelf and area picking locations with rack notes for warehouse picking lists (`GUDANG`, `AREA_GUDANG`, `RAK`, `RAK_CATATAN`).
- Real-time available stock, low-stock alerts, and days-of-stock forecasting by category (`INVENTARIS`, `KATEGORI`, `PRODUK`).
- Automatic stock movement audit log for sales, purchases, and returns (`RIWAYAT_STOK`).
- 1688 purchase order tracking, partial/damaged receiving, and landed cost splitting (`PEMASOK`, `INBOUND`, `DETAIL_INBOUND`).
- Unified order processing queue, COD/Prepaid split, and store GMV analytics (`OUTBOUND_PESANAN`, `DETAIL_OUTBOUND`, `TOKO`).
- Optional add-on: courier tracking and handover status (`Pengiriman`).
- Optional add-on: virtual bundle SKUs that deduct component stock (`KomponenBundle`).
