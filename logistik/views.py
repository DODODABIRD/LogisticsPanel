"""CRUD screens for every table, built once and reused through registry.TABLES.

Every read and write goes through the Django ORM (Model.objects..., form.save(),
obj.delete()). The only SQL written by hand is in the migrations: two views and some
PostgreSQL-only constraints and security. The views are read through the ORM too.
"""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.models import Group
from django.db import models, transaction
from django.db.models import ProtectedError, Q
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.urls import reverse
from decimal import Decimal
from urllib.parse import urlencode

from django import forms

from . import denah
from . import models as m
from . import services
from .middleware import GRUP_HANYA_BACA
from .registry import KOLOM_RUPIAH, SLUG_BY_MODEL, TABLES, UTAMA, label_kolom


def _table(slug):
    if slug not in TABLES:
        raise Http404("Tabel tidak ditemukan")
    return TABLES[slug]


# Keys are free text (an invoice number may hold a "/"), so a key is escaped to fit
# in one URL segment: ~0 is "~", ~1 is "/", and ~- joins the parts of a composite key.
PK_SEP = "~-"


def _kode(nilai):
    return str(nilai).replace("~", "~0").replace("/", "~1")


def _dekode(teks):
    return teks.replace("~1", "/").replace("~0", "~")


def _pk_url(obj):
    """The row's key as one URL segment."""
    if obj._meta.is_composite_pk:
        return PK_SEP.join(_kode(v) for v in obj.pk)
    return _kode(obj.pk)


def _get(model, pk, kunci=False):
    """One row or 404. kunci=True locks it until the transaction ends."""
    if model._meta.is_composite_pk:
        pk = tuple(_dekode(x) for x in pk.split(PK_SEP))
        if len(pk) != len(model._meta.pk.fields):
            raise Http404("Kunci tidak valid")
    else:
        pk = _dekode(pk)
    return get_object_or_404(model.objects.select_for_update() if kunci else model, pk=pk)


def _cell(obj, name):
    """Return (text, link) for one column of one row, or (url, None, True) for an image."""
    value = getattr(obj, name)
    if value in (None, ""):
        return ("-", None)
    field = None if name in getattr(obj, "TURUNAN", {}) else obj._meta.get_field(name)  # None: calculated
    if field is not None and field.is_relation:
        return (str(value), ("detail", SLUG_BY_MODEL[type(value)], _pk_url(value)))
    if isinstance(field, models.URLField):  # every URL column holds an image link
        return (value, None, True)
    if name in KOLOM_RUPIAH:
        return (("-Rp " if value < 0 else "Rp ") + f"{abs(value):,.0f}".replace(",", "."), None)
    if isinstance(value, Decimal):  # a weight, size or rate
        return (f"{value.normalize():f}".replace(".", ","), None)
    return (value, None)


def _label(model, name):
    return label_kolom(model, name)


# Changed only by the actions in services.py, so stock and history always follow.
HANYA_LEWAT_PROSES = {
    m.OutboundPesanan: ("statuspesanan",),
    m.InboundPembelian: ("status_pembelian",),
    m.InboundDetailPembelian: ("jumlah_diterima", "jumlah_penerimaan_pembelian"),
    m.InventoryList: ("order_allocated", "on_the_way"),
}


def _form_class(model, editing):
    fields = [f.name for f in model._meta.fields
              if f.editable and f.name not in HANYA_LEWAT_PROSES.get(model, ())]
    widgets = {}
    for f in model._meta.fields:
        if f.get_internal_type() == "DateField":
            widgets[f.name] = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
        elif f.get_internal_type() == "DateTimeField":
            widgets[f.name] = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
    Form = modelform_factory(model, fields=fields, widgets=widgets)
    if editing:
        # The primary key is the row's identity: show it, but don't allow changing it.
        pk = model._meta.pk
        pk_names = [f.name for f in pk.fields] if model._meta.is_composite_pk else [pk.name]
        base_init = Form.__init__

        def __init__(self, *a, **kw):
            base_init(self, *a, **kw)
            for name in pk_names:
                self.fields[name].disabled = True
        Form.__init__ = __init__
    return Form


