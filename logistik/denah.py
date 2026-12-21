"""Denah Gudang: the shelves of one Gudang laid out as rack faces, coloured by stock, plus a pick route.

There are no coordinates in the ERD, so the layout is read from the shelf names.
Like services.py, this hands the views plain data (dataclasses, dicts), never model objects.
"""
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone
from django.utils.formats import date_format

from . import models as m

# GUESS: "24D-1-E1-3-2" is zone 24D, aisle 1, rack E bay 1, level 3, slot 2.
# A name that doesn't match is still shown, in a strip of its own ("Rak lain").
POLA_RAK = re.compile(r"^(?P<zona>[A-Za-z0-9]+)-(?P<lorong>\d+)-(?P<blok>[A-Za-z]+)(?P<bay>\d+)"
                      r"-(?P<tingkat>\d+)-(?P<slot>\d+)$")

METRIK = {"status": "Status stok", "stok": "On Hand", "laku": "Terjual 30 hari"}
LEVEL = 5  # steps of the blue scale for On Hand and Terjual
SKALA = ["#84B9F3", "#519CED", "#257DE0", "#1B64BE", "#0F4A96"]  # level 1..5; level 0 is grey
# Worst first: a shelf takes the worst status of the SKUs stored on it.
STATUS = ["habis", "menipis", "aman", "kosong"]
# Colour never carries the status alone: every cell also shows the icon, the legend the word.
LABEL_STATUS = {"habis": ("Habis", "✕"), "menipis": ("Menipis", "!"), "aman": ("Aman", "✓"), "kosong": ("Kosong", "·")}


@dataclass(frozen=True)
class Posisi:
    zona: str
    lorong: int
    blok: str
    bay: int
    tingkat: int
    slot: int

    @property
    def kunci_lorong(self):
        return (self.zona, self.lorong)

    @property
    def kunci_bay(self):
        return (self.blok, self.bay)


def baca_nama(nama):
    """The Posisi a shelf name stands for, or None if the name has another format."""
    cocok = POLA_RAK.match(nama.strip())
    if not cocok:
        return None
    g = cocok.groupdict()
    return Posisi(g["zona"].upper(), int(g["lorong"]), g["blok"].upper(), int(g["bay"]),
                  int(g["tingkat"]), int(g["slot"]))


def urutan_jalan(nama_rak):
    """Shelf names in the order a picker walks past them.

    Aisles go one after the other, and every second aisle is walked backwards (a
    snake), so the picker never walks an aisle twice. Inside a bay: low levels first.
    Shelves with an unknown name format come last, by name.
    """
    posisi = {n: baca_nama(n) for n in nama_rak}
    lorong = sorted({p.kunci_lorong for p in posisi.values() if p})
    arah = {k: (-1 if i % 2 else 1) for i, k in enumerate(lorong)}
    bay_per_lorong = defaultdict(set)
    for p in posisi.values():
        if p:
            bay_per_lorong[p.kunci_lorong].add(p.kunci_bay)
    peringkat = {k: {b: i for i, b in enumerate(sorted(bays))} for k, bays in bay_per_lorong.items()}

    def kunci(n):
        p = posisi[n]
        if p is None:
            return (1, (), 0, 0, 0, n)
        return (0, p.kunci_lorong, arah[p.kunci_lorong] * peringkat[p.kunci_lorong][p.kunci_bay],
                p.tingkat, p.slot, n)
    return sorted(nama_rak, key=kunci)


# ---------- what the page gets ----------

@dataclass
class Sel:
    nama: str
    label: str            # short text inside the cell
    stok: int = 0
    laku: int = 0
    status: str = "kosong"
    n_sku: int = 0
    lvl_stok: int = 0
    lvl_laku: int = 0
    stop: int | None = None   # place in the pick route

    @property
    def status_label(self):
        return LABEL_STATUS[self.status][0]

    @property
    def ikon(self):
        return LABEL_STATUS[self.status][1]


@dataclass
class Bay:
    label: str
    baris: list           # rows, highest level first: [(tingkat, [Sel or None per slot])]


@dataclass
class Lorong:
    label: str
    bay: list


@dataclass
class Stop:
    no: int
    rak: str
    barang: list          # [{"sku", "judul", "jumlah", "pesanan": [...]}]

    @property
    def unit(self):
        return sum(b["jumlah"] for b in self.barang)


@dataclass
class Denah:
    gudang: str
    lorong: list = field(default_factory=list)
    lain: list = field(default_factory=list)      # Sel of shelves with another name format
    rak: dict = field(default_factory=dict)       # name -> details for the side panel
    rute: list = field(default_factory=list)      # [Stop]
    rute_pesanan: list = field(default_factory=list)
    hitung: dict = field(default_factory=dict)    # status -> number of shelves

    @property
    def sel(self):
        for lr in self.lorong:
            for b in lr.bay:
                for _, sel in b.baris:
                    yield from (s for s in sel if s)
        yield from self.lain


