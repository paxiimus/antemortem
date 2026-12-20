from django.urls import path
from rest_framework.routers import DefaultRouter

from . import api, contact_api, health, necropolis

r = DefaultRouter()
r.register("vault", api.VaultViewSet, basename="vault")
r.register("contacts", api.ContactViewSet, basename="contacts")

urlpatterns = [
    path("health/live/", health.live),
    path("health/ready/", health.ready),
    path("auth/register", api.register),
    path("auth/login", api.login),
    path("auth/logout", api.logout),
    path("auth/reset", api.reset),
    path("me", api.Me.as_view()),
    path("me/checkin", api.checkin),
    path("note", api.PublicNoteView.as_view()),
    path("c/<token>", contact_api.contact_view),
    path("c/<token>/attest", contact_api.contact_attest),
    path("necropolis/", necropolis.index),
    path("necropolis/<slug:handle>", necropolis.detail),
    path("necropolis/<slug:handle>/report", necropolis.report),
] + r.urls
