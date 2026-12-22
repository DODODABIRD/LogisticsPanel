# Panel Logistik

Website for the Database Technology final project (Output 5: website with an ORM). Staff of a business that
sells its own stock on marketplaces use it to manage warehouses, shelves, stock, purchases and orders.
All 15 tables from the ERD (`docs/erd/erd.mmd`) are Django ORM models with seed data and working
list / detail / create / edit / delete screens.

## About the data

Everything in the panel right now is **sample data for the class demo**. The people named in it are real, but the
warehouses, stock, purchases and orders are not the records of a running business and shouldn't be read as such.
In this public repo (`logistik/data/insertgroup4.sql`) their names, phone numbers and order numbers are masked; the
unmasked file, `insertgroup4.asli.sql`, stays off GitHub. Treat the live database the same way: it's for demos, not
for real operations.

## Stack and why

| Part | Choice | Why for 7 people and 5 days |
|---|---|---|
| Language | Python 3.10+ | Easiest to read for the whole team, including the docs people |
| Framework + ORM | **Django 5.2 LTS + Django ORM** | ORM, migrations, forms, validation and an admin panel in one install. No separate frontend build. |
| Database | **Supabase PostgreSQL** (live), SQLite (local fallback) | Set `DATABASE_URL` and the app uses Supabase; leave it empty and it uses a local `db.sqlite3` file, so anyone can work offline. |
| Hosting | **Vercel** | Detects Django by itself. Full steps in [DEPLOY.md](DEPLOY.md). |
| UI | Django templates + plain CSS | No npm, no React. Melvin and Aaron edit HTML in `logistik/templates/`. |

Alternatives considered: Laravel + Eloquent (needs PHP + Composer setup on every laptop) and
Node + Prisma (needs a separate frontend for forms). Both are fine but cost more setup time.

## Run it (Windows, macOS, Linux)

```bash
python -m venv venv
# Windows:  venv\Scripts\activate      macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
# optional: copy .env.example to .env and set DATABASE_URL to use Supabase instead of SQLite
python manage.py migrate        # create the 15 tables from the models
python manage.py seed           # fill them with the team's data (WIPES all 15 tables first; run it again after every schema change; careful when .env points at Supabase)
python manage.py createsuperuser  # your login: every page needs one
python manage.py runserver      # open http://127.0.0.1:8000 and log in
```

