"""The Necropolis: every released Final Word, newest first. Public, no account needed.

Built to grow: `FILTERS` maps a query parameter to a queryset filter, so browsing by place
later is a new entry there plus the fields it filters on (filled from the sealed envelope at
release, see final_word.py). Paging is by cursor on released_at, which stays correct as notes
are added and works the same under any filter."""
from datetime import datetime, timezone as dt_timezone

from django.utils import timezone

from django.db.models import Q
from django.db.models.functions import Substr

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils.text import Truncator
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from . import mail
from .models import PublicNote, Report

PAGE = 20
# Public endpoints skip token auth: a stale token saved in the app would otherwise get a 401 here.
public = lambda f: authentication_classes([])(permission_classes([AllowAny])(f))
FILTERS: dict = {}   # e.g. {"country": lambda qs, v: qs.filter(country=v)}


def _published():
    return (PublicNote.objects.exclude(released_at=None).filter(removed_at=None)
            .select_related("owner").order_by("-released_at", "-pk"))


def _how(note):
    ev = note.owner.release_events.filter(outcome="released").order_by("-resolved_at").first()
    return "timelock" if ev and ev.trigger == "tlock" else "contacts"


def _item(n, text=None):
    return {"handle": n.owner.handle, "name": n.owner.display_name or n.owner.handle,
            "released_at": n.released_at, "excerpt": Truncator(text if text is not None else n.body_plain).chars(280)}


def _cached(r: Response, seconds=60):
    r["Cache-Control"] = f"public, max-age={seconds}"
    return r


@api_view(["GET"])
@public
def index(req):
    qs = _published()
    for k, f in FILTERS.items():
        if v := req.query_params.get(k):
            qs = f(qs, v)
    if before := req.query_params.get("before"):   # "<released_at>|<pk>": the pk breaks ties at a page edge
        ts, _, pk = before.partition("|")
        try:
            ts = datetime.fromisoformat(ts)
            if timezone.is_naive(ts):
                ts = timezone.make_aware(ts, dt_timezone.utc)
            qs = qs.filter(Q(released_at__lt=ts) | Q(released_at=ts, pk__lt=int(pk))) if pk else qs.filter(released_at__lt=ts)
        except ValueError:
            return Response({"before": "use the 'next' value from the previous page"}, 400)
    # The list only needs an excerpt: read 300 characters of each note from the database, not the whole text.
    page = list(qs.only("pk", "released_at", "owner__handle", "owner__display_name")
                .annotate(head=Substr("body_plain", 1, 300))[:PAGE + 1])
    more = len(page) > PAGE
    page = page[:PAGE]
    return _cached(Response({"results": [_item(n, n.head) for n in page],
                             "next": f"{page[-1].released_at.isoformat()}|{page[-1].pk}" if more else None}))


@api_view(["GET"])
@public
def detail(req, handle):
    n = get_object_or_404(_published(), owner__handle=handle)
    return _cached(Response({**_item(n), "text": n.body_plain, "released_via": _how(n),
                             "url": f"{settings.APP_URL}/necropolis/{handle}"}))


class ReportThrottle(AnonRateThrottle):
    scope, rate = "report", "5/min"


@api_view(["POST"])
@public
@throttle_classes([ReportThrottle])
def report(req, handle):
    n = get_object_or_404(PublicNote.objects.exclude(released_at=None), owner__handle=handle)
    data = req.data if isinstance(req.data, dict) else {}
    reason = data.get("reason")
    if reason not in Report.REASONS:
        return Response({"reason": f"One of: {', '.join(Report.REASONS)}"}, 400)
    r = Report.objects.create(note=n, reason=reason, detail=str(data.get("detail", ""))[:2000])
    mail.try_send(settings.REPORTS_EMAIL, f"Report: /necropolis/{handle} ({reason})",
                  f"{Report.REASONS[reason]}\n\n{r.detail or '(no detail)'}\n\n"
                  f"{settings.APP_URL}/necropolis/{handle}\nAdmin: {settings.APP_URL}/admin/core/report/{r.pk}/change/")
    return Response(status=202)
