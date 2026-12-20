import logging
from datetime import timedelta

from celery import shared_task
from django.db.models import Q
from django.conf import settings
from django.utils import timezone

from . import limits, mail, release
from .models import User, VaultGrant

log = logging.getLogger(__name__)

NAG_DAYS = (0, 7, 14)       # emails to the user at these days overdue
CONTACT_ALERT_DAY = 30      # then ask contacts
MIN_INTERVAL_DAYS = 30      # nobody checking in more recently than this can be overdue
RESEAL_WARN_DAYS = 30       # remind users this long before their time lock opens
ROUNDS_PER_DAY = 86_400 // release.QUICKNET_PERIOD


def _notify(u, overdue, now):
    """Send what is owed, then record it. Sent state lives on the user, so a skipped or failed
    run is caught up on the next one (one reminder, not one per missed day)."""
    owed = sum(overdue >= d for d in NAG_DAYS)
    if u.nags_sent < owed:
        mail.send(u.email, "Ante Mortem — still here?",
                  f"Tap to check in: {settings.APP_URL}/checkin/{u.checkin_token}")
        u.nags_sent = owed
        u.save(update_fields=["nags_sent"])
    if overdue >= CONTACT_ALERT_DAY and not u.contacts_alerted_at:
        # Per contact, so one bounced address doesn't re-send to everyone else tomorrow.
        for c in u.contacts.filter(alerted_at=None):
            if mail.try_send(c.email, f"Has anyone heard from {u.display_name or u.handle}?",
                             f"They've missed their check-in. If they have died, attest here: "
                             f"{settings.APP_URL}/c/{c.access_token}"):
                c.alerted_at = now
                c.save(update_fields=["alerted_at"])
        if not u.contacts.filter(alerted_at=None).exists():
            u.contacts_alerted_at = now
            u.save(update_fields=["contacts_alerted_at"])


def _remind_reseal(u, now):
    """The time lock opens the Final Word to the server when its round arrives, so it's re-sealed further out
    whenever the owner unlocks the app. Someone who only checks in by email never re-seals: tell them, weekly."""
    note = getattr(u, "public_note", None)
    if not note or note.released_at:
        return
    days_left = (note.tlock_round - release.current_round(now)) // ROUNDS_PER_DAY
    if days_left > RESEAL_WARN_DAYS or (u.reseal_reminded_at and now - u.reseal_reminded_at < timedelta(days=7)):
        return
    mail.try_send(u.email, "Ante Mortem: open the app to keep your Final Word sealed",
                  f"The time lock on your Final Word opens in {max(days_left, 0)} days. Open Ante Mortem and unlock "
                  f"your vault to seal it again. Checking in by email doesn't do this.")
    u.reseal_reminded_at = now
    u.save(update_fields=["reseal_reminded_at"])


@shared_task
def disk_check():
    limits.warn_if_low()


@shared_task
def sweep():
    now = timezone.now()
    soon = release.current_round(now) + RESEAL_WARN_DAYS * ROUNDS_PER_DAY
    due = (User.objects.exclude(status="released")
           .filter(Q(status="pending") | Q(last_checkin__lte=now - timedelta(days=MIN_INTERVAL_DAYS))
                   | Q(public_note__released_at=None, public_note__tlock_round__lte=soon))
           .select_related("public_note").iterator(chunk_size=500))
    for u in due:
        try:   # one user's failure (mail, tlock CLI, bad data) must not stop the switch for everyone else
            _sweep_user(u, now)
        except Exception:
            log.exception("sweep failed for user %s; will retry next sweep", u.pk)


def _sweep_user(u, now):
    if u.status == "pending":
        ev = u.release_events.filter(outcome="").first()
        if ev and ev.cooling_off_until <= now:
            release.try_release(u)
        elif ev and ev.opened_at.date() < now.date():   # opening it sent today's warning
            release.warn_owner(u, ev)   # daily until it publishes: one lost email must not be the only warning
        return

    overdue = (now - u.checkin_due).days
    if overdue < 0:
        _remind_reseal(u, now)
        return
    if u.status == "alive":
        u.status = "lapsed"
        u.save(update_fields=["status"])
    try:
        _notify(u, overdue, now)
    except Exception:   # a mail outage must not block the timelock backstop
        log.exception("notify failed for user %s; will retry next sweep", u.pk)

    # Timelock backstop: the round has passed and they still haven't checked in. It gets the same
    # cooling-off and veto as an attestation, so email check-ins that never re-seal can't publish a living user's note.
    note = getattr(u, "public_note", None)
    if note and release.current_round() >= note.tlock_round:
        release.open_release(u, "tlock")


@shared_task
def deliver_letters():
    """Email contacts when an entry addressed to them opens on a date, or a set time after release.
    Entries that open at release are announced by the release email itself."""
    now = timezone.now()
    due = (VaultGrant.objects.filter(notified_at=None)
           .filter(Q(entry__release="date", entry__release_on__lte=now.date())
                   | Q(entry__release="after_death", entry__owner__status="released"))
           .select_related("entry__owner", "contact__owner"))
    by_contact: dict = {}
    for g in due:
        at = g.entry.opens_at()
        if at and at <= now:
            by_contact.setdefault(g.contact, []).append(g)
    for c, grants in by_contact.items():
        o = c.owner
        name = o.display_name or o.handle
        if mail.try_send(c.email, f"{name} left you something",
                         f"{name} asked Ante Mortem to give you this today. Open it with the share passphrase they "
                         f"gave you.\nOpen in Ante Mortem: {settings.APP_URL}/c/{c.access_token}"):
            VaultGrant.objects.filter(pk__in=[g.pk for g in grants]).update(notified_at=now)
