# 02: Panel live on Supabase + Vercel

**What to build:** Put the panel online at a `*.vercel.app` URL, backed by one shared Supabase PostgreSQL database in Singapore, so the whole team and the assessors can use it through their own staff logins (see `../spec.md`).

This ticket is done jointly. The administrator does the steps that need their accounts; the agent does the rest.

1. **Administrator:** creates the Supabase project (region Southeast Asia / Singapore, a database password of letters and digits only) and pastes the session-pooler connection string (port 5432) into the local `.env`.
2. **Agent:** runs `migrate` and then `seed` once against Supabase, and confirms that all 11 tables exist, have rows, and that Row Level Security is on.
3. **Administrator:** creates the superuser against Supabase interactively.
4. **Administrator:** commits and pushes ticket 01's work to `main`. The repo stays public (decided 2026-12-13).
5. **Administrator:** imports the repo into Vercel and sets `DATABASE_URL` (transaction pooler, port 6543) and `SECRET_KEY` (a production value, not the one in the local `.env`) before the first deploy.
6. **Agent:** runs the live checklist from `DEPLOY.md` against the production URL and reports each result.
7. **Administrator:** creates a regular account for each teammate in `/admin/` and invites them as GitHub collaborators.

**Blocked by:** 01: Staff login wall + accurate env and deploy docs. The site must not be public without the login wall.

**Status:** ready-for-human

- [x] The Supabase project exists in Singapore, and its URL is in the local `.env` (never committed). The direct connection is used instead of the session pooler, see Comments.
- [x] `migrate` has been applied to Supabase, and all 11 tables are visible in the Supabase Table Editor.
- [x] Supabase has been seeded exactly once, and every table has rows.
- [x] The Supabase Security Advisor shows no "RLS disabled" errors.
- [x] A superuser exists in the live database for the administrator.
- [x] Ticket 01's work is pushed to `main` (commit `53d401e`). The repo stays public.
- [x] Vercel deploys `main` to production with `DATABASE_URL` (6543) and `SECRET_KEY` set, and debug off.
- [x] Live checklist passes at the production URL:
  - a logged-out visit redirects to login
  - login works
  - the dashboard loads and the menu shows all 11 tables
  - every list page opens and search works
  - a Gudang can be added, edited and deleted
  - deleting a Gudang that has Pesanan shows the "tidak bisa dihapus" message
  - Stok Booked > Stok Fisik shows a validation error
  - CSS loads
  - logout works
  - `/admin/` login works
- [ ] Every teammate has their own regular (non-superuser) account and a GitHub collaborator invite.

## Comments

**2026-12-13 (agent):** Steps 1 and 2 are done. Supabase project `dfrblwqgbololzpuvyqi` runs PostgreSQL 17.
- `.env` uses the **direct connection** (`db.<ref>.supabase.co:5432`), not the session pooler. The direct connection is IPv6-only, but this laptop reaches it. If another network fails, switch to the session-pooler string. Vercel still needs the **transaction pooler** (6543), because Vercel is IPv4-only.
- `migrate`: all 20 migrations applied, including `logistik.0002_enable_rls_supabase`.
- `seed`: run **once**. Row counts: seller 5, toko_integrasi 10, gudang 3, produk 14, inventaris 25, inbound 10, detail_inbound 25, pesanan 30, detail_pesanan 48, pengiriman 19, mutasi_tagihan 62. **Never run `seed` against Supabase again.**
- RLS: per `pg_class`, Row Level Security is on for all 21 tables in `public` (the 11 logistik tables plus Django's own), with 0 policies, so the public REST API gets no rows. The Security Advisor tick is left for the administrator to confirm in the dashboard. An extra live REST check with the publishable key was blocked by the agent's permission mode and wasn't run.
- `auth_user` is empty: step 3 (the superuser) is next.

**2026-12-13 (agent):** Step 3 is done. The administrator confirmed that the Security Advisor shows no "RLS disabled" errors and created the superuser `orlando` in a normal terminal (`createsuperuser` can't run through Claude Code's `!` prefix, because that has no stdin). The agent checked in Supabase: `orlando` is the only user, and is a superuser, staff and active. Next: step 5 (Vercel import + env vars), then step 6 (live checklist).

**2026-12-13 (agent):** Step 5 is done: the site is live at https://jwk-logistics.vercel.app/. The agent checked step 6 while logged out (it has no live credentials):
- PASS: a logged-out visit redirects to login, carrying `next`. `/` → `/login/?next=/`, and the same for `/logistik/` and `/gudang/`.
- PASS: `/login/` returns 200, titled "Masuk · Panel Logistik", with a CSRF token. The panel's CSS is an inline `<style>` in the base layout, so it ships with the page.
- PASS: static files are served. The admin CSS (`/static/admin/css/*.css`) returns 200 `text/css`, so collectstatic + WhiteNoise work.
- PASS: `/admin/` → `/admin/login/` (200).
- PASS: debug is off. An unknown URL shows no Django debug page.
- The logged-in items (login works, dashboard with 11 tables, lists + search, Gudang add/edit/delete, the PROTECT message, the Stok Booked validation, logout, admin login) are left for the administrator to check by hand.

**2026-12-13 (administrator, recorded by agent):** The logged-in half of the live checklist passes at https://jwk-logistics.vercel.app/: login (and the wrong-password error), the dashboard with 11 tables, lists + search, Gudang add/edit/delete, the PROTECT message, the Stok Booked validation, logout and `/admin/` login. Only step 7 is left: teammate accounts + GitHub collaborator invites.
