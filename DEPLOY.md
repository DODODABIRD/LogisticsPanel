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
python manage.py migrate             # creates the 11 tables (+ Django's own) in Supabase
python manage.py seed                # sample data: run this ONCE, see the warning below
python manage.py createsuperuser     # your own login (required: every page needs one)
python manage.py runserver           # log in at http://127.0.0.1:8000 and check it shows Supabase data
```

> ⚠️ **Never run `seed` against Supabase again after the first time.** It deletes every row in all
> 11 tables before inserting the sample data, so it would wipe everything the team has entered.
> Before running `seed` on your laptop, check that `DATABASE_URL` in your `.env` is empty (SQLite).

In Supabase → **Table Editor** you should now see `seller`, `pesanan`, `inventaris` and the rest.
Migration `0002` turns on Row Level Security for every table, so Supabase's public REST API can't
read or change them; only the website can. The Security Advisor should show no "RLS disabled" errors.

## 3. Make the GitHub repo private

The code lives at **https://github.com/DODODABIRD/LogisticsPanel**. Make it private
(GitHub → repo → **Settings** → **Danger Zone** → **Change visibility** → Private), then add the teammates
under **Settings** → **Collaborators** so they can still pull and push.

`.gitignore` already keeps `.env`, `venv/` and `db.sqlite3` out. Never commit `.env`.

## Staff accounts

Every page of the panel needs a login; there is no public page except the login page itself.
Accounts are made by hand and are never created by `seed` or stored in the repo.

- **The panel admin (Orlando)** is the only superuser, created once with `python manage.py createsuperuser`
  while `.env` points at Supabase (step 2).
- **Each teammate** gets a regular account: the admin opens `/admin/` → **Users** → **Add user**, sets a
  username and a starting password, and sends it to the teammate privately. Leave **Superuser status** off.
  Tick **Staff status** only if that person should also be able to open `/admin/`.
- **Locally on SQLite**, everyone makes their own account with `python manage.py createsuperuser`;
  it only exists in their own `db.sqlite3`.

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

## 5. Check the live site (Juleo)

- [ ] Opening the site while logged out shows the **Masuk** (login) page, not the dashboard
- [ ] A wrong password shows "Username atau password salah"; your real account logs you in
- [ ] Dashboard loads, the menu shows 11 tables, and your username shows at the bottom of the menu
- [ ] Page styling (CSS) loads on the login page and the dashboard
- [ ] Each list page opens; search works
- [ ] Add a Gudang, edit it, delete it
- [ ] Try deleting a Gudang that has pesanan: you get a red "tidak bisa dihapus" message
- [ ] Set stok booked > stok fisik on an Inventaris: you get a validation error
- [ ] **Keluar** (logout) sends you back to the login page, and the dashboard needs a login again
- [ ] `/admin/` login works with the superuser account

## When something goes wrong

| What you see | Fix |
|---|---|
| `Server Error (500)` | Add `DEBUG=1` in Vercel env vars, redeploy, read the error, then remove it again |
| `relation "pesanan" does not exist` | Step 2 wasn't run against this Supabase project. Run `migrate` with the session pooler URL |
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
