"""Supabase safety: switch on Row Level Security for every table in the public schema.

Supabase publishes the public schema through its REST "Data API". Without RLS,
anyone holding the project's public anon key could read or change these tables
directly, bypassing the website. With RLS on and no policies, the Data API sees
nothing, while Django (connecting as the table owner "postgres") works as normal.

Does nothing on SQLite. Safe to run on any PostgreSQL.
"""
from django.db import migrations

SQL = """
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;
"""


def enable_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(SQL)  # no params, so the %I in format() is left alone


class Migration(migrations.Migration):
    dependencies = [
        ("logistik", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("admin", "0003_logentry_add_action_flag_choices"),
        ("sessions", "0001_initial"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]
    operations = [migrations.RunPython(enable_rls, migrations.RunPython.noop)]