def daftar_gudang():
    """[(name, number of shelves)] of every Gudang, most shelves first, then by name."""
    qs = m.Gudang.objects.annotate(n=Count("rak_area")).order_by("-n", "nama_gudang")
    return [(g.nama_gudang, g.n) for g in qs]


def _status(inv):
    tersedia = inv.available_for_warehouse
    if tersedia <= 0:
        return "habis"
    if tersedia <= inv.stock_alert:
        return "menipis"
    return "aman"


def _level(nilai, maks):
    """0 for nothing, else 1..LEVEL on a square-root scale: one shelf with 1500 units
    shouldn't turn every other shelf the palest blue."""
    return 0 if nilai <= 0 or maks <= 0 else max(1, min(LEVEL, math.ceil(math.sqrt(nilai / maks) * LEVEL)))


def denah(gudang, rute=False, pesanan=None):
    """The map of one Gudang. rute=True adds the route for its orders in Diproses;
    pesanan=<id> makes the route for that one order instead."""
    d = Denah(gudang)
    rak = list(m.RakArea.objects.filter(gudang=gudang).order_by("nama_rak"))
    inv = list(m.InventoryList.objects.filter(warehouse=gudang).order_by("sku_name"))
    sejak = timezone.now() - timedelta(days=30)
    laku = dict(m.OutboundDetailPesanan.objects
                .filter(skugudang__warehouse=gudang, nomorpesanan__waktupesanan__gte=sejak)
                .exclude(nomorpesanan__statuspesanan="Dibatalkan")
                .order_by().values_list("skugudang").annotate(n=Sum("jumlah")))

    utama = defaultdict(list)
    for i in inv:
        utama[i.shelf].append(i)
    juga = defaultdict(list)   # Rak SKU: the SKU can also be found here; its count stays on the main shelf
    for r in m.RakSku.objects.filter(gudang=gudang).select_related("sku_gudang").order_by("sku_gudang"):
        if r.sku_gudang.shelf != r.nama_rak:
            juga[r.nama_rak].append(r.sku_gudang)

    sel = {}
    for r in rak:
        isi = utama.get(r.nama_rak, [])
        s = Sel(r.nama_rak, r.nama_rak, stok=sum(i.on_hand for i in isi),
                laku=sum(laku.get(i.pk, 0) for i in isi), n_sku=len(isi) + len(juga.get(r.nama_rak, [])))
        if isi:
            s.status = min((_status(i) for i in isi), key=STATUS.index)
        sel[r.nama_rak] = s
        d.rak[r.nama_rak] = {
            "nama": r.nama_rak, "area": r.area_gudang, "jenis": r.jenis_rak, "catatan": r.catatan,
            "sku": [{"sku": i.pk, "judul": i.title, "gambar": i.image_url, "on_hand": i.on_hand,
                     "available": i.available_for_warehouse, "alert": i.stock_alert,
                     "laku": laku.get(i.pk, 0), "status": _status(i), "utama": True} for i in isi]
                   + [{"sku": i.pk, "judul": i.title, "gambar": i.image_url, "utama": False}
                      for i in juga.get(r.nama_rak, [])],
        }
    maks_stok = max((s.stok for s in sel.values()), default=0)
    maks_laku = max((s.laku for s in sel.values()), default=0)
    for s in sel.values():
        s.lvl_stok, s.lvl_laku = _level(s.stok, maks_stok), _level(s.laku, maks_laku)
    d.hitung = {st: sum(1 for s in sel.values() if s.status == st) for st in STATUS}

    _susun(d, sel)
    if rute or pesanan:
        _rute(d, sel, pesanan)
    return d


def _susun(d, sel):
    """Put the cells into aisles and bays. Every bay of an aisle gets the same grid,
    so missing positions show as gaps (None) and the racks line up."""
    per_lorong = defaultdict(lambda: defaultdict(dict))
    for nama, s in sel.items():
        p = baca_nama(nama)
        if p is None:
            d.lain.append(s)
            continue
        s.label = f"{p.tingkat}-{p.slot}"
        per_lorong[p.kunci_lorong][p.kunci_bay][(p.tingkat, p.slot)] = s
    for (zona, no), bays in sorted(per_lorong.items()):
        posisi = [k for bay in bays.values() for k in bay]
        tingkat = max(t for t, _ in posisi)
        slot = max(sl for _, sl in posisi)
        d.lorong.append(Lorong(f"Zona {zona} · Lorong {no}", [
            Bay(f"{blok}{nomor}", [(t, [bay.get((t, sl)) for sl in range(1, slot + 1)])
                                   for t in range(tingkat, 0, -1)])
            for (blok, nomor), bay in sorted(bays.items())]))


