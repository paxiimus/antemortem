"""Country block (GEO_BLOCK, default GB). Ranges come from DB-IP's free IP-to-country database (CC BY 4.0,
https://db-ip.com), filtered to the blocked countries by `manage.py fetch_geo_ranges` when the image is built.

Not blocked: private addresses (health checks, the compose network), GEO_ALLOW_IPS (the operator), health
endpoints, app-link files for Apple and Google, and email check-in links, so a user who's visiting a blocked
country can still stop their own release."""
import bisect
import ipaddress
import logging
import os

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.template.loader import render_to_string

log = logging.getLogger(__name__)
EXEMPT = ("/api/health/", "/.well-known/", "/checkin/")
_cache: dict = {}


def ranges():
    """{4: (starts, ends), 6: (starts, ends)} as ints, sorted by start. Re-read if the file changes."""
    path = settings.GEO_RANGES_FILE
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    if _cache.get("mtime") != mtime:
        r = {4: ([], []), 6: ([], [])}
        with open(path) as f:
            for line in f:
                a, b = line.strip().split(",")[:2]
                s, e = ipaddress.ip_address(a), ipaddress.ip_address(b)
                r[s.version][0].append(int(s)); r[s.version][1].append(int(e))
        _cache.update(mtime=mtime, r=r)
    return _cache["r"]


def client_ip(req) -> str:
    """Caddy is the only proxy and appends the real client to X-Forwarded-For."""
    xff = req.META.get("HTTP_X_FORWARDED_FOR", "")
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    return hops[-settings.NUM_PROXIES] if settings.NUM_PROXIES and len(hops) >= settings.NUM_PROXIES else req.META.get("REMOTE_ADDR", "")


def blocked(ip: str) -> bool:
    if not settings.GEO_BLOCK or ip in settings.GEO_ALLOW_IPS:
        return False
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if not a.is_global:
        return False
    r = ranges()
    if r is None:
        log.error("GEO_BLOCK is set but %s is missing: nobody is blocked", settings.GEO_RANGES_FILE)
        return False
    starts, ends = r[a.version]
    i = bisect.bisect_right(starts, int(a)) - 1
    return i >= 0 and int(a) <= ends[i]


MESSAGE = "Ante Mortem isn't available in the United Kingdom."


def refusal(req):
    if req.path.startswith("/api/"):
        return JsonResponse({"detail": MESSAGE}, status=451)
    return HttpResponse(render_to_string("core/unavailable.html", {"message": MESSAGE}), status=451)


class GeoBlockMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, req):
        ip = client_ip(req)
        if not req.path.startswith(EXEMPT) and blocked(ip):
            return refusal(req)
        if (req.path.startswith("/admin/") and (settings.ADMIN_ALLOW_IPS or settings.ADMIN_FAIL_CLOSED)
                and ip not in settings.ADMIN_ALLOW_IPS):
            raise Http404   # the admin login has no rate limit; don't offer it to the internet
        return self.get_response(req)

