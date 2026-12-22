# 0003: The team's 15-table ERD

**Status:** accepted (2026-12-22). Replaces the ERD of [ADR 0002](0002-erd-17-tabel-stok-sendiri.md); the own-stock model of that ADR stays.

## Context
The team agreed on a new ERD with 15 tables instead of 17, with its own DDL and data (`insertgroup4.sql`). For the course the ERD is the agreed source of truth, so the panel follows it.

## Decision
- Removed: Rak SKU, Produk Pembelian (InboundProduct) and Riwayat Stok SKU.
- Detail Pembelian points at Inventory List by SKU.
- Toko Marketplace is keyed by IDToko; Nama Toko is a plain column. Pesanan and Riwayat Stok Marketplace refer to the shop by IDToko.
- Riwayat Stok Marketplace keeps only NoDaftar, NoPaket (optional) and IDToko (optional; empty for purchases).
- New table Peristiwa Stok, key (NoDaftar, Jenis), plus Akun. Riwayat Stok Detail is keyed by (NoDaftar, Jenis, NomorSKU) and refers to Peristiwa Stok and Inventory List.
- Column types follow the team's DDL: money amounts are integers; Voucher and HargaSatuan are decimals.
- Derived values are no longer stored: Available for warehouse, Subtotal produk and Stok baru. The app calculates them when it shows them. The ERD has no such columns, and a stored copy could disagree with the rows it comes from.
- The data file is replaced with the team's new data (masked copy committed, real copy gitignored). Reload with `python manage.py seed` after `migrate`; Supabase needs the same two steps ([DEPLOY.md](../../DEPLOY.md)). The `siapkan_demo` rows keep their names and numbers; the demo shop gets IDToko `DEMO`.

## Consequences
- `seed` wipes and reloads every table, so data entered on Supabase before the change is lost.
- Shop names can change without touching Pesanan or history rows.
- One history entry can carry several events (for example Penjualan and Pembelian).
- The database no longer enforces the old calculated columns; the demo no longer shows a generated column.

Receiving a purchase now writes a stock history entry too (Jenis 'Pembelian', no shop or package number), because the team's data records purchases in Peristiwa Stok. This replaces ADR 0002's "no history on receipt".
