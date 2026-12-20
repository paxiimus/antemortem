import base64
import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from .models import Contact, PublicNote, User, VaultEntry, VaultGrant


class B64(serializers.Field):
    def __init__(self, max_bytes=None, **kw):
        self.max_bytes = max_bytes
        super().__init__(**kw)

    def to_representation(self, v):
        return base64.b64encode(bytes(v)).decode()

    def to_internal_value(self, s):
        if not isinstance(s, str) or (self.max_bytes and len(s) > self.max_bytes * 4 // 3 + 4):
            raise serializers.ValidationError("Too large." if isinstance(s, str) else "bad base64")
        try:
            return base64.b64decode(s, validate=True)
        except Exception:
            raise serializers.ValidationError("bad base64")


class UserSerializer(serializers.ModelSerializer):
    kdf_salt = B64()
    reseal_needed = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "handle", "display_name", "kdf_salt", "status",
                  "checkin_interval_days", "tlock_horizon_days", "last_checkin", "reseal_needed"]
        # Email and handle are set at registration: the handle is the memorial address and the username.
        read_only_fields = ["email", "handle", "status", "last_checkin", "kdf_salt"]

    def get_reseal_needed(self, u):
        """A release was cancelled after the note was last sealed. Its contacts' shares reached the server,
        so the app should seal again under a fresh key."""
        note = getattr(u, "public_note", None)
        return bool(note and not note.released_at and
                    u.release_events.filter(outcome="vetoed", resolved_at__gt=note.updated_at).exists())

    def validate(self, d):
        interval = d.get("checkin_interval_days", getattr(self.instance, "checkin_interval_days", 300))
        horizon = d.get("tlock_horizon_days", getattr(self.instance, "tlock_horizon_days", 600))
        if not 30 <= interval <= 365:
            raise serializers.ValidationError("check-in interval must be 30-365 days")
        if horizon < settings.MIN_TLOCK_MULTIPLIER * interval:
            raise serializers.ValidationError("tlock horizon must be >= 2x check-in interval")
        return d


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    handle = serializers.RegexField(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])?$",
                                    error_messages={"invalid": "3 to 40 lowercase letters, numbers and hyphens."})
    password = serializers.CharField(min_length=8, max_length=256)

    def validate_email(self, v):
        v = v.strip().lower()
        if User.objects.filter(email__iexact=v).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return v

    def validate(self, d):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        try:
            validate_password(d["password"], User(email=d["email"], username=d["handle"]))
        except ValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)})
        return d

    def validate_handle(self, v):
        if User.objects.filter(handle=v).exists() or User.objects.filter(username=v).exists():
            raise serializers.ValidationError("That handle is taken.")
        return v


NEW_ACCOUNT_DATED_DELAY_DAYS = 30


class GrantSerializer(serializers.Serializer):
    contact = serializers.IntegerField(required=False)
    entry = serializers.IntegerField(required=False)
    key_ct = B64(max_bytes=128)


class VaultEntrySerializer(serializers.ModelSerializer):
    title_ct = B64(max_bytes=settings.MAX_VAULT_FIELD_BYTES)
    body_ct = B64(max_bytes=settings.MAX_VAULT_FIELD_BYTES)
    blob_ct = B64(required=False, allow_null=True)
    nonce = B64(max_bytes=64)
    owner_key_ct = B64(max_bytes=128, required=False, allow_null=True)
    grants = GrantSerializer(many=True, write_only=True, required=False)   # replaces all grants when sent
    contacts = serializers.SerializerMethodField()                         # who holds a grant

    class Meta:
        model = VaultEntry
        fields = ["id", "title_ct", "body_ct", "blob_ct", "blob_mime", "nonce", "owner_key_ct", "everyone",
                  "release", "release_on", "release_delay_days", "grants", "contacts", "updated_at"]

    def get_contacts(self, e):
        return [g.contact_id for g in e.grants.all()]   # prefetched by the viewset

    def validate_blob_ct(self, v):
        if v and len(v) > settings.MAX_VAULT_BLOB_BYTES:
            raise serializers.ValidationError("Attachment too large." if settings.MAX_VAULT_BLOB_BYTES else "Attachments aren't supported yet.")
        return v

    def validate(self, d):
        u = self.context["request"].user
        if not self.instance and VaultEntry.objects.filter(owner=u).count() >= settings.MAX_VAULT_ENTRIES:
            raise serializers.ValidationError(f"A vault holds at most {settings.MAX_VAULT_ENTRIES} entries.")
        cur = lambda k, default=None: d.get(k, getattr(self.instance, k, default))
        release = cur("release", "death")
        if release == "date":
            if not cur("release_on"):
                raise serializers.ValidationError({"release_on": "Pick the date it opens."})
            if "release_on" in d and d["release_on"] < timezone.localdate():
                raise serializers.ValidationError({"release_on": "That date has passed."})
            # Dated entries email their contacts. A new account could otherwise add strangers as contacts and
            # mail them tomorrow, in a name it chose, from our sender: spam that costs a month per account.
            first = timezone.localdate(u.date_joined) + timedelta(days=NEW_ACCOUNT_DATED_DELAY_DAYS)
            if "release_on" in d and d["release_on"] < first:
                raise serializers.ValidationError({"release_on": f"In your first {NEW_ACCOUNT_DATED_DELAY_DAYS} days, "
                                                                 f"pick {first.day} {first:%B %Y} or later."})
        if release == "after_death" and not (1 <= (cur("release_delay_days") or 0) <= 36500):
            raise serializers.ValidationError({"release_delay_days": "Between 1 day and 100 years."})
        if "grants" in d:
            ids = [g.get("contact") for g in d["grants"]]
            if None in ids or len(set(ids)) != len(ids):
                raise serializers.ValidationError({"grants": "One grant per contact."})
            if Contact.objects.filter(owner=u, id__in=ids).count() != len(ids):
                raise serializers.ValidationError({"grants": "Unknown contact."})
        return d

    def create(self, d):
        grants = d.pop("grants", [])
        e = super().create(d)
        self._grant(e, grants)
        return e

    def update(self, e, d):
        grants = d.pop("grants", None)
        e = super().update(e, d)
        if grants is not None:
            # Keep when each contact was told, so changing access on an opened entry doesn't email them again.
            told = dict(e.grants.values_list("contact_id", "notified_at"))
            e.grants.all().delete()
            self._grant(e, grants, told)
        return e

    @staticmethod
    def _grant(e, grants, told=None):
        told = told or {}
        VaultGrant.objects.bulk_create([VaultGrant(entry=e, contact_id=g["contact"], key_ct=g["key_ct"],
                                                   notified_at=told.get(g["contact"])) for g in grants])
        if hasattr(e, "_prefetched_objects_cache"):
            e._prefetched_objects_cache.pop("grants", None)


