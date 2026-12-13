from .registry import TABLES


def menu(request):
    return {"menu": [(slug, model._meta.verbose_name_plural) for slug, (model, _) in TABLES.items()]}
