# Panel Logistik (fulfillment / 3PL) — starter

Starter website for the Database Technology final project (Output 5: website with an ORM).
All 11 tables from the corrected ERD (`/erd/erd_corrected_11_tables.mmd` in the project files) are
Django ORM models with seed data and working list / detail / create / edit / delete screens.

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
python manage.py migrate        # create the 11 tables from the models
python manage.py seed           # fill them with sample data (wipes old rows; never run it against Supabase twice)
python manage.py createsuperuser  # your login: every page needs one
python manage.py runserver      # open http://127.0.0.1:8000 and log in
```

The same account also opens the built-in admin at http://127.0.0.1:8000/admin/. How accounts work on the
live site is in [DEPLOY.md](DEPLOY.md#staff-accounts).
Tests (every page opens, CRUD works, validation and PROTECT rules hold, the login wall holds): `python manage.py test`.

Deploying to Vercel + Supabase: see **[DEPLOY.md](DEPLOY.md)**.

## Where things are

```
panel/settings.py                      database (DATABASE_URL or SQLite), language (id), timezone, Vercel settings
logistik/models.py                     the 11 ORM models = the ERD (Output 3 must match this file)
logistik/migrations/0001_initial.py    generated SQL schema (screenshot for Output 2)
logistik/migrations/0002_...rls...     turns on Supabase Row Level Security (PostgreSQL only)
logistik/registry.py                   which tables show in the menu and which columns the list shows
logistik/views.py                      one set of CRUD views reused for all tables (ORM calls only)
logistik/templates/logistik/           HTML pages (base layout, dashboard, list, detail, form, delete)
logistik/management/commands/seed.py   sample data script (Juleo's file)
logistik/tests.py                      smoke tests (Juleo / QA)
```

Show the actual SQL Django generated (good for Output 2):
`python manage.py sqlmigrate logistik 0001`

## ERD → ORM mapping

| ERD | ORM |
|---|---|
| Table `PESANAN` | `class Pesanan(models.Model)` with `db_table = "pesanan"` |
| PK `id_pesanan` (string) | `CharField(primary_key=True)` — IDs like `PSN-0001` are typed in on create |
| FK `id_toko` | `ForeignKey(TokoIntegrasi, db_column="id_toko")` |
| 1 : 0..1 `PESANAN – PENGIRIMAN` | `OneToOneField` (FK + UNIQUE) |
| "unique with id_produk" | `UniqueConstraint(fields=[...])` in `Meta` |
| `stok_siap_jual`, `saldo_deposit` (derived, not columns) | Python `@property`, computed on read |

Column names in the database are exactly the ERD names, so the Day 7 check "ERD matches the
tables 100%" can be done by comparing `sqlmigrate` output with the ERD.

## Guesses to confirm (search the code for `GUESS`)

These are not in the ERD; Orlando and Celestyne should confirm or change them before schema freeze.

1. Choice lists for `platform`, `status_koneksi`, `status_inbound`, `status_pesanan`, `opsi_packing`,
   `status_pengiriman`, `jenis_mutasi`.
2. `no_resi` is empty until the courier picks up the parcel, and unique when filled.
3. Delete rules: deleting a Seller deletes its toko/produk/inbound/mutasi (CASCADE); a Gudang, Produk or
   Toko that is still used by a pesanan/inbound **cannot** be deleted (PROTECT).
4. Validation: `stok_booked ≤ stok_fisik`; `lolos_qc + rusak ≤ dikirim`; `tanggal_diterima ≥ tanggal_kirim`;
   a mutasi's pesanan must belong to the same seller.
5. Sign of `nominal`: positive = top up, negative = fee. Saldo = sum of all mutasi.
6. Seed data is placeholder (Indonesian names and products, fixed random seed so everyone gets the same rows).

## Split the work

- **Orlando**: confirm the guesses, freeze `models.py`, then `makemigrations` and commit the migration.
- **Melvin**: add business screens on top of the generic CRUD (e.g. "proses pesanan" that books stock).
- **Aaron**: styling in `base.html`, nicer forms, dashboard.
- **Juleo**: replace the lists at the top of `seed.py` with the team's data, run `python manage.py test`.
- **Jowi**: screenshots of dashboard, a list, a detail page with child tables, a form with a validation error.

If the team changes a model: edit `models.py`, run `python manage.py makemigrations` then `migrate`.
