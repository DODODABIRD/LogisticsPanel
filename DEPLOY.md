# Deploy: Supabase (PostgreSQL) + Vercel

Yes, the Django ORM works on Vercel. Vercel supports Django officially: it finds `manage.py`,
runs the site as one serverless function and serves static files (CSS) from its CDN.
Docs: https://vercel.com/docs/frameworks/backend/django

What you need: a Supabase account, a Vercel account, a GitHub account, and the project on one laptop
with Python 3.10+. One person (Orlando) does steps 1 to 4; it takes about 30 minutes.

---

## 1. Create the Supabase database

1. supabase.com → **New project**. Region: **Southeast Asia (Singapore)**, the same region as the
   Vercel function (`sin1` in `vercel.json`), so each page is fast.
2. Set a database password. **Use only letters and numbers** (symbols like `@ # / %` break the URL
   unless you URL-encode them). Save it in your password manager.
3. When the project is ready, click **Connect** (top bar). You need two connection strings:
   - **Session pooler** (port **5432**): for `migrate` and `seed` from your laptop.
   - **Transaction pooler** (port **6543**): for Vercel.
   Both look like
   `postgresql://postgres.<project-ref>:<password>@aws-0-ap-southeast-1.pooler.supabase.com:<port>/postgres`.
   Don't use the "Direct connection" string: it is IPv6-only and fails on many home and campus networks.

## 2. Create the tables and sample data from your laptop

Run these from the repo root (the folder with `manage.py`):

```bash
python -m venv venv
# Windows: venv\Scripts\activate     macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env               # macOS/Linux: cp .env.example .env  (skip if you already have a .env)
```

Open `.env` and set `DATABASE_URL` to the **Session pooler** string (port 5432). Then:

```bash
python manage.py migrate             # creates the 15 tables (+ Django's own) in Supabase
python manage.py seed                # the team's data: wipes and reloads every table, see the warning below
python manage.py createsuperuser     # your own login (required: every page needs one)
python manage.py runserver           # log in at http://127.0.0.1:8000 and check it shows Supabase data
```

> ⚠️ **Never run `seed` against Supabase again after the first time, except after a schema change.** It deletes every row in all
> 15 tables before inserting the data from `logistik/data/insertgroup4.sql`, so it would wipe everything the team has entered.
> Before running `seed` on your laptop, check that `DATABASE_URL` in your `.env` is empty (SQLite).

