# 0002: Own-stock model with the 17-table ERD

**Status:** accepted (2026-12-20). Supersedes [ADR 0001](0001-mutasi-tagihan-satu-pemilik.md). Its 17-table ERD was replaced by the 15-table one in [ADR 0003](0003-erd-15-tabel-tim.md).

## Context
The panel was built for a fulfillment (3PL) operator that stores goods for Sellers. The team replaced that ERD with a 17-table one for a business that buys and sells its own stock. Seller, Mutasi Tagihan, Pengiriman, Komponen Bundle and recipient addresses have no place in it.

## Decision
- `docs/erd/erd.mmd` is the only ERD and is followed exactly. `tests.ErdTest` compares it with the models and the database on every test run.
- Table and column names are the ERD names in lowercase, so SQL written with the ERD's names works in PostgreSQL without quotes.
- The old data was sample data. Migration 0004 drops it and nothing is converted.
- Available_For_Warehouse, Subtotal_Produk and StokBaru are columns in the ERD, so they are stored, but the database calculates them. Est_Available_Days is calculated when the row is saved.

## Consequences
- **Receiving a Pembelian leaves no stock history.** Every history entry had to belong to a Toko Marketplace, and a purchase has none.
  Since migration 0007 the shop is optional, because the team's data has purchase entries without one. The Terima action doesn't write them yet.
- A Produk Pembelian reaches stock only by having the same SKU code as an Inventory List row. Shipping and receiving are refused when there is no match.
- A SKU lives in one Gudang. The same goods in two Gudang need two SKU codes.
- Courier, address, fees and bundles can't be recorded.
- Names are primary keys, so a Gudang, Toko, Pemasok or category can't be renamed in the panel.
- Django can't create a foreign key to RAK_AREA's two-part key. Migration 0005 adds the three real constraints on PostgreSQL; on SQLite only the app checks them.
