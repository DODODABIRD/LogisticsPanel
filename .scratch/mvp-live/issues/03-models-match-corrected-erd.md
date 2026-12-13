# 03: Models match the corrected ERD

**What to build:** Make the "ERD matches the tables 100%" check doable and true (see `../spec.md`).

The corrected 11-table ERD is committed in the repo's docs, so anyone can compare it with the database. Every table and column in the ERD is checked against the models and the generated schema: table names, column names, types, primary keys, foreign keys and their delete rules, uniqueness rules, and nullability. Each gap is either fixed with a normal migration or recorded as an intentional difference with its reason (e.g. the derived **Stok Siap Jual** and **Saldo Deposit** being computed rather than stored). The panel and its tests keep working after any fix. If ticket 02 is already done, the migration is also applied to the live Supabase database, without re-running `seed`.

**Blocked by:** None (can start immediately). In practice it waits for the administrator to provide the corrected ERD file.

**Status:** needs-info

- [ ] The administrator has added the corrected ERD file (`erd_corrected_11_tables.mmd`) to the repo's docs.
- [ ] A written comparison covers all 11 tables, listing every column as a match, a fixed mismatch, or an intentional difference with its reason.
- [ ] Every mismatch that should be fixed is fixed in the models with a new migration, and the models and migrations are in sync.
- [ ] `python manage.py test` passes after the fix.
- [ ] If the panel is already live, the migration has been applied to Supabase and the live site still passes the checklist. `seed` was not re-run.