def dashboard(request):
    counts = [(slug, model._meta.verbose_name_plural, model.objects.count())
              for slug, (model, _) in TABLES.items()]
    counts_utama = [c for c in counts if c[0] in UTAMA]
    counts_lain = [c for c in counts if c[0] not in UTAMA]
    daftar_gudang, daftar_toko = services.pilihan_filter()
    gudang = request.GET.get("gudang", "")
    toko = request.GET.get("toko", "")
    gudang = gudang if gudang in daftar_gudang else ""
    toko = toko if toko in dict(daftar_toko) else ""

    pipeline = services.pipeline_pesanan(gudang, toko)
    jumlah = dict(pipeline)
    saran = services.saran_dashboard(gudang)
    tujuan = {"saran": reverse("saran-pembelian")}
    tindakan = [(t.teks, tujuan.get(t.tujuan) or _url_proses(services.PESANAN, t.tujuan))
                for t in services.perlu_tindakan(gudang, toko, len(saran))]
    stok_menipis = []
    for s in saran[:8]:
        # The create form accepts any field as GET prefill.
        beli = {"gudang_tujuan": s.gudang, **({"pemasok": s.pemasok} if s.pemasok else {})}
        stok_menipis.append({
            "s": s, "url_sku": reverse("detail", args=["inventory", _kode(s.sku)]),
            "url_beli": f"{reverse('create', args=['pembelian'])}?{urlencode(beli)}",
            "url_riwayat": reverse("kartu-stok-sku", args=[_kode(s.sku)]),
        })
    return render(request, "logistik/dashboard.html", {
        "counts_utama": counts_utama,
        "counts_lain": counts_lain,
        "pipeline": [(s, n, _url_proses(services.PESANAN, s), s in services.TAHAP_AKTIF and n > 0)
                     for s, n in pipeline],
        "ada_baru": jumlah.get("Baru", 0),
        "url_baru": _url_proses(services.PESANAN, "Baru"),
        "tindakan": tindakan,
        "stok_menipis": stok_menipis,
        "jumlah_saran": len(saran),
        # Escaped keys: an invoice number may hold a "/" (INV/2026/...).
        "pesanan_terbaru": [(_kode(o.id), o) for o in services.pesanan_terbaru(toko, gudang)],
        "daftar_gudang": daftar_gudang, "daftar_toko": daftar_toko,
        "gudang": gudang, "toko": toko,
    })


def list_view(request, slug):
    model, columns = _table(slug)
    qs = model.objects.all()
    related = [c for c in columns if c not in getattr(model, "TURUNAN", {}) and model._meta.get_field(c).is_relation]
    if related:
        qs = qs.select_related(*related)
    q = request.GET.get("q", "").strip()
    if q:
        cond = Q()
        for f in model._meta.fields:
            if f.concrete and f.is_relation:  # the parent's key, e.g. the Gudang name
                cond |= Q(**{f"{f.name}__{f.target_field.name}__icontains": q})
            elif f.get_internal_type() in ("CharField", "TextField"):
                cond |= Q(**{f"{f.name}__icontains": q})
        qs = qs.filter(cond)
    page = Paginator(qs, 20).get_page(request.GET.get("page"))
    rows = [(_pk_url(obj), [_cell(obj, c) for c in columns]) for obj in page]
    headers = [_label(model, c) for c in columns]
    return render(request, "logistik/list.html", {
        "slug": slug, "title": model._meta.verbose_name_plural,
        "headers": headers, "rows": rows, "page": page, "q": q,
    })


