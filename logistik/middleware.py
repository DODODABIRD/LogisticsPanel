"""Read-only accounts: users in the GRUP_HANYA_BACA group may look at every page but change nothing."""
from urllib.parse import urlsplit

from django.contrib import messages
from django.shortcuts import redirect
from django.urls import Resolver404, resolve
from django.utils.http import url_has_allowed_host_and_scheme

GRUP_HANYA_BACA = "Hanya Baca"
PESAN = "Akun tamu hanya bisa melihat data, tidak bisa mengubah."

# Pages that are only a form to change data: refused even on GET.
HALAMAN_UBAH = {"create", "update", "delete", "proses-pesanan-aksi", "proses-pembelian-aksi"}
# POSTs that change no data.
BOLEH_POST = {"logout", "login", "login-tamu"}


def hanya_baca(user):
    """True for a logged-in user in the read-only group. Cached on the user for the request."""
    if not user.is_authenticated:
        return False
    if not hasattr(user, "_hanya_baca"):
        user._hanya_baca = user.groups.filter(name=GRUP_HANYA_BACA).exists()
    return user._hanya_baca


def _nama(path):
    try:
        return resolve(path).url_name
    except Resolver404:
        return None


class HanyaBacaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        match = request.resolver_match
        if match.app_name == "admin" or not hanya_baca(request.user):
            return None  # /admin/ refuses non-staff by itself
        if request.method in ("GET", "HEAD", "OPTIONS"):
            if match.url_name not in HALAMAN_UBAH:
                return None
        elif match.url_name in BOLEH_POST:
            return None
        messages.error(request, PESAN)
        return redirect(self._kembali(request))

    @staticmethod
    def _kembali(request):
        """Back to the previous page, unless it is off-site or itself a refused page."""
        asal = request.META.get("HTTP_REFERER", "")
        if url_has_allowed_host_and_scheme(asal, {request.get_host()}, request.is_secure()):
            bagian = urlsplit(asal)
            if bagian.path != request.path and _nama(bagian.path) not in HALAMAN_UBAH | {None}:
                return asal
        return "dashboard"
