from django.conf import settings
from django.contrib import admin
from django.templatetags.static import static as static_url
from django.urls import include, path
from django.views.generic.base import RedirectView

from career.views import serve_media

from .views import health_check, robots_txt

urlpatterns = [
    path("health/", health_check, name="health_check"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path(
        "favicon.ico",
        RedirectView.as_view(url=static_url("favicon.ico"), permanent=True),
        name="favicon",
    ),
    path("admin/", admin.site.urls),
]

if settings.STORAGES["default"]["BACKEND"] != "storages.backends.s3.S3Storage":
    media_prefix = settings.MEDIA_URL.lstrip("/")
    urlpatterns.append(path(f"{media_prefix}<path:path>", serve_media, name="serve_media"))

urlpatterns += [
    path("", include("career.urls")),
    path("resume/", include("resume_builder.urls")),
    path("chatbot/", include("chatbot.urls")),
]
