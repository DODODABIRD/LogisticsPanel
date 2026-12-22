from django.conf import settings

from .middleware import hanya_baca
from .registry import GRUP


def menu(request):
    # (group, [(slug, label)], is the current page in this group)
    aktif = getattr(request, "resolver_match", None)
    aktif = aktif.kwargs.get("slug") if aktif else None
    return {"menu": [(grup, [(slug, model._meta.verbose_name_plural) for slug, (model, _) in tabel.items()],
                      aktif in tabel)
                     for grup, tabel in GRUP.items()],
            # Hides the add/edit/delete/process controls; the middleware refuses them anyway.
            "hanya_baca": hasattr(request, "user") and hanya_baca(request.user),
            "demo_login": settings.DEMO_LOGIN}
