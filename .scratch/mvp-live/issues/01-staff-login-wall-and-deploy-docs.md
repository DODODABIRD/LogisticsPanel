# 01: Staff login wall + accurate env and deploy docs

**What to build:** Make the panel safe and documented enough to put on the internet (see `../spec.md`).

A logged-out visitor who opens any panel URL is sent to a login page in Indonesian, styled like the rest of the panel. After logging in, they land on the page they originally asked for. Every page shows who is logged in and has a logout control. Django's admin keeps working. Accounts are only ever created by hand: none are created by `seed`, by a migration, or by anything committed.

A developer can configure the app from `.env.example` alone, because it now documents every environment variable the app reads, with a note on where each one is used (laptop vs Vercel). The administrator's local `.env` exists with a freshly generated secret key and a blank database URL. `DEPLOY.md` matches this repo exactly. It warns that `seed` wipes every table and must never be re-run against the live database, explains how staff accounts are created, and its live checklist includes logging in and out.

The automated tests keep every existing assertion but run as a logged-in staff user, and new tests prove the login wall holds. The agent leaves all changes uncommitted, with tests passing; the administrator reviews, commits and pushes to `main`.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [ ] A logged-out request to the dashboard, or to any table's list/detail/create/update/delete page, redirects to the login page and carries the original URL as the return target.
- [ ] The login page opens for a logged-out visitor, is in Indonesian, and uses the panel's look without showing the table menu.
- [ ] Correct credentials log the user in and send them to the requested page (or the dashboard). A wrong password re-renders the login page with an error.
- [ ] Every logged-in page shows the username and a logout control. Logging out ends the session, and the next panel request redirects to login.
- [ ] `/admin/` still answers and redirects to its own login, so the panel's login wall doesn't break the admin.
- [ ] Static files (CSS) still load for logged-out visitors on the login page.
- [ ] No user account or password is created by `seed`, migrations or any committed file. The test user exists only in the test fixture.
- [ ] Existing smoke tests (every page opens, Gudang create/update/delete, PROTECT refusal, Stok Booked validation, computed values) pass unchanged in what they assert, running as a logged-in user.
- [ ] All tests go through the HTTP test client; nothing tests middleware or settings in isolation.
- [ ] `.env.example` documents `DATABASE_URL`, `SECRET_KEY`, `DEBUG`, `EXTRA_HOSTS` and `DB_SSL`, each with a comment on where it is used.
- [ ] A local, gitignored `.env` exists with a generated `SECRET_KEY` and a blank `DATABASE_URL`, and the app still runs on SQLite with it.
- [ ] `DEPLOY.md` no longer mentions a `website` folder or a placeholder repo URL. It includes the never-re-seed warning, the account-creation steps (superuser via `createsuperuser`, teammates as regular accounts via `/admin/`), and login/logout in the live checklist.
- [ ] `python manage.py test` passes, and the changes are left uncommitted for the administrator to commit and push.
