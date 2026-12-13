from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("<slug:slug>/", views.list_view, name="list"),
    path("<slug:slug>/tambah/", views.create_view, name="create"),
    path("<slug:slug>/<str:pk>/", views.detail_view, name="detail"),
    path("<slug:slug>/<str:pk>/ubah/", views.update_view, name="update"),
    path("<slug:slug>/<str:pk>/hapus/", views.delete_view, name="delete"),
]
