"""Order and purchase rules ("Proses Pesanan", "Proses Pembelian").
Rules: .scratch/proses-pesanan/spec.md

Every rule and query of the two flows lives here. The views and templates only
get plain data (dataclasses, strings), never model objects. If the ERD changes,
rewrite the inside of this file and the screens can stay as they are.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import wraps

from django.core.paginator import Paginator
from django.db import IntegrityError, models, transaction
from django.db.models import Count, Q
from django.utils import timezone

from . import models as m

# Only these orders hold Order Allocated: Baru has not booked yet, Dikirim has left.
STATUS_BOOKED = ("Diproses", "Menunggu Pickup")


class AksiDitolak(Exception):
    """An action that breaks a rule. The message is shown to staff."""


@dataclass(frozen=True)
class Aksi:
    kode: str
    label: str
    dari: tuple
    ke: str
    keterangan: str
    bahaya: bool = False


@dataclass
class Alur:
    """One kind of document that moves through its statuses by actions only."""
    slug: str
    tabel: str            # slug of its table in the registry
    nama: str
    model: type[models.Model]
    kolom_status: str
    kolom_waktu: str
    cari: tuple           # columns the search box looks in
    judul: list           # column headers of the list
    aksi: dict
    jalankan: dict = field(default_factory=dict)  # kode -> function(id, akun=..., **data)

    def status(self, obj):
        return getattr(obj, self.kolom_status)

    def tolak(self, aksi, status):
        return f"{self.nama} berstatus {status}, jadi aksi {aksi.label} tidak bisa dilakukan."


PESANAN = Alur(
    "proses-pesanan", "pesanan", "Pesanan", m.OutboundPesanan, "statuspesanan", "waktupesanan",
    ("nomorpesanan", "namapembeli", "toko__nama_toko", "toko__idtoko"), ["Nomor Pesanan", "Toko", "Pembeli", "Waktu"],
    {a.kode: a for a in [
        Aksi("proses", "Proses", ("Baru",), "Diproses", "Stok untuk pesanan ini akan dialokasikan."),
        Aksi("kemas", "Kemas", ("Diproses",), "Menunggu Pickup", "Barang sudah diambil dari rak dan dikemas."),
        Aksi("kirim", "Kirim", ("Menunggu Pickup",), "Sudah Dikirim",
             "Barang keluar dari gudang: On Hand dikurangi dan riwayat stok dicatat."),
        Aksi("selesai", "Selesaikan", ("Sudah Dikirim",), "Selesai", "Pesanan sudah diterima oleh pembeli."),
        Aksi("batalkan", "Batalkan", ("Baru", "Diproses", "Menunggu Pickup"), "Dibatalkan",
             "Pesanan dibatalkan dan stok yang sudah dialokasikan dilepas.", bahaya=True),
    ]})

PEMBELIAN = Alur(
    "proses-pembelian", "pembelian", "Pembelian", m.InboundPembelian, "status_pembelian", "waktu_dibuat",
    ("nomor_pembelian", "nomor_resi", "nomor_pesanan_1688", "pemasok__pemasok"),
    ["Nomor Pembelian", "Pemasok", "Gudang Tujuan", "Dibuat"],
    {a.kode: a for a in [
        Aksi("dikirim", "Tandai Dikirim", ("Dipesan",), "Dikirim",
             "Pemasok sudah mengirim barang. Jumlahnya masuk ke On The Way."),
        Aksi("terima", "Terima", ("Dikirim", "Diterima Sebagian"), "Selesai",
             "Isi jumlah yang tiba sekarang dan berapa yang layak masuk stok. "
             "Jika belum semua tiba, status menjadi Diterima Sebagian."),
        # GUESS: once something has arrived, the purchase can't be cancelled.
        Aksi("batalkan", "Batalkan", ("Dipesan", "Dikirim"), "Dibatalkan",
             "Pembelian dibatalkan dan jumlahnya dikeluarkan dari On The Way.", bahaya=True),
    ]})

ALUR = {a.slug: a for a in (PESANAN, PEMBELIAN)}


# ---------- reads ----------

@dataclass
class Baris:
    id: str
    status: str
    sel: list   # values under Alur.judul, starting with the id
    aksi: list


@dataclass
class Ringkasan(Baris):
    info: list = field(default_factory=list)          # [(label, value)]
    judul_barang: list = field(default_factory=list)
    barang: list = field(default_factory=list)        # [{"sel": [...], "masalah": text or ""}]
    sisa: dict = field(default_factory=dict)          # purchases: {sku: units still to arrive}


def _data_baris(alur, obj):
    status = alur.status(obj)
    if alur is PESANAN:
        sel = [obj.pk, str(obj.toko), obj.namapembeli, obj.waktupesanan]
    else:
        sel = [obj.pk, obj.pemasok_id, obj.gudang_tujuan_id, obj.waktu_dibuat]
    return {"id": obj.pk, "status": status, "sel": sel,
            "aksi": [a for a in alur.aksi.values() if status in a.dari]}


def _semua(alur):
    return alur.model.objects.select_related("toko" if alur is PESANAN else "pemasok")


def daftar(alur, status, q="", halaman=None):
    """One page of Baris with this status, oldest first."""
    qs = _semua(alur).filter(**{alur.kolom_status: status}).order_by(alur.kolom_waktu, "pk")
    if q:
        cocok = Q()
        for kolom in alur.cari:
            cocok |= Q(**{f"{kolom}__icontains": q})
        qs = qs.filter(cocok)
    page = Paginator(qs, 20).get_page(halaman)
    page.object_list = [Baris(**_data_baris(alur, o)) for o in page.object_list]
    return page


def jumlah_per_status(alur):
    """[(status, count)] for every status, in flow order, including empty ones."""
    ada = {r[alur.kolom_status]: r["n"]
           for r in alur.model.objects.order_by().values(alur.kolom_status).annotate(n=Count("pk"))}
    return [(status, ada.get(status, 0)) for status, _ in alur.model.STATUS]


def ringkasan(alur, id_):
    """The document with its goods, or None if it doesn't exist."""
    obj = _semua(alur).filter(pk=id_).first()
    if obj is None:
        return None
    r = Ringkasan(**_data_baris(alur, obj))
    r.info = list(zip(alur.judul[1:], r.sel[1:]))
    if alur is PESANAN:
        r.judul_barang = ["SKU", "Gudang", "Rak", "Jumlah", "Available"]
        for d in obj.detail.select_related("skugudang"):
            inv = d.skugudang
            kurang = r.status == "Baru" and inv.tersedia < d.jumlah
            r.barang.append({"sel": [str(inv), inv.warehouse, inv.shelf, d.jumlah, inv.tersedia],
                             "masalah": "Stok kurang" if kurang else ""})
    else:
        r.judul_barang = ["SKU", "Dibeli", "Sudah tiba", "Masuk stok"]
        detail = list(obj.detail.select_related("nomor_sku"))
        stok = m.InventoryList.objects.in_bulk([d.nomor_sku_id for d in detail])
        for d in detail:
            r.barang.append({
                "sel": [str(d.nomor_sku), d.jumlah_pembelian, d.jumlah_penerimaan_pembelian, d.jumlah_diterima],
                "masalah": _masalah_sku(stok.get(d.nomor_sku_id), obj)})
            r.sisa[d.nomor_sku_id] = d.jumlah_pembelian - d.jumlah_penerimaan_pembelian
    return r


