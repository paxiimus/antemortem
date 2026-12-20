"""Release logic. The server holds nothing that decrypts: no Shamir share, only a tlock
ciphertext whose key does not exist until the drand round is published, and whatever
shares contacts choose to submit after attesting."""
import base64
import json
import logging
import subprocess
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import final_word, mail, shamir
from .models import Condolence, PublicNote, ReleaseEvent, User

QUICKNET_GENESIS, QUICKNET_PERIOD = 1692803367, 3
log = logging.getLogger(__name__)


def current_round(now=None) -> int:
    now = now or timezone.now()
    return int((now.timestamp() - QUICKNET_GENESIS) // QUICKNET_PERIOD) + 1


def open_release(user: User, trigger: str) -> ReleaseEvent:
    # Locked: the last two contacts confirming at the same moment must open one release, not two.
    with transaction.atomic():
        User.objects.select_for_update().filter(pk=user.pk).first()
        ev = user.release_events.filter(outcome="").first()
        if ev:
            return ev
        user.status = "pending"
        user.save(update_fields=["status"])
        ev = ReleaseEvent.objects.create(
            user=user, trigger=trigger,
            cooling_off_until=timezone.now() + timedelta(days=settings.ATTESTATION_COOLING_OFF_DAYS))
    warn_owner(user, ev)
    return ev


def warn_owner(user: User, ev: ReleaseEvent):
    why = ("Every one of your contacts has confirmed your death." if ev.trigger == "attest"
           else "You haven't checked in, and the time lock on your note has expired.")
    mail.try_send(user.email, "Ante Mortem: your Final Word is about to be published",
                  f"{why} Your Final Word will be published and your vault released on "
                  f"{ev.cooling_off_until:%d %B %Y}.\n\nIf you're alive, check in to cancel: "
                  f"{settings.APP_URL}/checkin/{user.checkin_token}")


def shares_submitted(note: PublicNote) -> list[bytes]:
    return [bytes(c.submitted_share) for c in note.owner.contacts.exclude(submitted_share=None)]


def try_release(user: User) -> bool:
    """Called once the cooling-off has passed. With no note, every contact's attestation still releases the vault."""
    note = getattr(user, "public_note", None)
    if note and note.released_at:
        return False
    if note:
        plain = _decrypt_via_shamir(note) or _decrypt_via_tlock(note)
        if plain is None:
            # Contacts' shares don't open it (it was re-sealed for a different set of contacts) and the time
            # lock hasn't opened yet. It stays pending, and releases when the time lock does.
            log.warning("release of user %s is due but the note can't be opened yet", user.pk)
            return False
        note.body_plain, note.released_at = final_word.decode(plain)["text"], timezone.now()
        note.save()
    elif not user.release_events.filter(outcome="", trigger="attest").exists():
        return False
    user.status, user.released_at = "released", timezone.now()
    user.save(update_fields=["status", "released_at"])
    user.release_events.filter(outcome="").update(outcome="released", resolved_at=timezone.now())
    for c in user.contacts.all():
        memorial = f"\nTheir Final Word: {settings.APP_URL}/necropolis/{user.handle}" if note else ""
        mail.try_send(c.email, f"{user.display_name or user.handle} has died",
                      f"Anything they left for you opens with the share passphrase they gave you, now or on the "
                      f"date they chose.\nOpen in Ante Mortem: {settings.APP_URL}/c/{c.access_token}{memorial}")
    return True


def _decrypt_via_shamir(note):
    shares = shares_submitted(note)
    if not note.shamir_threshold or len(shares) < note.shamir_threshold:
        return None
    try:   # shares come from contacts: a duplicate or malformed one must not crash the sweep
        key = shares[0] if note.shamir_threshold == 1 else shamir.combine(shares[: note.shamir_threshold])
    except (ValueError, IndexError):
        return None
    return _aead_open(key, note)


def _decrypt_via_tlock(note):
    if current_round() < note.tlock_round:
        return None
    # tlock unwrap lives in the shared TS package; call it via node.
    try:
        out = subprocess.run(
            ["node", settings.TLOCK_CLI, "tlock-decrypt", note.tlock_chain,
             base64.b64encode(bytes(note.tlock_wrapped_key)).decode()],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        log.exception("tlock CLI failed for note %s", note.pk)
        return None
    if out.returncode:
        log.error("tlock CLI exit %s for note %s: %s", out.returncode, note.pk, out.stderr[-500:])
        return None
    try:   # strict: stray output mixed into stdout must fail loudly, not decode to a wrong key
        key = base64.b64decode(out.stdout.strip(), validate=True)
    except ValueError:
        log.error("tlock CLI printed something other than a key for note %s", note.pk)
        return None
    return _aead_open(key, note)


def _aead_open(key: bytes, note: PublicNote):
    import nacl.bindings as b  # PyNaCl: XChaCha20-Poly1305, matches libsodium client
    try:
        pt = b.crypto_aead_xchacha20poly1305_ietf_decrypt(
            bytes(note.body_ct), None, bytes(note.nonce), key)
        return pt.decode()
    except Exception:
        return None
