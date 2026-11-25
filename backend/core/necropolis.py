"""The Necropolis: every released Final Word, newest first. Public, no account needed.

Built to grow: `FILTERS` maps a query parameter to a queryset filter, so browsing by place
later is a new entry there plus the fields it filters on (filled from the sealed envelope at
release, see final_word.py). Paging is by cursor on released_at, which stays correct as notes
are added and works the same under any filter."""
from datetime import datetime

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils.text import Truncator
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import mail
from .models import PublicNote, Report

PAGE = 20
FILTERS: dict = {}   # e.g. {"country": lambda qs, v: qs.filter(country=v)}


def _published():
    return (PublicNote.objects.exclude(released_at=None).filter(removed_at=None)
            .select_related("owner").order_by("-released_at", "-pk"))


def _how(note):
    ev = note.owner.release_events.filter(outcome="released").order_by("-resolved_at").first()
    return "timelock" if ev and ev.trigger == "tlock" else "contacts"


def _item(n):
    return {"handle": n.owner.handle, "name": n.owner.display_name or n.owner.handle,
            "released_at": n.released_at, "excerpt": Truncator(n.body_plain).chars(280)}


def _cached(r: Response, seconds=60):
    r["Cache-Control"] = f"public, max-age={seconds}"
    return r


@api_view(["GET"])
@permission_classes([AllowAny])
def index(req):
    qs = _published()
    for k, f in FILTERS.items():
        if v := req.query_params.get(k):
            qs = f(qs, v)
    if before := req.query_params.get("before"):
        try:
            qs = qs.filter(released_at__lt=datetime.fromisoformat(before))
        except ValueError:
            return Response({"before": "ISO date-time expected"}, 400)
    page = list(qs.only("released_at", "body_plain", "owner__handle", "owner__display_name")[:PAGE + 1])
    more = len(page) > PAGE
    page = page[:PAGE]
    return _cached(Response({"results": [_item(n) for n in page],
                             "next": page[-1].released_at.isoformat() if more else None}))


@api_view(["GET"])
@permission_classes([AllowAny])
def detail(req, handle):
    n = get_object_or_404(_published(), owner__handle=handle)
    return _cached(Response({**_item(n), "text": n.body_plain, "released_via": _how(n),
                             "url": f"{settings.APP_URL}/necropolis/{handle}"}))


class ReportThrottle(AnonRateThrottle):
    scope, rate = "report", "5/min"


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ReportThrottle])
def report(req, handle):
    n = get_object_or_404(PublicNote.objects.exclude(released_at=None), owner__handle=handle)
    reason = req.data.get("reason")
    if reason not in Report.REASONS:
        return Response({"reason": f"One of: {', '.join(Report.REASONS)}"}, 400)
    r = Report.objects.create(note=n, reason=reason, detail=str(req.data.get("detail", ""))[:2000])
    mail.try_send(settings.REPORTS_EMAIL, f"Report: /necropolis/{handle} ({reason})",
                  f"{Report.REASONS[reason]}\n\n{r.detail or '(no detail)'}\n\n"
                  f"{settings.APP_URL}/necropolis/{handle}\nAdmin: {settings.APP_URL}/admin/core/report/{r.pk}/change/")
    return Response(status=202)
