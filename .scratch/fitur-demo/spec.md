# Spec: Saran Pembelian, Kartu Stok and bulk Proses Pesanan

Status: ready-for-human (the code is done; the 14 and 30 day periods need confirming)

Three features for the Database Technology demo that staff can also use. `docs/erd/erd.mmd` and its 17 tables don't change. The demo script is [`docs/demo-database.md`](../../docs/demo-database.md).

## Approach

Saran Pembelian and Kartu Stok are **database views** (`v_saran_pembelian`, `v_kartu_stok`), created in migration 0006 and read through unmanaged ORM models. A view stores nothing, so it can't disagree with the tables. Both work on PostgreSQL and SQLite.

On Supabase a view normally ignores Row Level Security and would be readable through the public API. Both views therefore use `security_invoker`, and the API roles get no access.

## 1. Saran Pembelian

Which SKUs to buy, how many, and from whom.

| Value | Rule |
|---|---|
| Terjual 30 hari | Units in orders of the last 30 days, except Dibatalkan |
| Posisi stok | Available + On The Way + purchases still Dipesan − orders still Baru |
| Titik pesan | 14 days of sales (delivery time) + Stock Alert |
| Target | 14 + 30 days of sales + Stock Alert |
| Saran | Target − Posisi, only when Posisi ≤ Titik pesan; otherwise 0 |
| Pemasok | Supplier of the latest purchase that wasn't cancelled |

- Purchases in Dipesan count, because On The Way leaves them out and staff would order twice.
- SKUs marked Tidak Dijual are left out.
- The typed-in daily forecast isn't used. A SKU without sales is only refilled to its Stock Alert.

## 2. Kartu Stok

The stock history of one SKU, with changes nobody recorded.

- `LAG()` compares each entry's Stok Awal with the Stok Baru of the entry before it. The difference is the **Selisih**.
- The newest entry is also compared with the current On Hand.
- Entries are ordered by Waktu. No. Daftar can be an order number, which has no order of its own.
- A Selisih has no known cause. Receiving a purchase also creates one, because the Terima action doesn't write history (ADR 0002).

## 3. Bulk Proses Pesanan

- The Baru tab gets checkboxes and one button.
- Orders are processed oldest first, each in its own transaction. An order that is refused doesn't stop the others, and its reason is shown.

## Demo data

`python manage.py siapkan_demo` adds its own warehouse, shop, SKUs and orders, so the demo numbers are always the same. Running it again resets them; `--hapus` removes them. It never touches other rows, so it is safe on the live database, unlike `seed`.

## Tests

- Both views: every rule above, including the cases that must give 0.
- Bulk: partial success, oldest first, orders that aren't Baru.
- PostgreSQL only: two simultaneous orders for the last unit, and no API access to the views.
- `siapkan_demo` gives the numbers written in the demo guide and removes only its own rows.

## Out of scope

Creating a purchase from a suggestion, recording purchases in the stock history, Excel, pick list.
