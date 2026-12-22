from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from logistik.views import login_tamu

urlpatterns = [
    path("admin/", admin.site.urls),
    # Must come before logistik.urls: its "<slug>/" route would otherwise treat
    # "login" and "logout" as table names.
    path("login/", auth_views.LoginView.as_view(template_name="logistik/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("login/tamu/", login_tamu, name="login-tamu"),
    path("", include("logistik.urls")),
]
