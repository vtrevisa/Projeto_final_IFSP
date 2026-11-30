from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("conta/", include("accounts.urls")),
    path("", include("events.urls")),
]

handler403 = "config.views.handler403"
handler404 = "config.views.handler404"