# ---------- stock helpers ----------

def _kunci_stok(sku):
    """Lock these stock rows. Returns {sku: InventoryList}."""
    # Always lock in key order, so two actions can't wait for each other.
    return {i.pk: i for i in m.InventoryList.objects.select_for_update()
            .filter(pk__in=list(sku)).order_by("pk")}


def _stok_pesanan(pesanan):
    """[(stock row, units)] of the order, locked."""
    butuh = {d.skugudang_id: d.jumlah for d in pesanan.detail.all()}
    stok = _kunci_stok(butuh)
    return [(stok[sku], butuh[sku]) for sku in sorted(butuh)]


def _lepas_alokasi(inv, n):
    if inv.order_allocated < n:
        raise AksiDitolak(f"Data stok {inv.pk} tidak cocok dengan pesanan ini "
                          f"(allocated {inv.order_allocated}, butuh {n}). Periksa Inventory List dulu.")
    inv.order_allocated -= n


def _masalah_sku(inv, pembelian):
    """Why goods of this purchase can't go into this stock row, or ""."""
    if inv is None:
        return "SKU belum ada di Inventory List"
    if inv.warehouse != pembelian.gudang_tujuan_id:
        return f"SKU disimpan di {inv.warehouse}, bukan {pembelian.gudang_tujuan_id}"
    return ""


