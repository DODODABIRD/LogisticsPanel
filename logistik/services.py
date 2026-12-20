"""Order-processing rules ("Proses Pesanan"). Rules: .scratch/proses-pesanan/spec.md

Every rule and query of the order flow lives here. The views and templates only
get plain data (dataclasses, strings), never model objects. If the ERD changes,
rewrite the inside of this file and the screens can stay as they are.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from functools import wraps

from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from . import models as m

# GUESS: fee rates, taken from the seed data.
BIAYA_FULFILLMENT = Decimal("3500")
BIAYA_PACKING_STANDAR = Decimal("2000")
BIAYA_PACKING_LAIN = Decimal("5000")

# Only these orders hold Stok Booked: Baru has not booked yet, Dikirim has left.
STATUS_BOOKED = ("Diproses", "Dikemas")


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

    def tolak(self, status):
        return f"Pesanan berstatus {status}, jadi aksi {self.label} tidak bisa dilakukan."


AKSI = {a.kode: a for a in [
    Aksi("proses", "Proses", ("Baru",), "Diproses", "Stok untuk pesanan ini akan dibooking."),
    Aksi("kemas", "Kemas", ("Diproses",), "Dikemas",
         "Data pengiriman disimpan dan biaya fulfillment, packing, serta ongkir ditagihkan ke seller."),
    Aksi("kirim", "Kirim", ("Dikemas",), "Dikirim", "Barang diserahkan ke ekspedisi dan stok fisik dikurangi."),
    Aksi("selesai", "Selesaikan", ("Dikirim",), "Selesai", "Pesanan sudah diterima oleh penerima."),
    # GUESS: a packed order can't be cancelled, because its fees are already charged.
    Aksi("batalkan", "Batalkan", ("Baru", "Diproses"), "Dibatalkan",
         "Pesanan dibatalkan dan stok yang sudah dibooking dilepas.", bahaya=True),
]}


# ---------- reads ----------

@dataclass
class BarisPesanan:
    id: str
    invoice: str
    toko: str
    gudang: str
    penerima: str
    tanggal: date
    status: str
    aksi: list


@dataclass
class Ringkasan(BarisPesanan):
    alamat: str = ""
    packing: str = ""
    barang: list = field(default_factory=list)  # [{"nama", "jumlah"}]
    stok: list = field(default_factory=list)    # [{"nama", "butuh", "siap_jual", "kurang"}]


def _data_baris(p):
    return {"id": p.pk, "invoice": p.no_invoice_marketplace, "toko": str(p.toko), "gudang": str(p.gudang),
            "penerima": p.nama_penerima, "tanggal": p.tanggal_pesanan, "status": p.status_pesanan,
            "aksi": [a for a in AKSI.values() if p.status_pesanan in a.dari]}


def daftar_pesanan(status, q="", halaman=None):
    """One page of BarisPesanan with this status, oldest order first."""
    qs = (m.Pesanan.objects.filter(status_pesanan=status).select_related("toko", "gudang")
          .order_by("tanggal_pesanan", "id_pesanan"))
    if q:
        qs = qs.filter(Q(id_pesanan__icontains=q) | Q(no_invoice_marketplace__icontains=q)
                       | Q(nama_penerima__icontains=q) | Q(toko__nama_toko__icontains=q))
    page = Paginator(qs, 20).get_page(halaman)
    page.object_list = [BarisPesanan(**_data_baris(p)) for p in page.object_list]
    return page


def jumlah_per_status():
    """[(status, count)] for every status, in flow order, including empty ones."""
    ada = {r["status_pesanan"]: r["n"]
           for r in m.Pesanan.objects.order_by().values("status_pesanan").annotate(n=Count("pk"))}
    return [(status, ada.get(status, 0)) for status, _ in m.Pesanan.STATUS]


def ringkasan_pesanan(id_pesanan):
    """The order with its goods, or None if it doesn't exist."""
    p = m.Pesanan.objects.select_related("toko", "gudang").filter(pk=id_pesanan).first()
    if p is None:
        return None
    r = Ringkasan(**_data_baris(p), alamat=p.alamat_penerima, packing=p.opsi_packing)
    r.barang = [{"nama": str(d.produk), "jumlah": d.jumlah} for d in p.detail.select_related("produk")]
    if p.status_pesanan == "Baru":
        butuh = _kebutuhan(p)
        siap = {i.produk_id: i.stok_siap_jual
                for i in m.Inventaris.objects.filter(gudang=p.gudang_id, produk__in=list(butuh))}
        r.stok = [{"nama": str(pr), "butuh": butuh[pr.pk], "siap_jual": siap.get(pr.pk, 0),
                   "kurang": siap.get(pr.pk, 0) < butuh[pr.pk]}
                  for pr in m.Produk.objects.filter(pk__in=list(butuh))]
    return r


