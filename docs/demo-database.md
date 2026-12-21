# Demo: what the database does

A 10 to 12 minute walkthrough for the Database Technology presentation. Every step has what to run, what you should see, and what to say.

| Step | Shows |
|---|---|
| 1 | The ERD and the real database match |
| 2 | Constraints: the database refuses wrong data by itself |
| 3 | Transactions and row locks: two orders, one unit left |
| 4 | Separate transactions: ten orders, seven units |
| 5 | Generated column and window function: finding changes nobody recorded |
| 6 | Views, CTEs, joins and aggregation: what to buy |
| 7 | Row Level Security |

## Before the presentation

### Once: put the new version live

1. Set `DATABASE_URL` in `.env` to the Supabase **Session pooler** string (port 5432).
2. Run `python manage.py migrate`. It adds the views and prepares the tables for the team's data.
3. Push to GitHub. Vercel deploys by itself.

### Before every rehearsal and the real demo

1. With `.env` still pointing at Supabase, run:

   ```bash
   python manage.py siapkan_demo
   ```

   The first line shows which database it used. It must say `postgresql` and a Supabase address.

   This only creates or resets the demo rows. It is **not** `seed`: never run `seed` on Supabase, because it wipes all 17 tables.

2. Open these, already logged in:
   - **Browser A**: the live site
   - **Browser B**: the live site in a second browser, or on a teammate's laptop
   - **SQL Editor** in Supabase, with two query tabs
   - A **Git Bash** terminal (macOS: Terminal) in the project folder, with the virtual environment active

Use PostgreSQL for this demo. SQLite ignores row locks, so step 3 doesn't work there.

## Step 1: the ERD is the database (1 minute)

Show `docs/erd/erd.mmd`, then run this in Git Bash:

```bash
DATABASE_URL= python manage.py test logistik.tests.ErdTest
```

Keep the empty `DATABASE_URL=` in front. It makes the test use a temporary SQLite database and not Supabase. It doesn't work in PowerShell, so use Git Bash.

**You see:** `OK`, with 1 test skipped because it only runs on PostgreSQL.

**Say:** "This test compares every table, column, type, primary key and foreign key with our ERD. If someone changes one without the other, it fails."

## Step 2: the database protects itself (2 minutes)

Run these **one at a time** in the SQL Editor. Each one must fail.

A quantity of zero:

```sql
UPDATE outbound_detail_pesanan SET jumlah = 0 WHERE nomorpesanan = 'DEMO-A';
```

> violates check constraint "pesanan_jumlah_positif"

A shelf that doesn't exist in that warehouse:

```sql
UPDATE inventory_list SET shelf = 'TIDAK-ADA' WHERE sku_name = 'DEMO-KARTU';
```

> violates foreign key constraint "inventory_list_rak_fk"

Typing in a value the database calculates:

```sql
UPDATE inventory_list SET available_for_warehouse = 999 WHERE sku_name = 'DEMO-KARTU';
```

> column "available_for_warehouse" can only be updated to DEFAULT

**Say:** "We skipped the website and wrote straight to the database, and it still refused. The shelf check uses a two-part key: a shelf is only valid together with its warehouse."

## Step 3: two orders, one unit left (3 minutes)

This is the main part. `DEMO-REBUTAN` has one unit, and orders `DEMO-A` and `DEMO-B` each want it.

1. **Browser A**: Proses Pesanan → Baru → search `DEMO-A` → **Proses**. Stop at the confirmation page.
2. **Browser B**: the same for `DEMO-B`. Stop at the confirmation page.
3. **SQL Editor, tab 1**: run this. It locks the stock row for 20 seconds.

   ```sql
   BEGIN;
   SELECT sku_name FROM inventory_list WHERE sku_name = 'DEMO-REBUTAN' FOR UPDATE;
   SELECT pg_sleep(20);
   COMMIT;
   ```

4. Within those 20 seconds, click **Proses** in both browsers. Both keep loading.
5. **SQL Editor, tab 2**, while they load (optional):

   ```sql
   SELECT pid, wait_event_type, pg_blocking_pids(pid) AS ditahan_oleh, left(query, 60) AS query
   FROM pg_stat_activity
   WHERE cardinality(pg_blocking_pids(pid)) > 0;
   ```

   **You see:** two rows with `Lock`. These are the two browsers waiting.

6. When the 20 seconds are over, both pages finish.

**You see:** one order is now Diproses. The other says *Stok tidak cukup … (butuh 1, available 0)*. Either one can win.

Check the result:

```sql
SELECT sku_name, on_hand, order_allocated, available_for_warehouse
FROM inventory_list WHERE sku_name = 'DEMO-REBUTAN';
```

> on_hand 1, order_allocated **1**, available 0

**Say:** "Without the lock, both orders could read 'one available' and both would be accepted. We would have sold the same unit twice. `SELECT … FOR UPDATE` makes the second order wait and then read the new stock."

The code is `_kunci_stok` and `proses` in `logistik/services.py`.

## Step 4: ten orders, seven units (1 minute)

1. **Browser A**: Proses Pesanan → Baru → search `DEMO-M`.
2. Tick the box at the top to select all ten, then click **Proses yang dipilih**.

