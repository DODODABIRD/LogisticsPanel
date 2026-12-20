"""Fill the 17 tables with the team's data, exactly as written in logistik/data/insertgroup4.sql.

    python manage.py seed                   # WIPES all 17 tables first
    python manage.py seed --berkas <path>   # the same, from another file

The file in the repo has personal details masked. The real one, insertgroup4.asli.sql, is gitignored.
To change the data, edit the INSERT statements in that file. Its names are the ERD names without
underscores; the few that differ are listed below.
"""
import re
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models, transaction
from django.utils import timezone

from logistik.registry import TABLES

BERKAS = Path(__file__).resolve().parents[2] / "data" / "insertgroup4.sql"
NAMA_TABEL = {"inbounddetail": "inbounddetailpembelian"}
NAMA_KOLOM = {"platform": "marketplace", "estimatedavailableforsaledays": "estavailabledays",
              "availableforwholewarehouse": "availableforwarehouse"}
# A text (with '' for a quote), NULL, a number, or punctuation.
TOKEN = re.compile(r"\s*(?:'((?:[^']|'')*)'|(NULL)|(-?\d+(?:\.\d+)?)|([(),;]))", re.I)


def baca(sql):
    """Yield (table, columns, rows) for every INSERT. Values are str or None."""
    for kepala in re.finditer(r"^INSERT INTO (\w+)\s*\(([^)]*)\)\s*VALUES", sql, re.M | re.I):
        kolom = [k.strip().lower() for k in kepala[2].split(",")]
        rows, baris, i = [], [], kepala.end()
        while True:
            t = TOKEN.match(sql, i)
            if t is None:
                raise CommandError(f"Tidak bisa membaca {kepala[1]} di dekat: {sql[i:i + 40]!r}")
            i = t.end()
            if t[4] == ";":
                break
            if t[4] == "(":
                baris = []
            elif t[4] == ")":
                if len(baris) != len(kolom):
                    raise CommandError(f"{kepala[1]}: {len(kolom)} kolom tetapi {len(baris)} nilai: {baris}")
                rows.append(baris)
            elif not t[4]:
                baris.append(None if t[2] else t[3] if t[1] is None else t[1].replace("''", "'"))
        yield kepala[1].lower(), kolom, rows


def nilai(field, teks):
    if teks is None:
        return None if field.null else ""  # optional text columns hold "" instead of NULL
    if isinstance(field, models.DateTimeField):
        return timezone.make_aware(datetime.fromisoformat(teks))  # times in the file are Jakarta time
    if isinstance(field, models.IntegerField):
        teks = re.sub(r"\.0+$", "", teks)  # 63248.00 is a whole number; 1.50 still fails
    return (field.target_field if field.is_relation else field).to_python(teks)


class Command(BaseCommand):
    help = "Isi database dengan data kelompok dari insertgroup4.sql (menghapus data lama di 17 tabel)."

    def add_arguments(self, parser):
        parser.add_argument("--berkas", type=Path, default=BERKAS, help="Berkas SQL dengan perintah INSERT.")

    @transaction.atomic
    def handle(self, *args, **opts):
        self.stdout.write(f"Database: {connection.vendor} ({connection.settings_dict['HOST'] or 'file di laptop ini'})")
        model_by_nama = {model._meta.db_table.replace("_", ""): model for model, _ in TABLES.values()}
        data = [(model_by_nama[NAMA_TABEL.get(tabel, tabel)], kolom, rows)
                for tabel, kolom, rows in baca(opts["berkas"].read_text(encoding="utf-8"))]

        # The file lists parents first. Wipe the other way around so PROTECT doesn't block.
        for model, _, _ in reversed(data):
            model.objects.all().delete()

        for model, kolom, rows in data:
            by_nama = {f.column.replace("_", ""): f for f in model._meta.fields if f.column}
            fields = [by_nama[NAMA_KOLOM.get(k, k)] for k in kolom]
            for row in rows:
                isi = {f: nilai(f, v) for f, v in zip(fields, row)}
                hitungan = {f.attname: f.output_field.to_python(v) for f, v in isi.items() if f.generated}
                obj = model(**{f.attname: v for f, v in isi.items() if not f.generated})
                # Not obj.save(): that recalculates Est_Available_Days, and the file's value must stay.
                model.objects.bulk_create([obj])
                # Calculated columns can't be written, so make sure the file has the same numbers.
                db = model.objects.values(*hitungan).get(pk=obj.pk) if hitungan else {}
                if db != hitungan:
                    raise CommandError(f"{obj}: di file {hitungan}, menurut database {db}")
            self.stdout.write(f"{model._meta.db_table:26} {len(rows):4} baris")
        self.stdout.write(self.style.SUCCESS("Seed selesai."))
