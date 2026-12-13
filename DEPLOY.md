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

```bash
cd website
python -m venv venv
# Windows: venv\Scripts\activate     macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env               # macOS/Linux: cp .env.example .env
```

Open `.env` and set `DATABASE_URL` to the **Session pooler** string (port 5432). Then:

```bash
python manage.py migrate             # creates the 11 tables (+ Django's own) in Supabase
python manage.py seed                # sample data
python manage.py createsuperuser     # optional, for /admin/
python manage.py runserver           # check http://127.0.0.1:8000 now shows Supabase data
```

In Supabase → **Table Editor** you should now see `seller`, `pesanan`, `inventaris` and the rest.
Migration `0002` turns on Row Level Security for every table, so Supabase's public REST API can't
read or change them; only the website can. The Security Advisor should show no "RLS disabled" errors.

## 3. Put the code on GitHub

Create a **private** repository and push the `website` folder as its root (where `manage.py` is).
`.gitignore` already keeps `.env`, `venv/` and `db.sqlite3` out. Never commit `.env`.

```bash
git init && git add . && git commit -m "Panel logistik starter"
git branch -M main
git remote add origin https://github.com/<you>/panel-logistik.git
git push -u origin main
```

Add the teammates as collaborators so they can push too.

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

- [ ] Dashboard loads and the menu shows 11 tables
- [ ] Each list page opens; search works
- [ ] Add a Gudang, edit it, delete it
- [ ] Try deleting a Gudang that has pesanan: you get a red "tidak bisa dihapus" message
- [ ] Set stok booked > stok fisik on an Inventaris: you get a validation error
- [ ] `/admin/` login works (if you made a superuser)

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

## What changed in the code for deployment

- `panel/settings.py`: reads `DATABASE_URL`, `SECRET_KEY`, `DEBUG` from the environment (or `.env`);
  without `DATABASE_URL` it still uses local SQLite. For PostgreSQL it disables prepared statements and
  server-side cursors (required by Supabase's transaction pooler) and doesn't keep connections open
  between requests. Allows `*.vercel.app`, secure cookies on Vercel, `STATIC_ROOT` + WhiteNoise for CSS.
- `requirements.txt`: added `psycopg[binary]` (PostgreSQL driver), `dj-database-url`, `whitenoise`, `python-dotenv`.
- `vercel.json`: runs the function in Singapore (`sin1`).
- `logistik/migrations/0002_enable_rls_supabase.py`: Row Level Security on for all tables (PostgreSQL only).
- `.env.example`: template for your local `.env`.
