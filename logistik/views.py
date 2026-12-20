"""CRUD screens for every table, built once and reused through registry.TABLES.

Every read and write goes through the Django ORM (Model.objects..., form.save(),
obj.delete()); there is no raw SQL anywhere in the app.
"""
from django.contrib import messages
from django.core.exceptions import FieldDoesNotExist
from django.db import transaction
from django.db.models import Count, F, ProtectedError, Q
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from django.urls import reverse
from decimal import Decimal
from urllib.parse import urlencode

from django import forms

from . import models as m
from . import services
from .registry import COMPUTED_LABELS, SLUG_BY_MODEL, TABLES


def _table(slug):
    if slug not in TABLES:
        raise Http404("Tabel tidak ditemukan")
    return TABLES[slug]


PK_SEP = "~"  # joins the parts of a composite key in a URL, e.g. PRD-003~PRD-001


def _pk_url(obj):
    """The row's key as one URL segment."""
    if obj._meta.is_composite_pk:
        return PK_SEP.join(str(v) for v in obj.pk)
    return obj.pk


def _get(model, pk, kunci=False):
    """One row or 404. kunci=True locks it until the transaction ends."""
    if model._meta.is_composite_pk:
        parts = pk.split(PK_SEP)
        if len(parts) != len(model._meta.pk.fields):
            raise Http404("Kunci tidak valid")
        pk = tuple(parts)
    return get_object_or_404(model.objects.select_for_update() if kunci else model, pk=pk)


def _cell(obj, name):
    """Return (text, link) for one column of one row."""
    try:
        field = obj._meta.get_field(name)
    except FieldDoesNotExist:  # computed @property
        return (_fmt(getattr(obj, name)), None)
    if field.is_relation:
        target = getattr(obj, name)
        if target is None:
            return ("-", None)
        return (str(target), ("detail", SLUG_BY_MODEL[type(target)], _pk_url(target)))
    if field.choices:
        return (getattr(obj, f"get_{name}_display")(), None)
    return (_fmt(getattr(obj, name)), None)


def _fmt(value):
    if isinstance(value, bool):
        return "Ya" if value else "Tidak"
    if isinstance(value, Decimal):  # all decimals in this schema are Rupiah
        return ("-Rp " if value < 0 else "Rp ") + f"{abs(value):,.0f}".replace(",", ".")
    return "-" if value in (None, "") else value


def _label(model, name):
    try:
        return model._meta.get_field(name).verbose_name
    except FieldDoesNotExist:
        return COMPUTED_LABELS.get(name, name)


def _is_relation(model, name):
    try:
        return model._meta.get_field(name).is_relation
    except FieldDoesNotExist:
        return False


# Changed only by the actions in services.py, so stock and fees always follow.
HANYA_LEWAT_PROSES = {m.Pesanan: ("status_pesanan",)}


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
    # stok_siap_jual is not a column, so compute it in SQL with an F() expression
    stok_menipis = (m.Inventaris.objects.select_related("produk", "gudang")
                    .annotate(siap=F("stok_fisik") - F("stok_booked"))
                    .filter(siap__lt=10).order_by("siap")[:10])
    pesanan_terbaru = m.Pesanan.objects.select_related("toko", "gudang")[:8]
    pesanan_per_status = (m.Pesanan.objects.values("status_pesanan")
                          .annotate(jumlah=Count("id_pesanan")).order_by("status_pesanan"))
    return render(request, "logistik/dashboard.html", {
        "counts": counts,
        "stok_menipis": stok_menipis,
        "pesanan_terbaru": pesanan_terbaru,
        "pesanan_per_status": pesanan_per_status,
    })