The same account also opens the built-in admin at http://127.0.0.1:8000/admin/. How accounts work on the
live site is in [DEPLOY.md](DEPLOY.md#staff-accounts).
For a demo, `DEMO_LOGIN=1` (in `.env` or on Vercel) adds a **Masuk sebagai Tamu** button: a read-only guest
that sees all data but cannot change anything. Leave it unset to hide the button.
Tests (every page opens, CRUD works, validation and PROTECT rules hold, the login wall holds): `python manage.py test`.

Deploying to Vercel + Supabase: see **[DEPLOY.md](DEPLOY.md)**.

## Where things are

```
panel/settings.py                      database (DATABASE_URL or SQLite), language (id), timezone, Vercel settings
logistik/models.py                     the 15 ORM models = the ERD (Output 3 must match this file)
logistik/migrations/                  0008_erd_15_tabel.py holds the SQL schema of the current 15-table ERD (screenshot for Output 2); 0005 was the 17-table one
logistik/migrations/0006_view_saran_dan_kartu_stok.py   SQL of the two views behind Saran Pembelian and Kartu Stok
logistik/migrations/0001 to 0004       the old 12-table schema and its removal; keep them, the live database needs them
logistik/registry.py                   which tables show in the menu and which columns the list shows
logistik/services.py                   order and purchase rules and queries; the file to change if the ERD changes
logistik/views.py                      one set of CRUD views reused for all tables, plus the two Proses screens
logistik/templates/logistik/           HTML pages (base layout, dashboard, list, detail, form, delete)
logistik/data/insertgroup4.sql         the team's data as INSERT statements, with personal details masked (this repo is public)
logistik/management/commands/seed.py   loads that file into the 15 tables; --berkas loads another one
logistik/management/commands/hitung_ulang_allocated.py   recalculates Order Allocated from the orders (--simpan to save)
logistik/management/commands/siapkan_demo.py   demo rows with fixed numbers (--hapus removes them); safe on the live database
logistik/tests.py                      ERD check, smoke tests and flow tests (Juleo / QA)
docs/demo-database.md                  step-by-step script for the database demo
docs/adr/                              decisions and their consequences
```

Show the actual SQL Django generated (good for Output 2):
`python manage.py sqlmigrate logistik 0008`

## Proses Pesanan and Proses Pembelian

**Proses Pesanan** takes an order through Baru → Diproses → Menunggu Pickup → Sudah Dikirim → Selesai. **Proses Pembelian** takes a
purchase through Dipesan → Dikirim → Selesai, also when goods arrive in parts. Stock is updated along the way, so the
status can't be edited in the tables. Rules: [`.scratch/proses-pesanan/spec.md`](.scratch/proses-pesanan/spec.md).

Orders in Baru can also be processed several at a time; orders without enough stock are skipped.

## Saran Pembelian and Kartu Stok

**Saran Pembelian** shows which SKUs to buy, how many, and the last supplier. **Kartu Stok** shows the history of one SKU and
marks stock changes that nobody recorded. Both read a database view, so they add no tables to the ERD.
Rules: [`.scratch/fitur-demo/spec.md`](.scratch/fitur-demo/spec.md). Presenting them: [`docs/demo-database.md`](docs/demo-database.md).

## Denah Gudang

**Denah Gudang** (`/denah-gudang/`) draws each Gudang's shelves as racks, coloured by stock status, On Hand or units sold;
click a shelf to see its SKUs. **Putar riwayat** replays the stock history on the map, one purchase or sale per step,
and `#t=3` in the URL opens it at step 3. **Rute ambil barang** shows the walking order for the orders in Diproses.
The position of a shelf is read from its name (`24D-1-E1-3-2` = zone-aisle-rack-level-slot), so the ERD needs no
coordinates. Code: `logistik/denah.py`.

## ERD → ORM mapping

| ERD | ORM |
|---|---|
| Table `OUTBOUND_PESANAN` | `class OutboundPesanan(models.Model)` with `db_table = "outbound_pesanan"` |
| PK `NomorPesanan` (string) | `nomorpesanan = CharField(primary_key=True)`, typed in on create |
| FK `IDToko` | `ForeignKey(TokoMarketplace, db_column="idtoko")` |
| Two-part PK, e.g. `RAK_AREA` or `PERISTIWA_STOK` | `CompositePrimaryKey("gudang", "nama_rak")` (for `PERISTIWA_STOK`: `nodaftar`, `jenis`) |
| FK to a two-part PK (`Warehouse` + `Shelf`) | `ForeignObject`, plus a real constraint from migration 0008 on PostgreSQL |
| Available, Subtotal produk, Stok baru | Not columns in the ERD; the app calculates them when it shows them |

Names in the database are the ERD names in lowercase. `python manage.py test` compares every table, column, type, PK and
FK with `docs/erd/erd.mmd`, so the check "ERD matches the tables 100%" is automatic.

## Guesses to confirm (search the code for `GUESS`)

1. Choice lists for both statuses, `Marketplace`, `Sales_Status` and `SKU_Type`.
2. `Jumlah_Penerimaan_Pembelian` = units that arrived; `Jumlah_Diterima` = units accepted into stock. **The team's data
   contradicts this:** there the first one is an amount in Rupiah. The Terima screen still writes units.
3. A purchase can't be cancelled once something has arrived.
4. Available = On Hand − Order Allocated − Promo Reserved (calculated, not stored).
5. Delete rules: detail lines go with their parent (CASCADE); anything else still in use can't be deleted (PROTECT).

What this ERD can't record is listed in [ADR 0002](docs/adr/0002-erd-17-tabel-stok-sendiri.md); the move to 15 tables is [ADR 0003](docs/adr/0003-erd-15-tabel-tim.md).

## Split the work

- **Orlando**: confirm the guesses, freeze `models.py`, then `makemigrations` and commit the migration.
- **Melvin**: build on the Proses Pesanan and Proses Pembelian screens (rules in `services.py`).
- **Aaron**: styling in `base.html`, nicer forms, dashboard.
- **Juleo**: keep `logistik/data/insertgroup4.sql` up to date, run `python manage.py test`.
- **Jowi**: screenshots of dashboard, a list, a detail page with child tables, a form with a validation error.

If the team changes a model: edit `docs/erd/erd.mmd` and `models.py`, run `python manage.py makemigrations` then `migrate`.
