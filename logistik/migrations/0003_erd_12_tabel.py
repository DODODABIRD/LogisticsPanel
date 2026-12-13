"""Bring the schema to the 12-table ERD (docs/erd/erd.mmd).

1. MUTASI_TAGIHAN belongs to exactly one of SELLER or PESANAN (docs/adr/0001).
   Existing order fees carry both; their id_seller is cleared. Nothing is lost,
   because the seller is still reachable through pesanan -> toko -> seller.
2. New KOMPONEN_BUNDLE table (composite primary key id_bundle + id_komponen).
3. A bundling PRODUK holds no stock: its INVENTARIS and DETAIL_INBOUND rows are
   removed, and the seeded bundles get their component rows.
4. Row Level Security is switched on for the new table (same as 0002).

Hand-ordered so the data fixes run between the schema steps that need them.
Written to run on the live database without re-running `seed`.
"""
import django.db.models.deletion
from django.db import migrations, models

# (seller, bundle sku) -> [(component sku, qty per bundle)]. Same recipes as seed.py.
BUNDLES = {
    ("SLR-001", "KOPI-PAKET"): [("KOPI-ARB-250", 2), ("KOPI-ROB-500", 1)],
    ("SLR-003", "GLW-BNDL"): [("GLW-SRM-30", 1), ("GLW-SUN-50", 1)],
}

RLS_SQL = """
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
  END LOOP;
END $$;
"""


def mutasi_satu_pemilik(apps, schema_editor):
    MutasiTagihan = apps.get_model("logistik", "MutasiTagihan")
    MutasiTagihan.objects.filter(pesanan__isnull=False).update(seller=None)


def bundle_tanpa_stok(apps, schema_editor):
    Produk = apps.get_model("logistik", "Produk")
    Inventaris = apps.get_model("logistik", "Inventaris")
    DetailInbound = apps.get_model("logistik", "DetailInbound")
    KomponenBundle = apps.get_model("logistik", "KomponenBundle")

    Inventaris.objects.filter(produk__is_bundling=True).delete()
    DetailInbound.objects.filter(produk__is_bundling=True).delete()

    for (seller, sku), parts in BUNDLES.items():
        bundle = Produk.objects.filter(seller_id=seller, sku_kode=sku, is_bundling=True).first()
        if bundle is None:
            continue
        for part_sku, qty in parts:
            part = Produk.objects.filter(seller_id=seller, sku_kode=part_sku, is_bundling=False).first()
            if part is not None:
                KomponenBundle.objects.get_or_create(bundle=bundle, komponen=part, defaults={"qty": qty})


def enable_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        with schema_editor.connection.cursor() as cursor:
            cursor.execute(RLS_SQL)


class Migration(migrations.Migration):

    dependencies = [
        ("logistik", "0002_enable_rls_supabase"),
    ]

    operations = [
        # 1. Mutasi Tagihan: exactly one owner
        migrations.AlterField(
            model_name="mutasitagihan",
            name="seller",
            field=models.ForeignKey(
                blank=True,
                db_column="id_seller",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="mutasi",
                to="logistik.seller",
                verbose_name="Seller",
            ),
        ),
        migrations.AlterField(
            model_name="mutasitagihan",
            name="pesanan",
            field=models.ForeignKey(
                blank=True,
                db_column="id_pesanan",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="mutasi",
                to="logistik.pesanan",
                verbose_name="Pesanan",
            ),
        ),
        migrations.RunPython(mutasi_satu_pemilik, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="mutasitagihan",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("pesanan__isnull", True), ("seller__isnull", False)),
                    models.Q(("pesanan__isnull", False), ("seller__isnull", True)),
                    _connector="OR",
                ),
                name="mutasi_tepat_satu_pemilik",
            ),
        ),
        # 2. Komponen Bundle
        migrations.CreateModel(
            name="KomponenBundle",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "bundle",
                        "komponen",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "bundle",
                    models.ForeignKey(
                        db_column="id_bundle",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="komponen",
                        to="logistik.produk",
                        verbose_name="Produk Bundle",
                    ),
                ),
                (
                    "komponen",
                    models.ForeignKey(
                        db_column="id_komponen",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="dipakai_di_bundle",
                        to="logistik.produk",
                        verbose_name="Produk Komponen",
                    ),
                ),
                ("qty", models.PositiveIntegerField(verbose_name="Qty per Bundle")),
            ],
            options={
                "verbose_name": "Komponen Bundle",
                "verbose_name_plural": "Komponen Bundle",
                "db_table": "komponen_bundle",
                "ordering": ["bundle", "komponen"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("qty__gt", 0)), name="komponen_qty_positif"
                    )
                ],
            },
        ),
        # 3. Bundles hold no stock of their own
        migrations.RunPython(bundle_tanpa_stok, migrations.RunPython.noop),
        # 4. Lock the new table from Supabase's Data API
        migrations.RunPython(enable_rls, migrations.RunPython.noop),
    ]