def tlock_stanza(wrapped: bytes):
    """(round, chain hash) from the age header of a tlock ciphertext (armored, as tlock-js writes it), or None."""
    try:
        lines = bytes(wrapped).decode().strip().splitlines()
        body = base64.b64decode("".join(lines[1:-1])) if lines[0].startswith("-----BEGIN AGE") else bytes(wrapped)
        for line in body.split(b"\n"):
            if line.startswith(b"-> tlock "):
                _, _, rnd, chain = line.decode().split(" ")
                return int(rnd), chain
    except (ValueError, IndexError):
        pass
    return None


class PublicNoteSerializer(serializers.ModelSerializer):
    owner_copy_ct = B64(max_bytes=settings.MAX_NOTE_BYTES)
    owner_nonce = B64(max_bytes=64)
    body_ct = B64(max_bytes=settings.MAX_NOTE_BYTES)
    nonce = B64(max_bytes=64)
    tlock_wrapped_key = B64(max_bytes=4096)

    class Meta:
        model = PublicNote
        fields = ["owner_copy_ct", "owner_nonce", "body_ct", "nonce", "tlock_wrapped_key", "tlock_round", "tlock_chain",
                  "shamir_threshold", "updated_at"]

    def validate(self, d):
        # The sweep trusts tlock_round to know when the time lock opens. Make sure it's the round the key is
        # really sealed to: a wrong one would start a release that can never complete, or none at all.
        from .release import current_round
        if not re.fullmatch(r"[0-9a-f]{64}", d["tlock_chain"]):
            raise serializers.ValidationError({"tlock_chain": "Not a drand chain hash."})
        if tlock_stanza(d["tlock_wrapped_key"]) != (d["tlock_round"], d["tlock_chain"]):
            raise serializers.ValidationError({"tlock_round": "Doesn't match the time-lock ciphertext."})
        if d["tlock_round"] <= current_round():
            raise serializers.ValidationError({"tlock_round": "That round has already passed."})
        return d


class ContactSerializer(serializers.ModelSerializer):
    share_ct = B64(max_bytes=512)
    share_nonce = B64(max_bytes=64)

    class Meta:
        model = Contact
        fields = ["id", "name", "email", "share_ct", "share_nonce", "attested_at"]
        read_only_fields = ["attested_at"]

    def validate_email(self, v):
        v = v.strip().lower()
        others = Contact.objects.filter(owner=self.context["request"].user, email__iexact=v)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError("You've already added this contact.")
        return v

    def validate(self, d):
        u = self.context["request"].user
        if not self.instance and Contact.objects.filter(owner=u).count() >= settings.MAX_CONTACTS:
            raise serializers.ValidationError(f"You can have at most {settings.MAX_CONTACTS} contacts.")
        return d

    def update(self, c, d):
        # A new share belongs to a new note key. A share submitted for the old key is useless, and
        # the owner re-sealing means they're alive, so drop any attestation along with it.
        if "share_ct" in d and bytes(d["share_ct"]) != bytes(c.share_ct):
            c.submitted_share, c.attested_at = None, None
        return super().update(c, d)
