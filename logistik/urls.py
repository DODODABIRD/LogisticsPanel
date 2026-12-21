from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    # Must come before the "<slug>/" routes, which would treat them as table names.
    path("proses-pesanan/", views.proses_list_view, {"alur": "proses-pesanan"}, name="proses-pesanan"),
    path("proses-pesanan/banyak/", views.proses_banyak_view, name="proses-banyak"),
    path("proses-pesanan/<str:pk>/<slug:aksi>/", views.proses_aksi_view, {"alur": "proses-pesanan"},
         name="proses-pesanan-aksi"),
    path("proses-pembelian/", views.proses_list_view, {"alur": "proses-pembelian"}, name="proses-pembelian"),
    path("proses-pembelian/<str:pk>/<slug:aksi>/", views.proses_aksi_view, {"alur": "proses-pembelian"},
         name="proses-pembelian-aksi"),
    path("saran-pembelian/", views.saran_pembelian_view, name="saran-pembelian"),
    path("kartu-stok/", views.kartu_stok_list_view, name="kartu-stok"),
    path("denah-gudang/", views.denah_gudang_view, name="denah-gudang"),
    path("kartu-stok/<str:pk>/", views.kartu_stok_view, name="kartu-stok-sku"),
    path("<slug:slug>/", views.list_view, name="list"),
    path("<slug:slug>/tambah/", views.create_view, name="create"),
    path("<slug:slug>/<str:pk>/", views.detail_view, name="detail"),
    path("<slug:slug>/<str:pk>/ubah/", views.update_view, name="update"),
    path("<slug:slug>/<str:pk>/hapus/", views.delete_view, name="delete"),
]
