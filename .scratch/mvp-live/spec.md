# Spec: MVP live (Panel Logistik on Supabase + Vercel, behind a login)

Status: ready-for-agent

## Problem Statement

The Panel Logistik starter already works on one laptop: all 11 ERD tables exist as models, the generic CRUD screens open, `seed` fills every table, and the smoke tests pass on SQLite. But the other six team members can't use it, and the assessors can't see it, unless each of them clones the repo and sets up Python. There is no shared database, so data one person enters is invisible to everyone else. If the panel were put online as it is, anyone who found the URL could create, edit or delete every **Seller**, **Pesanan** and **Mutasi Tagihan**, because there is no login. The deploy guide also has stale steps (a `website` folder that doesn't exist, a placeholder repo URL), and the env template doesn't list every setting the app reads. The ERD the models are meant to mirror isn't in the repo, so nobody can check the "ERD matches the tables 100%" requirement.

## Solution

The panel runs at one public `*.vercel.app` URL, backed by one shared Supabase PostgreSQL database in Singapore, and every page sits behind a staff login. Every teammate gets their own account and sees the same live data, seeded with the placeholder rows so every screen has something to show. The project lead is the only superuser and manages the other accounts through Django's admin. The repo stays public. The env template and deploy guide are accurate, so any teammate can run the panel locally against SQLite or against Supabase. The corrected ERD is committed to the repo and checked table by table against the models, but that check doesn't block going live.

## User Stories

1. As a staff member, I want to open the panel at a single public URL, so that I can work without installing Python or cloning the repo.
2. As a staff member, I want every panel page to require me to log in, so that strangers who find the URL can't see or change Seller data.
3. As a staff member, I want to be sent to a login page when I open any panel URL while logged out, so that I always know how to get in.
4. As a staff member, I want to land back on the page I originally requested after logging in, so that a shared deep link (e.g. one **Pesanan**) still works.
5. As a staff member, I want a login page in Indonesian that matches the rest of the panel, so that the panel feels like one tool.
6. As a staff member, I want a clear error when I type the wrong username or password, so that I know to try again rather than think the site is broken.
7. As a staff member, I want a logout link visible on every page, so that I can leave a shared lab computer safely.
8. As a staff member, I want to see who I'm logged in as, so that I notice when I'm on someone else's session.
9. As a staff member, I want all 11 tables in the menu on the live site, so that I can manage **Seller**, **Toko Integrasi**, **Gudang**, **Produk**, **Inventaris**, **Inbound**, **Detail Inbound**, **Pesanan**, **Detail Pesanan**, **Pengiriman** and **Mutasi Tagihan** online.
10. As a staff member, I want every list, detail, create, edit and delete screen to work on the live site exactly as it does locally, so that local testing means something.
11. As a staff member, I want the live database to start filled with the placeholder seed data, so that every screen has rows to show from day one.
12. As a staff member, I want the data I enter on the live site to be visible to every other teammate, so that we work on one shared dataset.
13. As a staff member, I want the live site to still refuse to delete a **Gudang** that has **Pesanan**, so that the PROTECT rules hold in production.
14. As a staff member, I want the live site to still reject **Stok Booked** greater than **Stok Fisik**, so that validation holds in production.
15. As a staff member, I want the live site to still show computed **Stok Siap Jual** and **Saldo Deposit**, so that derived values are right online.
16. As a staff member, I want the panel's CSS to load on the live site, so that it's usable and presentable.
17. As the panel administrator, I want to be the only superuser, so that only I can create, deactivate or delete accounts.
18. As the panel administrator, I want to create one account per teammate through Django's admin, so that everyone has their own login and nobody shares passwords.
19. As the panel administrator, I want teammates' accounts to be regular (non-superuser) accounts, so that a teammate can't accidentally delete other users.
20. As the panel administrator, I want Django's admin to keep working at its usual URL, so that I can manage accounts and inspect rows.
21. As the panel administrator, I want no passwords stored in the repo or the seed data, so that a leaked repo doesn't leak logins.
22. As the panel administrator, I want the GitHub repo to stay public, so that it stays open to read (decided 2026-12-13: it is never made private).
23. As the panel administrator, I want every push to `main` to redeploy the live site automatically, so that shipping a fix takes no extra steps.
24. As the panel administrator, I want the live site to fail loudly at startup if its secret key isn't configured, so that it never runs in production with the insecure development key.
25. As the panel administrator, I want debug pages off on the live site by default, so that stack traces and settings aren't shown to visitors.
26. As the panel administrator, I want the database's public REST API locked down by Row Level Security, so that only the panel can read or change the tables.
27. As a team developer, I want `.env.example` to list every environment variable the app reads, with a note on where each is used (laptop vs Vercel), so that I don't have to read the settings file to configure my machine.
28. As a team developer, I want a local `.env` with a generated secret key and an empty database URL, so that I can either run on SQLite right away or paste in the Supabase string.
29. As a team developer, I want to keep running the panel offline on SQLite with no `.env` at all, so that a missing internet connection never blocks me.
30. As a team developer, I want the deploy guide's steps to match this repo exactly (no `website` folder, the real repo), so that I can follow it without guessing.
31. As a team developer, I want the deploy guide to warn that `seed` wipes every table, so that nobody erases the team's real data by re-seeding the live database.
32. As a team developer, I want the deploy guide to explain how staff accounts are created, so that a new teammate knows to ask the administrator for an account.
33. As a team developer, I want the automated tests to keep passing with the login wall in place, so that `python manage.py test` stays a reliable "did I break it?" check.
34. As a team developer, I want a test proving that a logged-out visitor can't reach any panel page, so that the login wall can't be silently removed.
35. As a team developer, I want the corrected ERD committed in the repo, so that I can check model changes against it.
36. As an assessor, I want to open the live panel with an account I'm given, so that I can review the working website without running it myself.
37. As an assessor, I want the database tables to match the corrected ERD exactly, so that the ERD-to-schema audit passes.
38. As the QA member, I want a written live checklist (lists, search, create/edit/delete a **Gudang**, the PROTECT refusal, the **Stok Booked** validation, admin login, panel login/logout), so that I can confirm each deploy by hand.

## Implementation Decisions

- **Definition of "MVP running":** live on Vercel against Supabase PostgreSQL, reachable at a `*.vercel.app` URL, with every existing CRUD screen working. Business flows on top of the generic CRUD (e.g. a "proses pesanan" action that books stock) are out of scope.
- **Audience:** internal operator staff only. There is no per-**Seller** login and no data scoping: every logged-in staff member sees and can edit every row.
- **Login wall:** use Django's built-in site-wide login requirement (the login-required middleware available since Django 5.1) rather than decorating each view. Every panel route needs an authenticated user; the login page, logout and static files stay reachable without one.
- **Auth routes:** use Django's built-in login and logout views. They must be registered ahead of the panel's catch-all table routes. The table routes match any single path segment as a table slug, so a `login/` path registered after them would be captured as a table.
- **Login page:** a new template in Indonesian, styled with the existing base layout (without the table menu for logged-out visitors). After login the user goes to the page they originally requested, or the dashboard. Logout sends them to the login page.
- **Base layout:** shows the logged-in username and a logout control on every page. Logout is a POST, as Django 5 requires.
- **Accounts:** created by hand only. The administrator creates the superuser interactively against Supabase, then adds each teammate as a regular account through `/admin/`. No accounts or passwords are created by `seed`, migrations or any committed file.
- **Schema:** no schema changes in this spec. All `GUESS` decisions in the models (choice lists, `no_resi` empty until pickup, CASCADE/PROTECT rules, validation rules, signed **Mutasi Tagihan** nominal, seed data) are frozen as they are. Any mismatch found by the ERD audit is fixed later with a normal migration. The rule that a **Pesanan** ships from a single **Gudang** is intended and stays.
- **Environment configuration:** the app reads `DATABASE_URL`, `SECRET_KEY`, `DEBUG`, `EXTRA_HOSTS` and `DB_SSL` (plus the platform-set `VERCEL`). `.env.example` documents all five user-set variables. A local, gitignored `.env` is created with a freshly generated `SECRET_KEY` and a blank `DATABASE_URL`.
- **Database:** one Supabase project in Southeast Asia (Singapore), matching the Vercel function region. The laptop uses the session pooler (port 5432) for `migrate` and `seed`; Vercel uses the transaction pooler (port 6543). The existing settings already handle the transaction-pooler constraints, and the existing RLS migration locks the REST API.
- **Live data:** the live database is seeded once with the placeholder data. After that, `seed` must never be run against Supabase again, because it wipes all 11 tables.
- **Hosting:** Vercel imports the GitHub repo and detects Django on its own. The production environment needs `DATABASE_URL` (6543) and `SECRET_KEY`.
- **Who does what:** the administrator does the steps that need their accounts, plus all git commits and pushes: create the Supabase project, paste the session-pooler URL into `.env`, create the superuser, commit and push, import the repo into Vercel and set its env vars, invite teammates on GitHub. The agent does the rest: env files, login wall, tests, doc fixes, `migrate`/`seed` against Supabase, and the live checks.
- **Git flow:** all work goes directly to `main`; there are no feature branches or PRs. The agent never commits or pushes: it leaves changes in the working tree, and the administrator commits and pushes. Once Vercel is connected, every push to `main` is a production deploy.
- **Repo visibility:** the GitHub repo stays public and is never made private (administrator's decision, 2026-12-13). Secrets stay out of it: `.env` is gitignored and no accounts or passwords are committed.
- **Deploy guide:** remove the nonexistent `website` folder step and the placeholder repo URL, and add the never-re-seed warning, the account-creation steps and the login checks in the live checklist.
- **ERD:** the corrected ERD file goes into the repo under a docs folder. The table-by-table comparison against the models is its own piece of work and doesn't block going live.
- **Vocabulary:** Indonesian domain terms from the ERD are canonical (see `GLOSSARY.md`).

## Testing Decisions

- **One seam:** all automated tests drive the app over HTTP through Django's test client, as the existing smoke tests already do. Nothing tests middleware, settings or views in isolation.
- **What makes a good test here:** it asserts what a visitor sees (status code, redirect target, rendered text, whether a row exists afterwards), not how the login requirement is wired. Swapping the middleware for decorators should not break any test.
- **Existing tests:** the current smoke tests (every page opens, create/update/delete a **Gudang**, PROTECT refusal, **Stok Booked** over **Stok Fisik** validation, computed **Saldo Deposit** and **Stok Siap Jual**) keep their assertions and run as a logged-in staff user, created in the test fixture and not in `seed`.
- **New tests at the same seam:**
  - a logged-out request to the dashboard and to every table's list/detail/create/update/delete URL redirects to the login page, carrying the original URL as the return target
  - the login page opens (200) for a logged-out visitor
  - logging in with correct credentials redirects to the requested page, and a wrong password re-renders the login page with an error
  - logging out ends the session, so the next panel request redirects to login
  - `/admin/` still answers, redirecting to its own login, i.e. the panel's login wall doesn't break the admin
- **Prior art:** the panel's existing smoke tests, e.g. their loop over every registered table slug for the "every page opens" check, which the logged-out redirect test should mirror.
- **Deploy verification:** there is no automated seam for the live site. It is verified by hand against the deploy guide's live checklist after the first production deploy.

## Out of Scope

- Business flows on top of generic CRUD: "proses pesanan" booking **Stok Booked**, receiving an **Inbound** into **Stok Fisik**, generating **Mutasi Tagihan** fees.
- Per-**Seller** logins, roles beyond superuser vs regular, and any row-level data scoping.
- Self sign-up, password reset by email, and social login.
- Resolving the `GUESS` decisions in the models, and any schema change, including fixes from the ERD audit.
- Replacing the placeholder seed data with the team's real data.
- Styling and dashboard improvements beyond the login page and the logout control.
- A custom domain (supported via `EXTRA_HOSTS`, but not set up).
- An automated smoke script against the live URL.
- Splitting a **Pesanan** across more than one **Gudang**.

## Further Notes

- The app was verified to run locally as is on 2026-12-13: Python 3.12.4, all dependencies install, `check` passes, models and migrations are in sync, `migrate` and `seed` work, 5/5 tests pass, and the dashboard, lists and forms return 200.
- The Vercel and Supabase CLIs aren't installed; every dashboard step is done in the browser by the administrator.
- Once Vercel is connected, a broken push to `main` takes production down until the next push. Run `python manage.py test` before every push.
- Tickets: `issues/01` (staff login wall + env and deploy docs) → `issues/02` (live on Supabase + Vercel, blocked by 01); `issues/03` (models match the corrected ERD) waits on the ERD file. Large tickets by choice.
- `.scratch/` is committed to the repo so the whole team sees the spec and tickets. Tickets are tracked as local markdown files, not GitHub Issues.
