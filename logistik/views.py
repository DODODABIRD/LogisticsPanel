"""CRUD screens for every table, built once and reused through registry.TABLES.

Every read and write goes through the Django ORM (Model.objects..., form.save(),
obj.delete()); there is no raw SQL anywhere in the app.
"""
from django.contrib import messages
from django.core.exceptions import FieldDoesNotExist
from django.db.models import Count, F, ProtectedError, Q
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from decimal import Decimal

from django import forms

from . import models as m
from .registry import COMPUTED_LABELS, SLUG_BY_MODEL, TABLES


def _table(slug):
    if slug not in TABLES:
        raise Http404("Tabel tidak ditemukan")
    return TABLES[slug]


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
        return (str(target), ("detail", SLUG_BY_MODEL[type(target)], target.pk))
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


def _form_class(model, editing):
    fields = [f.name for f in model._meta.fields if f.editable]
    widgets = {}
    for f in model._meta.fields:
        if f.get_internal_type() == "DateField":
            widgets[f.name] = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
        elif f.get_internal_type() == "DateTimeField":
            widgets[f.name] = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
    Form = modelform_factory(model, fields=fields, widgets=widgets)
    if editing:
        # The primary key is the row's identity: show it, but don't allow changing it.
        pk_name = model._meta.pk.name
        base_init = Form.__init__

        def __init__(self, *a, **kw):
            base_init(self, *a, **kw)
            self.fields[pk_name].disabled = True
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
    rows = [(obj.pk, [_cell(obj, c) for c in columns]) for obj in page]
    headers = [_label(model, c) for c in columns]
    return render(request, "logistik/list.html", {
        "slug": slug, "title": model._meta.verbose_name_plural,
        "headers": headers, "rows": rows, "page": page, "q": q,
    })


def detail_view(request, slug, pk):
    model, _ = _table(slug)
    obj = get_object_or_404(model, pk=pk)
    fields = [(f.verbose_name, _cell(obj, f.name)) for f in model._meta.fields]
    fields += [(label, _cell(obj, name)) for name, label in COMPUTED_LABELS.items() if hasattr(obj, name)]

    # Child tables (reverse relations), e.g. Seller -> Produk, Pesanan -> Detail Pesanan.
    children = []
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
        children.append({
            "title": child_model._meta.verbose_name_plural,
            "slug": child_slug,
            "fk": rel.field.name,  # used to pre-fill the parent on the "+ Tambah" link
            "can_add": not (rel.one_to_one and items.exists()),
            "headers": [_label(child_model, c) for c in cols],
            "rows": [(c.pk, [_cell(c, col) for col in cols]) for c in items],
        })
    return render(request, "logistik/detail.html", {
        "slug": slug, "title": model._meta.verbose_name, "obj": obj,
        "fields": fields, "children": children,
    })


def create_view(request, slug):
    model, _ = _table(slug)
    Form = _form_class(model, editing=False)
    # Pre-fill a parent when coming from a detail page, e.g. ?pesanan=PSN-0001
    initial = {k: v for k, v in request.GET.items()}
    form = Form(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, f"{model._meta.verbose_name} {obj.pk} berhasil ditambahkan.")
        return redirect("detail", slug=slug, pk=obj.pk)
    return render(request, "logistik/form.html", {
        "slug": slug, "title": f"Tambah {model._meta.verbose_name}", "form": form,
    })


def update_view(request, slug, pk):
    model, _ = _table(slug)
    obj = get_object_or_404(model, pk=pk)
    Form = _form_class(model, editing=True)
    form = Form(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{model._meta.verbose_name} {obj.pk} berhasil diubah.")
        return redirect("detail", slug=slug, pk=obj.pk)
    return render(request, "logistik/form.html", {
        "slug": slug, "title": f"Ubah {model._meta.verbose_name} {obj.pk}", "form": form, "obj": obj,
    })


def delete_view(request, slug, pk):
    model, _ = _table(slug)
    obj = get_object_or_404(model, pk=pk)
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
        "slug": slug, "title": model._meta.verbose_name, "obj": obj,
    })