All of this is sample data for the demo (see [About the data](README.md#about-the-data)). The people in it are real,
so the file in the repo has names, phone numbers and order numbers masked. The live database holds the unmasked ones, loaded with
`python manage.py seed --berkas logistik/data/insertgroup4.asli.sql`. That file is gitignored; **never commit it**.

In Supabase → **Table Editor** you should now see `gudang`, `inventory_list`, `outbound_pesanan` and the rest.
Migrations `0002` and `0005` turn on Row Level Security for every table, so Supabase's public REST API can't
read or change them; only the website can. The Security Advisor should show no "RLS disabled" errors.

## 3. Add teammates to the GitHub repo

The code lives at **https://github.com/DODODABIRD/LogisticsPanel**. It stays public;
never make it private. Add the teammates
under **Settings** → **Collaborators** so they can push.

`.gitignore` already keeps `.env`, `venv/` and `db.sqlite3` out. Never commit `.env`.

## Staff accounts

Every page of the panel needs a login; there is no public page except the login page itself.
Accounts are made by hand and are never created by `seed` or stored in the repo (the optional demo guest
below has no password at all).

- **The panel admin (Orlando)** is the only superuser, created once with `python manage.py createsuperuser`
  while `.env` points at Supabase (step 2).
- **Each teammate** gets a regular account: the admin opens `/admin/` → **Users** → **Add user**, sets a
  username and a starting password, and sends it to the teammate privately. Leave **Superuser status** off.
  Tick **Staff status** only if that person should also be able to open `/admin/`.
- **Locally on SQLite**, everyone makes their own account with `python manage.py createsuperuser`;
  it only exists in their own `db.sqlite3`.
- **The demo guest** (optional): set `DEMO_LOGIN` = `1` in Vercel's Environment Variables and redeploy.
  The login page then shows **Masuk sebagai Tamu**, which logs in as the shared account `tamu` with no
  password. The guest can open every page and see all data but cannot add, edit, delete or process
  anything. Remove the variable (and redeploy) to turn the button off. Any account put in the
  **Hanya Baca** group under `/admin/` → **Groups** is read-only in the same way.

## 4. Deploy on Vercel

1. vercel.com → **Add New… → Project** → import the GitHub repo. Vercel detects **Django** by itself;
   leave the build settings alone.
2. Before clicking Deploy, open **Environment Variables** and add:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the **Transaction pooler** string (port **6543**) |
   | `SECRET_KEY` | output of `python -c "import secrets; print(secrets.token_urlsafe(50))"` |

3. **Deploy**. After about a minute you get `https://<project>.vercel.app`.

Every push to `main` deploys again automatically. Each branch or PR gets its own preview URL.

Changing the schema later: edit `models.py`, run `makemigrations` and `migrate` on your laptop
(with the session pooler URL in `.env`), commit the new migration file, push.

New tables need Row Level Security too: copy the `khusus_postgres` step from migration `0005` into the new migration.

Migration `0006` creates two views on top of the tables. PostgreSQL refuses to change or remove a column a view uses, so a
migration that does that must drop the views first and create them again afterwards (`0007` shows how).

### Switching to the 15-table ERD

The team replaced the 17-table ERD with a 15-table one ([ADR 0003](docs/adr/0003-erd-15-tabel-tim.md)). The database must be reloaded: after the new code is pushed, run `python manage.py migrate`, then `python manage.py seed` with `.env` pointing at Supabase (`seed` wipes and reloads all tables, so the data on Supabase is replaced by the team's new data; masked file, or `--berkas logistik/data/insertgroup4.asli.sql` for the real one). Then run `python manage.py siapkan_demo` if the demo rows are needed.

### One-time switch to the 17-table ERD (history)

Migration `0004` **deletes the old 12 tables and their data**. Logins are kept. Do this once:

1. Ask the team to stop entering data.
2. Back up with the **old** code (commit `3455300`) and `.env` pointing at Supabase:
   `python manage.py dumpdata logistik -o <a folder outside this public repo>/backup.json`.
3. Push the new code. The site shows errors until step 4 is done.
4. Run `python manage.py migrate`, then `python manage.py seed` (this one time, on the empty tables).
5. Set `DATABASE_URL` in `.env` back to empty, and run the checklist below.

To undo: `python manage.py migrate logistik 0003`, put the old code back, then `python manage.py loaddata <backup.json>`.

## 5. Check the live site (Juleo)

- [ ] Opening the site while logged out shows the **Masuk** (login) page, not the dashboard
- [ ] A wrong password shows "Username atau password salah"; your real account logs you in
- [ ] Dashboard loads, the menu shows 15 tables, and your username shows at the bottom of the menu
- [ ] Page styling (CSS) loads on the login page and the dashboard
- [ ] Each list page opens; search works
- [ ] Add a Gudang, edit it, delete it
- [ ] Try deleting a Gudang that has SKUs: you get a red "tidak bisa dihapus" message
- [ ] Set Promo Reserved higher than On Hand on an Inventory List row: you get a validation error
- [ ] Take one order from Baru to Dikirim: On Hand drops and Riwayat Stok Detail has a new row
- [ ] Take one purchase from Dipesan to Selesai: On Hand rises
- [ ] **Keluar** (logout) sends you back to the login page, and the dashboard needs a login again
- [ ] With `DEMO_LOGIN=1`: **Masuk sebagai Tamu** opens the dashboard, the menu shows "Tamu (hanya baca)",
      and there are no Tambah/Ubah/Hapus/Proses buttons. Without it, the button is gone
- [ ] `/admin/` login works with the superuser account

## When something goes wrong

| What you see | Fix |
|---|---|
| `Server Error (500)` | Add `DEBUG=1` in Vercel env vars, redeploy, read the error, then remove it again |
| `relation "inventory_list" does not exist` | Step 2 wasn't run against this Supabase project. Run `migrate` with the session pooler URL |
| `password authentication failed` | Wrong password, or it has symbols. Reset it in Supabase → Database settings, letters and digits only |
| `prepared statement ... already exists` | Shouldn't happen: settings already turn prepared statements off. Check `DATABASE_URL` is the 6543 one |
| `DisallowedHost` or `CSRF verification failed` on a custom domain | Add env var `EXTRA_HOSTS=yourdomain.com` |
| Page has no styling | Redeploy; check the build log shows `collectstatic` ran |
| `RuntimeError: Set the SECRET_KEY` | Add `SECRET_KEY` in Vercel env vars |
| Slow first load after idle | Normal for serverless (cold start), a second or two |
| Can't log in on the live site, but you can locally | Your laptop account is in your own SQLite file. Ask the admin to create your account on the live site via `/admin/` |
| Login page reloads without an error after submitting on a custom domain | Add the domain to `EXTRA_HOSTS` (CSRF and secure cookies need it) |

## What changed in the code for deployment

- `panel/settings.py`: reads `DATABASE_URL`, `SECRET_KEY`, `DEBUG` from the environment (or `.env`);
  without `DATABASE_URL` it still uses local SQLite. For PostgreSQL it disables prepared statements and
  server-side cursors (required by Supabase's transaction pooler) and doesn't keep connections open
  between requests. Allows `*.vercel.app`, secure cookies on Vercel, `STATIC_ROOT` + WhiteNoise for CSS.
- `requirements.txt`: added `psycopg[binary]` (PostgreSQL driver), `dj-database-url`, `whitenoise`, `python-dotenv`.
- `vercel.json`: runs the function in Singapore (`sin1`).
- `logistik/migrations/0002_enable_rls_supabase.py`: Row Level Security on for all tables (PostgreSQL only).
- `.env.example`: template for your local `.env`, documenting every variable the app reads
  (`DATABASE_URL`, `SECRET_KEY`, `DEBUG`, `EXTRA_HOSTS`, `DB_SSL`).
- Login wall: every page requires a logged-in account (Django's `LoginRequiredMiddleware` in
  `panel/settings.py`); login/logout pages live at `/login/` and `/logout/` (`panel/urls.py`).
