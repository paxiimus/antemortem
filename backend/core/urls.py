from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("checkin/<token>", views.checkin),
    path("reset/<uidb64>/<token>", views.Reset.as_view()),
    path("reset/done", views.reset_done),
    path("c/<token>", views.handoff, name="handoff"),
    path(".well-known/apple-app-site-association", views.apple_app_site_association),
    path(".well-known/assetlinks.json", views.assetlinks),
    path("necropolis/", views.necropolis, name="necropolis"),
    path("necropolis/<slug:handle>", views.memorial, name="memorial"),
    path("necropolis/<slug:handle>/condole", views.condole, name="condole"),
    # Old name. Links already in emails or bookmarks keep working.
    path("cemetery/", RedirectView.as_view(url="/necropolis/", permanent=True)),
    path("cemetery/<slug:handle>", RedirectView.as_view(url="/necropolis/%(handle)s", permanent=True)),
]
