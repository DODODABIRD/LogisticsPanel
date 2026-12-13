# 02: Panel live on Supabase + Vercel

**What to build:** Put the panel online at a `*.vercel.app` URL, backed by one shared Supabase PostgreSQL database in Singapore, so the whole team and the assessors can use it through their own staff logins (see `../spec.md`).

This ticket is done jointly. The administrator does the steps that need their accounts; the agent does the rest.

1. **Administrator:** creates the Supabase project (region Southeast Asia / Singapore, a database password of letters and digits only) and pastes the session-pooler connection string (port 5432) into the local `.env`.
2. **Agent:** runs `migrate` and then `seed` once against Supabase, and confirms that all 11 tables exist, have rows, and that Row Level Security is on.
3. **Administrator:** creates the superuser against Supabase interactively.
4. **Agent:** switches the GitHub repo to private (after confirming with the administrator). **Administrator:** commits and pushes ticket 01's work to `main`.
5. **Administrator:** imports the repo into Vercel and sets `DATABASE_URL` (transaction pooler, port 6543) and `SECRET_KEY` (a production value, not the one in the local `.env`) before the first deploy.
6. **Agent:** runs the live checklist from `DEPLOY.md` against the production URL and reports each result.
7. **Administrator:** creates a regular account for each teammate in `/admin/` and invites them as GitHub collaborators.

**Blocked by:** 01: Staff login wall + accurate env and deploy docs. The site must not be public without the login wall.

**Status:** ready-for-human

- [ ] The Supabase project exists in Singapore, and the session-pooler URL is in the local `.env` (never committed).
- [ ] `migrate` has been applied to Supabase, and all 11 tables are visible in the Supabase Table Editor.
- [ ] Supabase has been seeded exactly once, and every table has rows.
- [ ] The Supabase Security Advisor shows no "RLS disabled" errors.
- [ ] A superuser exists in the live database for the administrator.
- [ ] The GitHub repo is private.
- [ ] Vercel deploys `main` to production with `DATABASE_URL` (6543) and `SECRET_KEY` set, and debug off.
- [ ] Live checklist passes at the production URL:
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
