from .registry import GRUP


def menu(request):
    return {"menu": [(grup, [(slug, model._meta.verbose_name_plural) for slug, (model, _) in tabel.items()])
                     for grup, tabel in GRUP.items()]}