**You see:** *7 pesanan sekarang berstatus Diproses*, and one red message each for `DEMO-M08`, `DEMO-M09` and `DEMO-M10`.

**Say:** "Each order is its own transaction. The three that fail are rolled back without undoing the seven that worked. The oldest orders go first."

## Step 5: stock changes nobody recorded (2 minutes)

1. **Browser A**: Kartu Stok → search `DEMO-KARTU` → open it.

   **You see:** three sales and a red line: *Selisih +20: stok berubah dari 52 menjadi 72 tanpa riwayat.*

2. Change the stock without the website:

   ```sql
   UPDATE inventory_list SET on_hand = on_hand + 12
   WHERE sku_name = 'DEMO-KARTU'
   RETURNING sku_name, on_hand, available_for_warehouse;
   ```

   **You see:** On Hand 80 and Available 80. We only changed On Hand; the database calculated Available.

3. Refresh the page.

   **You see:** a new red line at the top: *Selisih +12*.

4. Show the query behind it:

   ```sql
   SELECT nodaftar, stok_awal, perubahan, stokbaru,
          LAG(stokbaru) OVER (ORDER BY waktu) AS stok_sebelumnya
   FROM riwayat_stok_detail
   WHERE nomor_sku = 'DEMO-KARTU'
   ORDER BY waktu;
   ```

   **You see:** in the last row, `stok_awal` is 72 but `stok_sebelumnya` is 52.

5. Optional, with the team's sample data (real people, demo records): open Kartu Stok → `maskDuckbill`.

   **You see:** *Selisih -13*. After the purchase of 16 December the stock was 743, but the next sale started at 730. Our data has no entry for those 13 units.

**Say:** "`LAG` puts the previous row's stock next to the current row. If the two numbers differ, stock changed without a record."

## Step 6: what should we buy? (2 minutes)

1. **Browser A**: Saran Pembelian. Find `DEMO-SARAN`.

   **You see:** Terjual 30, Posisi stok 23, Titik pesan 24, **Saran beli 31**. Other SKUs can be in the list too.

   | | Calculation | Result |
   |---|---|---|
   | Posisi stok | 12 available + 8 on the way + 3 ordered − 0 waiting orders | 23 |
   | Titik pesan | 14 days × 1 sold a day + Stock Alert 10 | 24 |
   | Target | 44 days × 1 sold a day + Stock Alert 10 | 54 |
   | Saran beli | 54 − 23 | **31** |

2. Pretend a colleague already ordered two more:

   ```sql
   UPDATE inbound_detail_pembelian SET jumlah_pembelian = jumlah_pembelian + 2
   WHERE nomor_pembelian = 'DEMO-PO2';
   ```

3. Refresh the page.

   **You see:** `DEMO-SARAN` is gone. The stock position is now 25, above 24.

4. Show the query the website uses:

   ```sql
   SELECT pg_get_viewdef('v_saran_pembelian'::regclass, true);
   ```

   The version with comments is in `logistik/migrations/0006_view_saran_dan_kartu_stok.py`.

**Say:** "This is a view: a saved query that stores nothing, so it is never out of date. It combines five tables: stock, orders, order lines, purchases and purchase lines."

## Step 7: closed to the public API (1 minute)

```sql
SELECT has_table_privilege('anon', 'v_saran_pembelian', 'SELECT') AS view_terbuka,
       (SELECT count(*) FROM pg_tables
        WHERE schemaname = 'public' AND NOT rowsecurity) AS tabel_tanpa_rls;
```

**You see:** `false` and `0`.

**Say:** "Supabase puts a public API in front of every database. Row Level Security is on for every table, so that API can't read our data. Only our website can."

## After the demo

```bash
python manage.py siapkan_demo --hapus
```

Then empty `DATABASE_URL` in `.env`, so nobody changes the live database by accident.

## If something goes wrong

| Problem | Do this |
|---|---|
| An order is no longer Baru, or numbers differ | Run `python manage.py siapkan_demo` again |
| In step 3 the browsers didn't wait | The 20 seconds were over, or you are on SQLite. Reset and try again, or use `pg_sleep(30)` |
| In step 3 you have only one browser | Use two tabs |
| `relation "v_saran_pembelian" does not exist` | `migrate` hasn't run on Supabase |
| The live site is down | Run `python manage.py runserver` with `.env` pointing at Supabase. Everything works the same on http://127.0.0.1:8000 |
| `DEMO-SARAN` shows other numbers | The demo data is more than a few days old. Reset it |

## Questions you may get

- **Why a view and not a table?** A table would be a copy that goes stale. The view calculates from the real rows each time.
- **Why is the view not in the ERD?** The ERD shows stored data. A view stores none.
- **Can two orders block each other forever (deadlock)?** Stock rows are always locked in SKU order, so two orders can't each hold a row the other needs.
- **Does Kartu Stok know who changed the stock?** No. It shows how much changed and between which two records. Receiving a purchase in the website also shows up as a difference, because that screen doesn't write history yet.
- **Why use SQL when the project uses an ORM?** The website still reads both views through the ORM (`SaranPembelian` and `KartuStok` in `models.py`). Only the view definitions are SQL.
