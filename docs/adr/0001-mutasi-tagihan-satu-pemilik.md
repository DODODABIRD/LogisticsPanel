# 0001: A Mutasi Tagihan belongs to exactly one of Seller or Pesanan

**Status:** superseded by [ADR 0002](0002-erd-17-tabel-stok-sendiri.md) (accepted 2026-12-13; the tables were dropped 2026-12-20)

## Context
Order fees (Biaya Fulfillment, Biaya Packing, Ongkir) used to store both `id_seller` and `id_pesanan`. The seller is already reachable through `pesanan → toko → seller`, so the two could disagree, and the model had to check by hand that they matched.

## Decision
- A **Mutasi Tagihan** has exactly one owner. A Seller-level entry (deposit top-up, storage fee) sets `id_seller`. An order fee sets `id_pesanan` and leaves `id_seller` empty. The database enforces this with the `CHECK mutasi_tepat_satu_pemilik` constraint.
- **Saldo Deposit** is the sum of the Seller's own entries plus the entries of its Pesanan.
- Deleting a Pesanan that has billing entries is refused (`PROTECT`). The old `SET_NULL` would leave an entry with no owner, and ledger entries shouldn't disappear quietly.
- Migration 0003 cleared `id_seller` on existing order fees. Every Saldo Deposit was unchanged.

## Consequences
Listing "all of a Seller's entries" now needs the OR query in `Seller.mutasi_semua()`, not just `seller.mutasi`.