# ---------- stock helpers ----------

def _kebutuhan(pesanan):
    """{id_produk: units} the order takes from stock. A bundle takes its components."""
    butuh = Counter()
    for d in pesanan.detail.select_related("produk"):
        if d.produk.is_bundling:
            for k in d.produk.komponen.all():
                butuh[k.komponen_id] += d.jumlah * k.qty
        else:
            butuh[d.produk_id] += d.jumlah
    return butuh


def _kunci_stok(pesanan):
    """Lock the order's stock rows. Returns [(inventaris, units)]."""
    butuh = _kebutuhan(pesanan)
    # Always lock in key order, so two orders can't wait for each other.
    baris = list(m.Inventaris.objects.select_for_update()
                 .filter(gudang=pesanan.gudang_id, produk__in=list(butuh)).order_by("pk"))
    hilang = set(butuh) - {i.produk_id for i in baris}
    if hilang:
        raise AksiDitolak(f"Tidak ada Inventaris di gudang ini untuk produk: {', '.join(sorted(hilang))}.")
    return [(i, butuh[i.produk_id]) for i in baris]


def _lepas_booking(pesanan, kurangi_fisik):
    for inv, n in _kunci_stok(pesanan):
        if inv.stok_booked < n or (kurangi_fisik and inv.stok_fisik < n):
            raise AksiDitolak(f"Data stok {inv.produk_id} tidak cocok dengan pesanan ini "
                              f"(fisik {inv.stok_fisik}, booked {inv.stok_booked}, butuh {n}). "
                              "Periksa Inventaris dulu.")
        inv.stok_booked -= n
        if kurangi_fisik:
            inv.stok_fisik -= n
        inv.save(update_fields=["stok_booked", "stok_fisik"])


def _id_baru(model, awalan):
    """Next free ID, e.g. KRM-0026. Two at once can clash; _aksi turns that into an error message."""
    cocok = (re.fullmatch(re.escape(awalan) + r"([0-9]+)", pk)
             for pk in model.objects.filter(pk__startswith=awalan).values_list("pk", flat=True))
    return f"{awalan}{max((int(x.group(1)) for x in cocok if x), default=0) + 1:04}"


# ---------- actions ----------

def _aksi(kode):
    """Run an action on the locked order, all or nothing, then move it to the next status."""
    aksi = AKSI[kode]

    def decorator(fn):
        @wraps(fn)
        def wrapper(id_pesanan, **data):
            try:
                with transaction.atomic():
                    pesanan = m.Pesanan.objects.select_for_update().filter(pk=id_pesanan).first()
                    if pesanan is None:
                        raise AksiDitolak("Pesanan tidak ditemukan.")
                    # Checked after locking, so a double click can't run the action twice.
                    if pesanan.status_pesanan not in aksi.dari:
                        raise AksiDitolak(aksi.tolak(pesanan.status_pesanan))
                    fn(pesanan, **data)
                    pesanan.status_pesanan = aksi.ke
                    pesanan.save(update_fields=["status_pesanan"])
            except IntegrityError as e:
                raise AksiDitolak("Data bentrok dengan perubahan lain. Silakan coba lagi.") from e
        return wrapper
    return decorator


@_aksi("proses")
def proses(pesanan):
    detail = list(pesanan.detail.select_related("produk"))
    if not detail:
        raise AksiDitolak("Pesanan belum punya barang (Detail Pesanan).")
    for d in detail:
        if d.produk.is_bundling and not d.produk.komponen.exists():
            raise AksiDitolak(f"Bundle {d.produk} belum punya Komponen Bundle.")
    stok = _kunci_stok(pesanan)
    kurang = [f"{inv.produk} (butuh {n}, siap jual {inv.stok_siap_jual})"
              for inv, n in stok if inv.stok_siap_jual < n]
    if kurang:
        raise AksiDitolak(f"Stok tidak cukup: {'; '.join(kurang)}.")
    for inv, n in stok:
        inv.stok_booked += n
        inv.save(update_fields=["stok_booked"])