def _rute(d, sel, pesanan):
    # Raw keys: ordering by the FK itself would follow Pesanan's Meta.ordering (newest first).
    qs = (m.OutboundDetailPesanan.objects.filter(skugudang__warehouse=d.gudang)
          .select_related("skugudang").order_by("nomorpesanan_id", "skugudang_id"))
    qs = qs.filter(nomorpesanan=pesanan) if pesanan else qs.filter(nomorpesanan__statuspesanan="Diproses")
    per_rak = defaultdict(dict)
    pesanan_ada = set()
    for det in qs:
        inv = det.skugudang
        pesanan_ada.add(det.nomorpesanan_id)
        b = per_rak[inv.shelf].setdefault(inv.pk, {"sku": inv.pk, "judul": inv.title, "jumlah": 0,
                                                    "pesanan": []})
        b["jumlah"] += det.jumlah
        b["pesanan"].append(det.nomorpesanan_id)
    d.rute_pesanan = sorted(pesanan_ada)
    for no, nama in enumerate(urutan_jalan(list(per_rak)), start=1):
        d.rute.append(Stop(no, nama, list(per_rak[nama].values())))
        if nama in sel:
            sel[nama].stop = no


def ringkas_rute(d):
    """Totals shown above the pick list."""
    return {"rak": len(d.rute), "unit": sum(s.unit for s in d.rute), "pesanan": len(d.rute_pesanan),
            "sku": sum(len(s.barang) for s in d.rute)}


# ---------- time travel ----------

def riwayat(gudang):
    """The stock history of one Gudang as frames to replay on the map.

    {"sku": {sku: {"rak", "alert", "awal"}}, "frame": [{"waktu", "jenis", "keterangan", "ubah": [...]}]}
    Frame 0 is the stock before the first history line; each next frame is one No. Daftar
    (a purchase or a sale) and gives every SKU it changed its new stock. The last frame is
    now: it moves every SKU to its On Hand, which also shows changes nobody recorded.
    On Hand is used because the ERD keeps no history of Order Allocated or Promo Reserved.
    """
    inv = {i.pk: i for i in m.InventoryList.objects.filter(warehouse=gudang)}
    baris = list(m.RiwayatStokDetail.objects.filter(nomor_sku__in=inv)
                 .select_related("nodaftar").order_by("waktu", "nodaftar", "nomor_sku"))
    awal = {}
    for b in baris:
        awal.setdefault(b.nomor_sku_id, b.stok_awal)
    data = {"sku": {k: {"rak": i.shelf, "alert": i.stock_alert, "awal": awal.get(k, i.on_hand)}
                    for k, i in inv.items()},
            "frame": [{"waktu": "Awal", "jenis": "", "keterangan": "Stok sebelum riwayat pertama", "ubah": []}]}
    stok = {k: v["awal"] for k, v in data["sku"].items()}

    per_daftar = {}   # first time a No. Daftar appears -> its lines, in time order
    for b in baris:
        per_daftar.setdefault(b.nodaftar_id, []).append(b)
    for nodaftar, lines in per_daftar.items():
        h = lines[0].nodaftar
        bagian = [h.jenis, h.nama_toko_marketplace_id, f"No. {nodaftar}"]
        ubah = []
        for b in lines:
            # selisih: units that changed since the previous line without a line of their own (as in Kartu Stok)
            ubah.append({"sku": b.nomor_sku_id, "n": b.perubahan, "baru": b.stokbaru,
                         "selisih": b.stok_awal - stok[b.nomor_sku_id]})
            stok[b.nomor_sku_id] = b.stokbaru
        data["frame"].append({"waktu": date_format(timezone.localtime(lines[0].waktu), "j M Y H:i"),
                              "jenis": h.jenis, "keterangan": " · ".join(x for x in bagian if x), "ubah": ubah})

    sisa = [{"sku": k, "n": i.on_hand - stok[k], "baru": i.on_hand, "selisih": 0} for k, i in inv.items() if i.on_hand != stok[k]]
    data["frame"].append({"waktu": "Sekarang", "jenis": "Sekarang",
                          "keterangan": "Stok saat ini" + (" (termasuk perubahan tanpa riwayat)" if sisa else ""),
                          "ubah": sisa})
    return data


__all__ = ["riwayat", "SKALA", "METRIK", "STATUS", "LABEL_STATUS", "baca_nama", "urutan_jalan", "daftar_gudang", "denah", "ringkas_rute"]