def detail_view(request, slug, pk):
    model, _ = _table(slug)
    obj = _get(model, pk)
    fields = [(f.verbose_name, _cell(obj, f.name)) for f in model._meta.fields
              if f.column]  # skips the composite key and the Rak link; their parts are listed
    fields += [(label, _cell(obj, nama)) for nama, label in getattr(model, "TURUNAN", {}).items()]

    # Child tables (reverse relations), e.g. Gudang -> Rak Area, Pesanan -> Detail Pesanan.
    children = []
    for rel in model._meta.related_objects:
        child_model = rel.related_model
        if child_model not in SLUG_BY_MODEL:
            continue
        child_slug = SLUG_BY_MODEL[child_model]
        cols = [c for c in TABLES[child_slug][1] if c != rel.field.name]
        items = getattr(obj, rel.get_accessor_name()).all()
        children.append({
            "title": child_model._meta.verbose_name_plural,
            "slug": child_slug,
            # Pre-fills the parent on the "+ Tambah" link; a Rak Area has two parts.
            "prefill": urlencode({anak.name: getattr(obj, induk.attname)
                                  for anak, induk in rel.field.related_fields}),
            "headers": [_label(child_model, c) for c in cols],
            "rows": [(_pk_url(c), [_cell(c, col) for col in cols]) for c in items],
        })
    return render(request, "logistik/detail.html", {
        "slug": slug, "title": model._meta.verbose_name, "obj": obj, "pk_url": _pk_url(obj),
        "fields": fields, "children": children,
    })


def _valid(form):
    """Form validation, plus the lock on orders that are already being processed."""
    if not form.is_valid():
        return False
    obj = form.instance
    # Django doesn't check this for composite keys; saving would overwrite the existing row.
    if obj._state.adding and obj._meta.is_composite_pk and type(obj).objects.filter(pk=obj.pk).exists():
        form.add_error(None, f"{obj._meta.verbose_name} {obj} sudah ada.")
        return False
    if alasan := services.alasan_terkunci(form.instance):
        form.add_error(None, alasan)
        return False
    return True


@transaction.atomic
def create_view(request, slug):
    model, _ = _table(slug)
    Form = _form_class(model, editing=False)
    # Pre-fill a parent when coming from a detail page, e.g. ?gudang=Gudang+Cakung
    initial = {k: v for k, v in request.GET.items()}
    form = Form(request.POST or None, initial=initial)
    if request.method == "POST" and _valid(form):
        obj = form.save()
        messages.success(request, f"{model._meta.verbose_name} {obj} berhasil ditambahkan.")
        return redirect("detail", slug=slug, pk=_pk_url(obj))
    return render(request, "logistik/form.html", {
        "slug": slug, "title": f"Tambah {model._meta.verbose_name}", "form": form,
    })


@transaction.atomic
def update_view(request, slug, pk):
    model, _ = _table(slug)
    obj = _get(model, pk, kunci=True)
    if alasan := services.alasan_terkunci(obj):
        messages.error(request, alasan)
        return redirect("detail", slug=slug, pk=pk)
    Form = _form_class(model, editing=True)
    form = Form(request.POST or None, instance=obj)
    if request.method == "POST" and _valid(form):
        form.save()
        messages.success(request, f"{model._meta.verbose_name} {obj} berhasil diubah.")
        return redirect("detail", slug=slug, pk=_pk_url(obj))
    return render(request, "logistik/form.html", {
        "slug": slug, "title": f"Ubah {model._meta.verbose_name} {obj}", "form": form, "obj": obj,
        "pk_url": _pk_url(obj),
    })


