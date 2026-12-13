from django.contrib import admin

from .registry import TABLES

# Free backup UI at /admin/ (create a login with: python manage.py createsuperuser)
# Django admin can't show a table with a composite primary key (Komponen Bundle);
# that one is managed in the panel only.
for model, _ in TABLES.values():
    if not model._meta.is_composite_pk:
        admin.site.register(model)