def list_view(request, slug):
    model, columns = _table(slug)
    qs = model.objects.all()
    related = [c for c in columns if _is_relation(model, c)]
    if related:
        qs = qs.select_related(*related)
    q = request.GET.get("q", "").strip()
    if q:
        text_fields = [f.name for f in model._meta.fields
                       if f.get_internal_type() in ("CharField", "TextField", "EmailField")]
        cond = Q()
        for name in text_fields:
            cond |= Q(**{f"{name}__icontains": q})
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
              if f.editable]  # skips the composite-key pseudo-field; its parts are listed
    fields += [(label, _cell(obj, name)) for name, label in COMPUTED_LABELS.items() if hasattr(obj, name)]

    # Child tables (reverse relations), e.g. Seller -> Produk, Pesanan -> Detail Pesanan.
    children = []
    child_models = [rel.related_model for rel in model._meta.related_objects]
    for rel in model._meta.related_objects:
        child_model = rel.related_model
        if child_model not in SLUG_BY_MODEL:
            continue
        child_slug = SLUG_BY_MODEL[child_model]
        cols = [c for c in TABLES[child_slug][1] if c != rel.field.name]
        if rel.one_to_one:
            items = child_model.objects.filter(**{rel.field.name: obj})
        else:
            items = getattr(obj, rel.get_accessor_name()).all()
        title = child_model._meta.verbose_name_plural
        if child_models.count(child_model) > 1:  # e.g. Produk -> Komponen Bundle, twice
            title = f"{title} (sebagai {rel.field.verbose_name})"
        children.append({
            "title": title,
            "slug": child_slug,
            "fk": rel.field.name,  # used to pre-fill the parent on the "+ Tambah" link
            "can_add": not (rel.one_to_one and items.exists()),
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
    if alasan := services.alasan_terkunci(form.instance):
        form.add_error(None, alasan)
        return False
    return True


@transaction.atomic
def create_view(request, slug):
    model, _ = _table(slug)
    Form = _form_class(model, editing=False)
    # Pre-fill a parent when coming from a detail page, e.g. ?pesanan=PSN-0001
    initial = {k: v for k, v in request.GET.items()}
    form = Form(request.POST or None, initial=initial)
    if request.method == "POST" and _valid(form):
        obj = form.save()
        messages.success(request, f"{model._meta.verbose_name} {_pk_url(obj)} berhasil ditambahkan.")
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
        messages.success(request, f"{model._meta.verbose_name} {_pk_url(obj)} berhasil diubah.")
        return redirect("detail", slug=slug, pk=_pk_url(obj))
    return render(request, "logistik/form.html", {
        "slug": slug, "title": f"Ubah {model._meta.verbose_name} {_pk_url(obj)}", "form": form, "obj": obj,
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
        try:
            obj.delete()
        except ProtectedError as e:
            blockers = ", ".join(sorted({str(o) for o in e.protected_objects})[:5])
            messages.error(request, f"Tidak bisa dihapus karena masih dipakai oleh: {blockers}")
            return redirect("detail", slug=slug, pk=pk)
        messages.success(request, f"{model._meta.verbose_name} {pk} berhasil dihapus.")
        return redirect("list", slug=slug)
    return render(request, "logistik/confirm_delete.html", {
        "slug": slug, "title": model._meta.verbose_name, "obj": obj, "pk_url": pk,
    })


class KemasForm(forms.Form):
    nama_ekspedisi = forms.CharField(label="Nama Ekspedisi", max_length=50)
    layanan = forms.CharField(label="Layanan", max_length=50)
    ongkir = forms.DecimalField(label="Ongkir (Rp)", min_value=0, max_digits=12, decimal_places=2)


class KirimForm(forms.Form):
    no_resi = forms.CharField(label="No. Resi", max_length=50)


FORM_AKSI = {"kemas": KemasForm, "kirim": KirimForm}  # the other actions only need a confirmation


def _url_proses(status):
    return f"{reverse('proses-pesanan')}?{urlencode({'status': status})}"


def proses_list_view(request):
    tabs = services.jumlah_per_status()
    status = request.GET.get("status")
    if status not in dict(tabs):
        status = tabs[0][0]
    q = request.GET.get("q", "").strip()
    return render(request, "logistik/proses_list.html", {
        "slug": "proses-pesanan", "tabs": tabs, "status": status, "q": q,
        "page": services.daftar_pesanan(status, q, request.GET.get("page")),
    })


def proses_aksi_view(request, pk, aksi):
    info = services.AKSI.get(aksi)
    pesanan = services.ringkasan_pesanan(pk)
    if info is None or pesanan is None:
        raise Http404("Aksi atau pesanan tidak ditemukan")
    if pesanan.status not in info.dari:  # e.g. an old browser tab
        messages.error(request, info.tolak(pesanan.status))
        return redirect(_url_proses(pesanan.status))
    form = FORM_AKSI.get(aksi, forms.Form)(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            services.JALANKAN[aksi](pk, **form.cleaned_data)
        except services.AksiDitolak as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Pesanan {pk} sekarang berstatus {info.ke}.")
            return redirect(_url_proses(info.ke))
    return render(request, "logistik/proses_aksi.html", {
        "slug": "proses-pesanan", "p": pesanan, "aksi": info, "form": form,
    })