@transaction.atomic
def delete_view(request, slug, pk):
    model, _ = _table(slug)
    obj = _get(model, pk, kunci=True)
    if alasan := services.alasan_terkunci(obj, hapus=True):
        messages.error(request, alasan)
        return redirect("detail", slug=slug, pk=pk)
    if request.method == "POST":
        nama = f"{model._meta.verbose_name} {obj}"
        try:
            obj.delete()
        except ProtectedError as e:
            blockers = ", ".join(sorted({str(o) for o in e.protected_objects})[:5])
            messages.error(request, f"Tidak bisa dihapus karena masih dipakai oleh: {blockers}")
            return redirect("detail", slug=slug, pk=pk)
        messages.success(request, f"{nama} berhasil dihapus.")
        return redirect("list", slug=slug)
    return render(request, "logistik/confirm_delete.html", {
        "slug": slug, "title": model._meta.verbose_name, "obj": obj, "pk_url": pk,
    })


class AksiForm(forms.Form):
    """Only a confirmation. Subclasses add what their action needs."""

    def __init__(self, data, dokumen):
        super().__init__(data)

    def data_aksi(self):
        return self.cleaned_data


class KirimForm(AksiForm):
    no_paket = forms.CharField(label="No. Paket", max_length=50)


class DikirimForm(AksiForm):
    nomor_resi = forms.CharField(label="Nomor Resi (boleh kosong)", max_length=50, required=False)


class TerimaForm(AksiForm):
    """Two numbers per product that hasn't fully arrived."""

    def __init__(self, data, dokumen):
        super().__init__(data, dokumen)
        self.sku = [(sku, sisa) for sku, sisa in dokumen.sisa.items() if sisa]
        for i, (sku, sisa) in enumerate(self.sku):
            for nama, label in (("tiba", "jumlah tiba"), ("diterima", "masuk stok")):
                self.fields[f"{nama}_{i}"] = forms.IntegerField(
                    label=f"{sku}: {label} (sisa {sisa})", min_value=0, max_value=sisa, initial=sisa)

    def data_aksi(self):
        c = self.cleaned_data
        return {"jumlah": {sku: (c[f"tiba_{i}"], c[f"diterima_{i}"]) for i, (sku, _) in enumerate(self.sku)}}


FORM_AKSI = {("proses-pesanan", "kirim"): KirimForm, ("proses-pembelian", "dikirim"): DikirimForm,
             ("proses-pembelian", "terima"): TerimaForm}


def _url_proses(alur, status):
    return f"{reverse(alur.slug)}?{urlencode({'status': status})}"


def proses_list_view(request, alur):
    alur = services.ALUR[alur]
    tabs = services.jumlah_per_status(alur)
    status = request.GET.get("status")
    if status not in dict(tabs):
        # No tab asked for: land on the first one where staff can still act (not Selesai or Dibatalkan).
        bisa = {s for a in alur.aksi.values() for s in a.dari}
        status = next((s for s, n in tabs if n and s in bisa), tabs[0][0])
    q = request.GET.get("q", "").strip()
    page = services.daftar(alur, status, q, request.GET.get("page"))
    return render(request, "logistik/proses_list.html", {
        "slug": alur.slug, "alur": alur, "url_aksi": f"{alur.slug}-aksi", "tabs": tabs, "status": status, "q": q,
        "page": page, "rows": [(_kode(p.id), p) for p in page],
        "pilih_banyak": alur is services.PESANAN and status == "Baru" and len(page) > 0,
        "rute_ambil": alur is services.PESANAN and status == "Diproses" and len(page) > 0,
    })


@require_POST
def proses_banyak_view(request):
    pilihan = request.POST.getlist("pilih")
    berhasil, ditolak = services.proses_banyak(pilihan, akun=request.user.get_username())
    if not pilihan:
        messages.error(request, "Pilih minimal satu pesanan.")
    if berhasil:
        messages.success(request, f"{len(berhasil)} pesanan sekarang berstatus Diproses.")
    for id_, alasan in ditolak:
        messages.error(request, f"{id_}: {alasan}")
    return redirect(_url_proses(services.PESANAN, "Baru"))


def saran_pembelian_view(request):
    return render(request, "logistik/saran_pembelian.html", {
        "slug": "saran-pembelian", "rows": [(_kode(s.pk), s) for s in services.saran_pembelian()],
    })


