import base64

from django.conf import settings
from rest_framework import serializers

from .models import Contact, PublicNote, User, VaultEntry


class B64(serializers.Field):
    def to_representation(self, v):
        return base64.b64encode(bytes(v)).decode()

    def to_internal_value(self, s):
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
        interval = d.get("checkin_interval_days", getattr(self.instance, "checkin_interval_days", 90))
        horizon = d.get("tlock_horizon_days", getattr(self.instance, "tlock_horizon_days", 540))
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

    def validate_handle(self, v):
        if User.objects.filter(handle=v).exists() or User.objects.filter(username=v).exists():
            raise serializers.ValidationError("That handle is taken.")
        return v


class VaultEntrySerializer(serializers.ModelSerializer):
    title_ct = B64()
    body_ct = B64()
    blob_ct = B64(required=False, allow_null=True)
    nonce = B64()

    class Meta:
        model = VaultEntry
        fields = ["id", "title_ct", "body_ct", "blob_ct", "blob_mime", "nonce", "updated_at"]

    def validate_blob_ct(self, v):
        if v and len(v) > settings.MAX_VAULT_BLOB_BYTES:
            raise serializers.ValidationError("blob too large")
        return v


class PublicNoteSerializer(serializers.ModelSerializer):
    owner_copy_ct = B64()
    owner_nonce = B64()
    body_ct = B64()
    nonce = B64()
    tlock_wrapped_key = B64()

    class Meta:
        model = PublicNote
        fields = ["owner_copy_ct", "owner_nonce", "body_ct", "nonce", "tlock_wrapped_key", "tlock_round", "tlock_chain",
                  "shamir_threshold", "updated_at"]


class ContactSerializer(serializers.ModelSerializer):
    share_ct = B64()
    share_nonce = B64()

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

    def update(self, c, d):
        # A new share belongs to a new note key. A share submitted for the old key is useless, and
        # the owner re-sealing means they're alive, so drop any attestation along with it.
        if "share_ct" in d and bytes(d["share_ct"]) != bytes(c.share_ct):
            c.submitted_share, c.attested_at = None, None
        return super().update(c, d)
