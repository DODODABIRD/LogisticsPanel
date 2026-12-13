# 03: Models match the corrected ERD

**What to build:** Make the "ERD matches the tables 100%" check doable and true (see `../spec.md`).

The 12-table ERD (`docs/erd/erd.mmd`, which superseded the corrected 11-table one on 2026-12-13) is committed in the repo's docs, so anyone can compare it with the database. Every table and column in the ERD is checked against the models and the generated schema: table names, column names, types, primary keys, foreign keys and their delete rules, uniqueness rules, and nullability. Each gap is either fixed with a normal migration or recorded as an intentional difference with its reason (e.g. the derived **Stok Siap Jual** and **Saldo Deposit** being computed rather than stored). The panel and its tests keep working after any fix. If ticket 02 is already done, the migration is also applied to the live Supabase database, without re-running `seed`.

**Blocked by:** None (can start immediately). In practice it waits for the administrator to provide the corrected ERD file.

**Status:** done (2026-12-13)

- [x] The ERD file is in the repo: `docs/erd/erd.mmd` (12 tables, adds KOMPONEN_BUNDLE).
- [x] A written comparison (`docs/erd/erd-vs-models.md`) covers all 12 tables, listing every column as a match, a fixed mismatch, or an intentional difference with its reason.
- [x] Every mismatch that should be fixed is fixed in the models with a new migration (`0003_erd_12_tabel`), and the models and migrations are in sync.
- [x] `python manage.py test` passes after the fix (19 tests).
- [x] If the panel is already live, the migration has been applied to Supabase and the live site still passes the checklist. `seed` was not re-run. (Migration applied 2026-12-13 with no `seed`: Saldo Deposit unchanged for all 5 sellers, RLS on for `komponen_bundle`. The administrator ran the live checklist on 2026-12-13 and it passed.)