def kartu_stok_list_view(request):
    q = request.GET.get("q", "").strip()
    page = services.daftar_kartu(q, request.GET.get("page"))
    return render(request, "logistik/kartu_stok_list.html", {
        "slug": "kartu-stok", "q": q, "page": page, "rows": [(_kode(k.sku), k) for k in page],
    })


def kartu_stok_view(request, pk):
    hasil = services.kartu_stok(_dekode(pk), request.GET.get("page"))
    if hasil is None:
        raise Http404("SKU tidak ditemukan")
    kartu, page = hasil
    return render(request, "logistik/kartu_stok.html", {
        "slug": "kartu-stok", "k": kartu, "page": page, "pk_url": pk,
    })


def proses_aksi_view(request, alur, pk, aksi):
    alur, pk = services.ALUR[alur], _dekode(pk)
    info = alur.aksi.get(aksi)
    dokumen = services.ringkasan(alur, pk)
    if info is None or dokumen is None:
        raise Http404("Aksi atau data tidak ditemukan")
    if dokumen.status not in info.dari:  # e.g. an old browser tab
        messages.error(request, alur.tolak(info, dokumen.status))
        return redirect(_url_proses(alur, dokumen.status))
    Form = FORM_AKSI.get((alur.slug, aksi), AksiForm)
    form = Form(request.POST if request.method == "POST" else None, dokumen)
    if request.method == "POST" and form.is_valid():
        try:
            status = alur.jalankan[aksi](pk, akun=request.user.get_username(), **form.data_aksi())
        except services.AksiDitolak as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"{alur.nama} {pk} sekarang berstatus {status}.")
            return redirect(_url_proses(alur, status))
    return render(request, "logistik/proses_aksi.html", {
        "slug": alur.slug, "alur": alur, "p": dokumen, "aksi": info, "form": form,
    })


def denah_gudang_view(request):
    gudang = denah.daftar_gudang()
    if not gudang:
        raise Http404("Belum ada Gudang")
    nama = request.GET.get("gudang")
    if nama not in dict(gudang):
        nama = gudang[0][0]
    metrik = request.GET.get("metrik")
    if metrik not in denah.METRIK:
        metrik = "status"
    pesanan = request.GET.get("pesanan", "").strip()
    rute = request.GET.get("rute") == "1" or bool(pesanan)
    d = denah.denah(nama, rute=rute, pesanan=pesanan or None)
    for info in d.rak.values():  # links for the side panel
        for b in info["sku"]:
            b["url"] = reverse("detail", args=["inventory", _kode(b["sku"])])
            b["kartu"] = reverse("kartu-stok-sku", args=[_kode(b["sku"])])
    return render(request, "logistik/denah_gudang.html", {
        "slug": "denah-gudang", "gudang": gudang, "d": d, "metrik": metrik, "metrik_semua": denah.METRIK,
        "rute": rute, "pesanan": pesanan, "ringkas": denah.ringkas_rute(d),
        "riwayat": None if rute else denah.riwayat(nama),
        "url_pesanan": [(p, _kode(p)) for p in d.rute_pesanan],
        "skala": list(enumerate(denah.SKALA, start=1)),
        "skala_js": denah.LEVEL,
        "legenda": [(st, *denah.LABEL_STATUS[st], d.hitung[st]) for st in denah.STATUS],
    })


@login_not_required
@require_POST
def login_tamu(request):
    """The demo guest: one shared read-only account with no password. Off unless DEMO_LOGIN=1."""
    if not settings.DEMO_LOGIN:
        raise Http404
    tamu, _ = get_user_model().objects.get_or_create(username="tamu")
    tamu.set_unusable_password()
    tamu.is_staff = tamu.is_superuser = False
    tamu.save()
    tamu.groups.add(Group.objects.get_or_create(name=GRUP_HANYA_BACA)[0])
    login(request, tamu, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("dashboard")