def _stok_pembelian(pembelian, periksa=True):
    """({sku: detail}, {sku: locked stock row}) of the purchase."""
    detail = {d.nomor_sku_id: d for d in pembelian.detail.all()}
    if not detail:
        raise AksiDitolak("Pembelian belum punya barang (Detail Pembelian).")
    stok = _kunci_stok(detail)
    if periksa:
        masalah = [f"{sku}: {x}" for sku in sorted(detail) if (x := _masalah_sku(stok.get(sku), pembelian))]
        if masalah:
            raise AksiDitolak(f"Barang tidak bisa masuk stok. {'; '.join(masalah)}.")
    return detail, stok


def _id_baru(model, awalan):
    """Next free ID, e.g. RWY-0026. Two at once can clash; _aksi turns that into an error message."""
    cocok = (re.fullmatch(re.escape(awalan) + r"([0-9]+)", pk)
             for pk in model.objects.filter(pk__startswith=awalan).values_list("pk", flat=True))
    return f"{awalan}{max((int(x.group(1)) for x in cocok if x), default=0) + 1:04}"


# ---------- actions ----------

def _aksi(alur, kode):
    """Run an action on the locked row, all or nothing, then move it to the next status.

    The function may return a different next status. The wrapper returns the new status.
    """
    aksi = alur.aksi[kode]

    def decorator(fn):
        @wraps(fn)
        def wrapper(id_, akun="", **data):
            try:
                with transaction.atomic():
                    obj = alur.model.objects.select_for_update().filter(pk=id_).first()
                    if obj is None:
                        raise AksiDitolak(f"{alur.nama} tidak ditemukan.")
                    # Checked after locking, so a double click can't run the action twice.
                    if alur.status(obj) not in aksi.dari:
                        raise AksiDitolak(alur.tolak(aksi, alur.status(obj)))
                    ke = fn(obj, akun, **data) or aksi.ke
                    setattr(obj, alur.kolom_status, ke)
                    obj.save()
                    return ke
            except IntegrityError as e:
                raise AksiDitolak("Data bentrok dengan perubahan lain. Silakan coba lagi.") from e
        alur.jalankan[kode] = wrapper
        return wrapper
    return decorator


@_aksi(PESANAN, "proses")
def proses(pesanan, akun):
    stok = _stok_pesanan(pesanan)
    if not stok:
        raise AksiDitolak("Pesanan belum punya barang (Detail Pesanan).")
    kurang = [f"{inv} (butuh {n}, available {inv.tersedia})" for inv, n in stok if inv.tersedia < n]
    if kurang:
        raise AksiDitolak(f"Stok tidak cukup: {'; '.join(kurang)}.")
    for inv, n in stok:
        inv.order_allocated += n
        inv.save(update_fields=["order_allocated"])


@_aksi(PESANAN, "kemas")
def kemas(pesanan, akun):
    pass  # only the status changes


def _catat_riwayat(jenis, akun, toko_id=None, nopaket=None):
    """A new stock history entry (No. Daftar) with its event (Peristiwa Stok); add the lines with _catat_baris."""
    riwayat = m.RiwayatStokMarketplace.objects.create(
        nodaftar=_id_baru(m.RiwayatStokMarketplace, "RWY-"), toko_id=toko_id, nopaket=nopaket)
    m.PeristiwaStok.objects.create(nodaftar=riwayat, jenis=jenis, akun=akun)
    return riwayat


def _catat_baris(riwayat, jenis, inv, perubahan):
    m.RiwayatStokDetail.objects.create(nodaftar=riwayat.pk, jenis=jenis, nomor_sku_id=inv.pk,
                                       stok_awal=inv.on_hand, perubahan=perubahan)


@_aksi(PESANAN, "kirim")
def kirim(pesanan, akun, *, no_paket):
    riwayat = _catat_riwayat("Penjualan", akun, pesanan.toko_id, no_paket)
    for inv, n in _stok_pesanan(pesanan):
        _lepas_alokasi(inv, n)
        if inv.on_hand < n:
            raise AksiDitolak(f"On Hand {inv.pk} hanya {inv.on_hand}, butuh {n}. Periksa Inventory List dulu.")
        _catat_baris(riwayat, "Penjualan", inv, -n)
        inv.on_hand -= n
        inv.save(update_fields=["order_allocated", "on_hand"])


