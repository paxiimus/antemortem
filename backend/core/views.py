from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.views import PasswordResetConfirmView
from django.views.decorators.http import require_POST
from rest_framework.authtoken.models import Token

from .models import CheckIn, Condolence, Contact, PublicNote, User


def checkin(req, token):
    """GET only asks. Mail providers' link scanners open every URL in an email, and a GET that checked in
    would keep a dead user alive forever."""
    u = get_object_or_404(User, checkin_token=token)
    # A release is final: a check-in can't prove it's the owner and not someone with their phone or email.
    # A Final Word comes down only through a report.
    if u.status == "released" or req.method != "POST":
        return render(req, "core/checkin.html", {"user": u, "ask": u.status != "released"})
    u.check_in()
    CheckIn.objects.create(user=u, via="email")
    return render(req, "core/checkin.html", {"user": u})


class Reset(PasswordResetConfirmView):
    """The link from /api/auth/reset. Setting a new password signs out every device."""
    template_name = "core/reset.html"
    success_url = "/reset/done"

    def form_valid(self, form):
        from django.core.cache import cache
        r = super().form_valid(form)
        Token.objects.filter(user=form.user).delete()
        cache.delete(f"login-fails:{form.user.email.lower()}")
        return r


def reset_done(req):
    return render(req, "core/reset.html", {"done": True})


def handoff(req, token):
    """Contact links from email land here. Nothing is decrypted in the browser: the page
    deep-links into the app, which does the crypto with store-signed code."""
    c = get_object_or_404(Contact, access_token=token)
    # Any Android app can claim the antemortem:// scheme and show a fake passphrase screen. An intent: link
    # names the package, so Chrome opens only the real app (or its Play Store page).
    app_link = (f"intent://c/{token}#Intent;scheme=antemortem;package=com.paxiimus.antemortem;end"
                if "Android" in req.headers.get("User-Agent", "") else f"antemortem://c/{token}")
    return render(req, "core/handoff.html", {"contact": c, "owner": c.owner, "app_link": app_link,
                                             "ios_url": settings.IOS_URL, "android_url": settings.ANDROID_URL})


def necropolis(req):
    notes = (PublicNote.objects.exclude(released_at=None).filter(removed_at=None).select_related("owner")
             .only("released_at", "owner__handle", "owner__display_name").order_by("-released_at"))
    return render(req, "core/necropolis.html", {"notes": notes[:100]})


def memorial(req, handle):
    owner = get_object_or_404(User.objects.select_related("public_note"), handle=handle)
    note = getattr(owner, "public_note", None)
    if not (note and note.released_at):   # don't confirm that a living person has an account
        raise Http404
    removed = bool(note.removed_at)
    ev = owner.release_events.filter(outcome="released").order_by("-resolved_at").first()
    ctx = {"owner": owner, "removed": removed, "note": note if note and note.released_at and not removed else None,
           "via_timelock": bool(ev and ev.trigger == "tlock")}
    if ctx["note"]:
        ctx["condolences"] = note.condolences.filter(hidden=False).select_related("author")
    return render(req, "core/memorial.html", ctx)


@require_POST
def condole(req, handle):
    note = get_object_or_404(PublicNote, owner__handle=handle, released_at__isnull=False, removed_at=None)
    if not req.user.is_authenticated:   # was a 500: an anonymous user can't be a condolence author
        return redirect("memorial", handle=handle)
    body = req.POST.get("body", "").strip()[:2000]
    if body:
        Condolence.objects.create(note=note, author=req.user, body=body)
    return redirect("memorial", handle=handle)


def apple_app_site_association(_):
    """Universal links: contact links and Final Words open the iOS app when it's installed."""
    from django.http import JsonResponse
    return JsonResponse({"applinks": {"apps": [], "details": [{"appID": settings.IOS_APP_ID, "paths": ["/c/*", "/necropolis/*"]}]}})


def assetlinks(_):
    """App Links: same for Android."""
    from django.http import JsonResponse
    return JsonResponse([{"relation": ["delegate_permission/common.handle_all_urls"],
                          "target": {"namespace": "android_app", "package_name": "com.paxiimus.antemortem",
                                     "sha256_cert_fingerprints": settings.ANDROID_CERT_FINGERPRINTS}}], safe=False)
