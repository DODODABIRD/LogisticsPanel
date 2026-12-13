# ERD vs models: table-by-table comparison

Compares [`erd.mmd`](erd.mmd) (12 tables) with `logistik/models.py` and the schema produced by its migrations (up to `0003_erd_12_tabel`). Checked on 2026-12-13.

Every table name and column name in the database is identical to the ERD. Each model sets `db_table`, and each FK sets `db_column`. Type mapping used throughout: `string` → `varchar`/`text`, `int` → `integer` (with `>= 0` where the value can't be negative), `decimal` → `numeric`, `date`/`datetime` → `date`/`timestamptz`, `boolean` → `boolean`.

**Legend:** ✅ match · 🔧 fixed in migration 0003 · ℹ️ intentional difference (reason given)

## SELLER (`seller`)
| Column | Status |
|---|---|
| id_seller PK | ✅ |
| nama_bisnis, no_hp | ✅ |
| email "unique" | ✅ `UNIQUE` |
| *(saldo_deposit)* | ℹ️ Not stored. It is computed as the sum of the Seller's own Mutasi Tagihan plus those of its Pesanan, the same way the ERD derives it. |

## TOKO_INTEGRASI (`toko_integrasi`)
| Column | Status |
|---|---|
| id_toko PK; id_seller FK (CASCADE) | ✅ |
| platform, nama_toko, api_token, status_koneksi | ✅ (the choice lists are GUESSes) |

## GUDANG (`gudang`)
All columns ✅.

## PRODUK (`produk`)
| Column | Status |
|---|---|
| id_produk PK; id_seller FK (CASCADE) | ✅ |
| sku_kode "unique per seller" | ✅ `UNIQUE (id_seller, sku_kode)` |
| nama_produk, berat_gram, panjang_cm, lebar_cm, tinggi_cm, kategori | ✅ |
| is_bundling "true = no INVENTARIS or INBOUND rows" | 🔧 / ℹ️ The rule spans tables, which a Postgres `CHECK` can't express. It is enforced in `clean()` of Produk, Inventaris and Detail Inbound, so the panel refuses it. Migration 0003 removed the existing bundle stock rows. |

## KOMPONEN_BUNDLE (`komponen_bundle`): new
| Column | Status |
|---|---|
| id_bundle PK, FK; id_komponen PK, FK | 🔧 Composite `PRIMARY KEY (id_bundle, id_komponen)`. `id_bundle` uses CASCADE; `id_komponen` uses PROTECT. |
| qty "> 0" | 🔧 `CHECK (qty > 0)` |
| bundle is_bundling = true, komponen is_bundling = false | ℹ️ This is a cross-table rule enforced in `KomponenBundle.clean()`. A GUESS adds that both must belong to the same Seller. |

Django admin can't show composite-key tables, so this table is managed in the panel only. The panel URL key is `id_bundle~id_komponen`.

## INVENTARIS (`inventaris`)
| Column | Status |
|---|---|
| id_inventaris PK | ✅ |
| id_gudang FK "unique with id_produk", id_produk FK | ✅ `UNIQUE (id_gudang, id_produk)` |
| stok_fisik, stok_booked | ✅ (also `stok_booked <= stok_fisik` in `clean()`) |
| *(stok_siap_jual)* | ℹ️ Not stored. It is computed as `stok_fisik - stok_booked`. |

## INBOUND (`inbound`)
| Column | Status |
|---|---|
| id_inbound PK, id_seller FK, id_gudang FK (PROTECT) | ✅ |
| tanggal_kirim; tanggal_diterima "nullable" | ✅ |
| status_inbound | ✅ |

## DETAIL_INBOUND (`detail_inbound`)
| Column | Status |
|---|---|
| id_detail_inbound PK | ✅ |
| id_inbound FK "unique with id_produk", id_produk FK | ✅ `UNIQUE (id_inbound, id_produk)` |
| jumlah_dikirim, jumlah_lolos_qc, jumlah_rusak | ✅ |

## PESANAN (`pesanan`)
| Column | Status |
|---|---|
| id_pesanan PK, id_toko FK, id_gudang FK (PROTECT) | ✅ |
| no_invoice_marketplace "unique per toko" | ✅ `UNIQUE (id_toko, no_invoice_marketplace)` |
| nama_penerima, alamat_penerima, tanggal_pesanan, opsi_packing, status_pesanan | ✅ |

## DETAIL_PESANAN (`detail_pesanan`)
| Column | Status |
|---|---|
| id_detail_pesanan PK | ✅ |
| id_pesanan FK "unique with id_produk", id_produk FK | ✅ `UNIQUE (id_pesanan, id_produk)` |
| jumlah, harga_satuan | ✅ |

## PENGIRIMAN (`pengiriman`)
| Column | Status |
|---|---|
| id_pengiriman PK | ✅ |
| id_pesanan FK "unique" | ✅ One-to-one, i.e. `UNIQUE` |
| nama_ekspedisi, layanan, ongkir, status_pengiriman | ✅ |
| no_resi | ℹ️ It is nullable and unique when set. The resi is only known at courier pickup (a GUESS). |
| waktu_handover "nullable" | ✅ |

## MUTASI_TAGIHAN (`mutasi_tagihan`)
| Column | Status |
|---|---|
| id_mutasi PK | ✅ |
| id_seller FK "nullable" | 🔧 Was `NOT NULL` and is now nullable. Order fees no longer carry id_seller (see [ADR 0001](../adr/0001-mutasi-tagihan-satu-pemilik.md)). |
| id_pesanan FK "nullable" | ✅ nullable; 🔧 `on_delete` changed from SET_NULL to PROTECT |
| "exactly one of id_seller or id_pesanan" | 🔧 `CHECK mutasi_tepat_satu_pemilik` |
| jenis_mutasi, nominal "signed", tanggal_transaksi | ✅ |