@_aksi(PESANAN, "selesai")
def selesaikan(pesanan, akun):
    pass  # only the status changes


@_aksi(PESANAN, "batalkan")
def batalkan(pesanan, akun):
    if pesanan.statuspesanan in STATUS_BOOKED:
        for inv, n in _stok_pesanan(pesanan):
            _lepas_alokasi(inv, n)
            inv.save(update_fields=["order_allocated"])


@_aksi(PEMBELIAN, "dikirim")
def tandai_dikirim(pembelian, akun, *, nomor_resi=""):
    detail, stok = _stok_pembelian(pembelian)
    for sku, d in detail.items():
        stok[sku].on_the_way += d.jumlah_pembelian
        stok[sku].save(update_fields=["on_the_way"])
    pembelian.nomor_resi = nomor_resi or pembelian.nomor_resi
    pembelian.waktu_dikirim = timezone.now()


@_aksi(PEMBELIAN, "terima")
def terima(pembelian, akun, *, jumlah):
    """jumlah = {sku: (units that arrived now, units of those accepted into stock)}.

    Every receipt with units accepted into stock writes a stock history entry (Pembelian, no shop).
    """
    detail, stok = _stok_pembelian(pembelian)
    if not any(tiba for tiba, _ in jumlah.values()):
        raise AksiDitolak("Isi jumlah tiba untuk minimal satu barang.")
    riwayat = None
    for sku, (tiba, diterima) in sorted(jumlah.items()):
        d = detail.get(sku)
        if d is None:
            raise AksiDitolak(f"{sku} tidak ada di pembelian ini.")
        sisa = d.jumlah_pembelian - d.jumlah_penerimaan_pembelian
        if not 0 <= tiba <= sisa:
            raise AksiDitolak(f"{sku}: jumlah tiba {tiba} melebihi sisa pembelian {sisa}.")
        if not 0 <= diterima <= tiba:
            raise AksiDitolak(f"{sku}: jumlah masuk stok {diterima} melebihi jumlah tiba {tiba}.")
        inv = stok[sku]
        d.jumlah_penerimaan_pembelian += tiba
        d.jumlah_diterima += diterima
        d.save(update_fields=["jumlah_penerimaan_pembelian", "jumlah_diterima"])
        if diterima:
            riwayat = riwayat or _catat_riwayat("Pembelian", akun)
            _catat_baris(riwayat, "Pembelian", inv, diterima)
        inv.on_hand += diterima
        inv.on_the_way = max(inv.on_the_way - tiba, 0)
        inv.save(update_fields=["on_hand", "on_the_way"])
    pembelian.waktu_diterima = timezone.now()
    if any(d.jumlah_penerimaan_pembelian < d.jumlah_pembelian for d in detail.values()):
        return "Diterima Sebagian"


@_aksi(PEMBELIAN, "batalkan")
def batalkan_pembelian(pembelian, akun):
    if pembelian.status_pembelian == "Dikirim":
        detail, stok = _stok_pembelian(pembelian, periksa=False)
        for sku, inv in stok.items():
            inv.on_the_way = max(inv.on_the_way - detail[sku].jumlah_pembelian, 0)
            inv.save(update_fields=["on_the_way"])


# ---------- several orders at once ----------

def proses_banyak(id_pesanan, akun=""):
    """Run Proses on each order, oldest first. Returns ([processed ids], [(refused id, reason)]).

    Every order is its own transaction, so a refused order doesn't undo the others.
    """
    berhasil, ditolak = [], []
    urut = (m.OutboundPesanan.objects.filter(pk__in=id_pesanan).order_by("waktupesanan", "pk")
            .values_list("pk", flat=True))
    for id_ in list(urut):
        try:
            proses(id_, akun=akun)
        except AksiDitolak as e:
            ditolak.append((id_, str(e)))
        else:
            berhasil.append(id_)
    return berhasil, ditolak


# ---------- reports (read from the database views) ----------

