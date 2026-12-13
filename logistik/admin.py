from django.contrib import admin

from .registry import TABLES

# Free backup UI at /admin/ (create a login with: python manage.py createsuperuser)
for model, _ in TABLES.values():
    admin.site.register(model)