@_aksi("kemas")
def kemas(pesanan, *, nama_ekspedisi, layanan, ongkir):
    data = {"nama_ekspedisi": nama_ekspedisi, "layanan": layanan, "ongkir": ongkir,
            "status_pengiriman": "Menunggu Pickup"}
    # A Pengiriman may already have been added by hand from the table screens.
    if not m.Pengiriman.objects.filter(pesanan=pesanan).update(**data):
        m.Pengiriman.objects.create(id_pengiriman=_id_baru(m.Pengiriman, "KRM-"), pesanan=pesanan, **data)
    packing = BIAYA_PACKING_STANDAR if pesanan.opsi_packing == "Standar" else BIAYA_PACKING_LAIN
    for jenis, nominal in [("Biaya Fulfillment", BIAYA_FULFILLMENT), ("Biaya Packing", packing), ("Ongkir", ongkir)]:
        m.MutasiTagihan.objects.create(id_mutasi=_id_baru(m.MutasiTagihan, "MUT-"), pesanan=pesanan,
                                       jenis_mutasi=jenis, nominal=-nominal,
                                       tanggal_transaksi=timezone.localdate())


@_aksi("kirim")
def kirim(pesanan, *, no_resi):
    pengiriman = m.Pengiriman.objects.filter(pesanan=pesanan).first()
    if pengiriman is None:
        raise AksiDitolak("Pesanan ini belum punya data Pengiriman.")
    if m.Pengiriman.objects.filter(no_resi=no_resi).exclude(pk=pengiriman.pk).exists():
        raise AksiDitolak(f"No. resi {no_resi} sudah dipakai pengiriman lain.")
    _lepas_booking(pesanan, kurangi_fisik=True)
    pengiriman.no_resi = no_resi
    pengiriman.status_pengiriman = "Diserahkan"
    pengiriman.waktu_handover = timezone.now()
    pengiriman.save()


@_aksi("selesai")
def selesaikan(pesanan):
    m.Pengiriman.objects.filter(pesanan=pesanan).update(status_pengiriman="Terkirim")


@_aksi("batalkan")
def batalkan(pesanan):
    if pesanan.status_pesanan in STATUS_BOOKED:
        _lepas_booking(pesanan, kurangi_fisik=False)


JALANKAN = {"proses": proses, "kemas": kemas, "kirim": kirim, "selesai": selesaikan, "batalkan": batalkan}


# ---------- guard for the generic table screens ----------

def alasan_terkunci(obj, hapus=False):
    """Why the table screens may not change this row, or None if they may.

    Call it inside a transaction: it locks the order so its status can't change meanwhile.
    """
    if isinstance(obj, m.KomponenBundle):
        if m.Pesanan.objects.filter(status_pesanan__in=STATUS_BOOKED, detail__produk=obj.bundle_id).exists():
            return "Komponen tidak bisa diubah karena bundle ini ada di pesanan yang sedang diproses."
        return None
    if isinstance(obj, m.Pesanan):
        id_pesanan = obj.pk
    elif isinstance(obj, m.DetailPesanan):
        id_pesanan = obj.pesanan_id
    else:
        return None
    status = (m.Pesanan.objects.select_for_update().filter(pk=id_pesanan)
              .values_list("status_pesanan", flat=True).first())
    boleh = ("Baru", "Dibatalkan") if hapus else ("Baru",)
    if status is None or status in boleh:  # None: a new order
        return None
    return f"Pesanan {id_pesanan} berstatus {status}, jadi tidak bisa diubah atau dihapus dari sini."


# ---------- repair ----------

def selisih_booked():
    """([(inventaris, correct Stok Booked)] for wrong rows, {(gudang, produk): units} without a stock row)."""
    harus = Counter()
    for p in m.Pesanan.objects.filter(status_pesanan__in=STATUS_BOOKED):
        for id_produk, n in _kebutuhan(p).items():
            harus[(p.gudang_id, id_produk)] += n
    beda = []
    for inv in m.Inventaris.objects.select_for_update().order_by("pk"):
        benar = harus.pop((inv.gudang_id, inv.produk_id), 0)
        if benar != inv.stok_booked:
            beda.append((inv, benar))
    return beda, dict(harus)