def saran_pembelian():
    """SKUs that need buying, grouped by supplier; SKUs without a supplier come last."""
    return (m.SaranPembelian.objects.filter(saran__gt=0).select_related("sku")
            .order_by(models.F("pemasok").asc(nulls_last=True), "-saran", "pk"))


# ---------- dashboard (read only) ----------

# The order flow without the dead end, then the dead end set apart.
TAHAP_AKTIF = ("Baru", "Diproses", "Menunggu Pickup")  # staff still has to act


def _pesanan_saring(gudang="", toko=""):
    """Orders, optionally only those of one shop or holding stock of one warehouse."""
    qs = m.OutboundPesanan.objects.all()
    if toko:
        qs = qs.filter(toko_id=toko)
    if gudang:
        qs = qs.filter(pk__in=m.OutboundDetailPesanan.objects.filter(skugudang__warehouse=gudang)
                       .values("nomorpesanan_id"))
    return qs


def pilihan_filter():
    """([warehouse names], [(shop id, shop name)]) for the dashboard filter."""
    return (list(m.Gudang.objects.order_by("pk").values_list("pk", flat=True)),
            list(m.TokoMarketplace.objects.order_by("pk").values_list("pk", "nama_toko")))


def pipeline_pesanan(gudang="", toko=""):
    """[(status, count)] in flow order, with Dibatalkan last."""
    ada = {r["statuspesanan"]: r["n"] for r in
           _pesanan_saring(gudang, toko).order_by().values("statuspesanan").annotate(n=Count("pk"))}
    return [(s, ada.get(s, 0)) for s, _ in m.OutboundPesanan.STATUS]


def _hari(waktu):
    return max((timezone.localdate() - timezone.localtime(waktu).date()).days, 0)


def _teks_hari(n):
    return "hari ini" if n == 0 else f"{n} hari"


@dataclass
class SaranBaris:
    sku: str
    on_hand: int
    order_allocated: int
    tersedia: int
    stock_alert: int
    on_the_way: int
    saran: int
    pemasok: str
    gudang: str
    alasan: str
    kritis: bool    # nothing left to sell


def _alasan(s):
    inv = s.sku
    if s.available <= 0:
        return "Habis"
    if s.available <= s.stock_alert:
        return f"Tersisa {s.available}, batas minimum {s.stock_alert}"
    # The rule that listed it (v_saran_pembelian): posisi <= titik_pesan (14 days of sales + Stock Alert).
    return f"Posisi stok {s.posisi}, perlu {s.titik_pesan} untuk 14 hari"


def saran_dashboard(gudang=""):
    """Everything on the Saran Pembelian page (same source), optionally of one warehouse; most units first."""
    qs = saran_pembelian()
    if gudang:
        qs = qs.filter(sku__warehouse=gudang)
    return [SaranBaris(s.pk, s.sku.on_hand, s.sku.order_allocated, s.available, s.stock_alert, s.on_the_way,
                       s.saran, s.pemasok or "", s.sku.warehouse, _alasan(s), s.available <= 0)
            for s in sorted(qs, key=lambda s: -s.saran)]


@dataclass
class Tindakan:
    teks: str
    tujuan: str     # an order status (a tab of Proses Pesanan) or "saran"


def perlu_tindakan(gudang="", toko="", jumlah_saran=None):
    """At most three short lines on what staff should do now, most urgent first."""
    qs = _pesanan_saring(gudang, toko)
    if jumlah_saran is None:
        jumlah_saran = len(saran_dashboard(gudang))
    baris = {}
    for status, kalimat in (("Baru", "menunggu diproses"), ("Diproses", "belum dikemas"),
                            ("Menunggu Pickup", "belum dikirim")):
        n, tertua = qs.filter(statuspesanan=status).aggregate(n=Count("pk"), t=models.Min("waktupesanan")).values()
        if n:
            baris[status] = Tindakan(f"{n} pesanan {status} {kalimat}, tertua {_teks_hari(_hari(tertua))}", status)
    hasil = [baris[s] for s in ("Baru", "Diproses") if s in baris]
    if jumlah_saran:
        hasil.append(Tindakan(f"{jumlah_saran} SKU perlu dibeli", "saran"))
    if "Menunggu Pickup" in baris and len(hasil) < 3:
        hasil.insert(len(hasil) - (1 if jumlah_saran else 0), baris["Menunggu Pickup"])
    return hasil


