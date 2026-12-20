from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    # Must come before the "<slug>/" routes, which would treat it as a table name.
    path("proses-pesanan/", views.proses_list_view, name="proses-pesanan"),
    path("proses-pesanan/<str:pk>/<slug:aksi>/", views.proses_aksi_view, name="proses-aksi"),
    path("<slug:slug>/", views.list_view, name="list"),
    path("<slug:slug>/tambah/", views.create_view, name="create"),
    path("<slug:slug>/<str:pk>/", views.detail_view, name="detail"),
    path("<slug:slug>/<str:pk>/ubah/", views.update_view, name="update"),
    path("<slug:slug>/<str:pk>/hapus/", views.delete_view, name="delete"),
]