@dataclass
class PesananRingkas:
    id: str
    toko: str
    pembeli: str
    waktu: str
    status: str


def _waktu_ringkas(waktu):
    w = timezone.localtime(waktu)
    selisih = (timezone.localdate() - w.date()).days
    jam = w.strftime("%H.%M")
    if selisih == 0:
        return f"Hari ini {jam}"
    if selisih == 1:
        return f"Kemarin {jam}"
    return f"{w:%d/%m} {jam}"


def pesanan_terbaru(toko="", gudang="", n=8):
    qs = _pesanan_saring(gudang, toko).select_related("toko")[:n]
    return [PesananRingkas(o.pk, str(o.toko), o.namapembeli, _waktu_ringkas(o.waktupesanan), o.statuspesanan)
            for o in qs]


@dataclass
class RingkasanKartu:
    sku: str
    judul: str
    on_hand: int
    entri: int = 0
    celah: int = 0              # history lines that don't continue from the line before
    belum_tercatat: int = 0     # On Hand now, minus the stock after the newest line


def _ringkasan_kartu(daftar_inv):
    sku = [i.pk for i in daftar_inv]
    ada = {r["nomor_sku"]: r for r in m.KartuStok.objects.filter(nomor_sku__in=sku).order_by().values("nomor_sku")
           .annotate(entri=Count("nodaftar"), celah=Count("nodaftar", filter=~Q(selisih=0)))}
    akhir = dict(m.KartuStok.objects.filter(nomor_sku__in=sku, urutan=1).values_list("nomor_sku", "stokbaru"))
    return [RingkasanKartu(i.pk, i.title, i.on_hand, ada[i.pk]["entri"], ada[i.pk]["celah"],
                           i.on_hand - akhir[i.pk]) if i.pk in ada
            else RingkasanKartu(i.pk, i.title, i.on_hand) for i in daftar_inv]


def daftar_kartu(q="", halaman=None):
    """One page of RingkasanKartu."""
    qs = m.InventoryList.objects.filter(Q(pk__icontains=q) | Q(title__icontains=q)).order_by("pk")
    page = Paginator(qs, 20).get_page(halaman)
    page.object_list = _ringkasan_kartu(list(page.object_list))
    return page


def kartu_stok(sku, halaman=None):
    """(RingkasanKartu, one page of history lines, newest first), or None if the SKU doesn't exist."""
    inv = m.InventoryList.objects.filter(pk=sku).first()
    if inv is None:
        return None
    baris = m.KartuStok.objects.filter(nomor_sku=sku).order_by("urutan")
    return _ringkasan_kartu([inv])[0], Paginator(baris, 50).get_page(halaman)


# ---------- guard for the generic table screens ----------

def alasan_terkunci(obj, hapus=False):
    """Why the table screens may not change this row, or None if they may.

    Call it inside a transaction: it locks the order so its status can't change meanwhile.
    """
    if isinstance(obj, m.OutboundPesanan):
        alur, id_ = PESANAN, obj.pk
    elif isinstance(obj, m.OutboundDetailPesanan):
        alur, id_ = PESANAN, obj.nomorpesanan_id
    elif isinstance(obj, m.InboundPembelian):
        alur, id_ = PEMBELIAN, obj.pk
    elif isinstance(obj, m.InboundDetailPembelian):
        alur, id_ = PEMBELIAN, obj.nomor_pembelian_id
    else:
        return None
    status = (alur.model.objects.select_for_update().filter(pk=id_)
              .values_list(alur.kolom_status, flat=True).first())
    awal = alur.model.STATUS[0][0]
    boleh = (awal, "Dibatalkan") if hapus else (awal,)
    if status is None or status in boleh:  # None: a new row
        return None
    return f"{alur.nama} {id_} berstatus {status}, jadi tidak bisa diubah atau dihapus dari sini."


# ---------- repair ----------

def selisih_allocated():
    """[(stock row, correct Order Allocated)] for every row that is wrong."""
    harus = Counter()
    for d in m.OutboundDetailPesanan.objects.filter(nomorpesanan__statuspesanan__in=STATUS_BOOKED):
        harus[d.skugudang_id] += d.jumlah
    return [(inv, harus[inv.pk]) for inv in m.InventoryList.objects.select_for_update().order_by("pk")
            if harus[inv.pk] != inv.order_allocated]
