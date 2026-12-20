import secrets

from django.db import IntegrityError, transaction

from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import AnonRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView

from django.conf import settings

from . import mail
from .limits import HasDiskSpace
from .models import CheckIn, Contact, PublicNote, User, VaultEntry, VaultGrant
from .serializers import (ContactSerializer, GrantSerializer, PublicNoteSerializer, RegisterSerializer,
                          UserSerializer, VaultEntrySerializer)


class AuthThrottle(AnonRateThrottle):
    scope, rate = "auth", "10/min"   # password guessing


class RegisterThrottle(AnonRateThrottle):
    scope, rate = "register", "5/hour"   # each account can store up to ~33 MB


@api_view(["POST"])
@permission_classes([AllowAny, HasDiskSpace])
@throttle_classes([RegisterThrottle])
def register(req):
    s = RegisterSerializer(data=req.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    try:
        with transaction.atomic():
            u = User.objects.create_user(username=d["handle"], email=d["email"], password=d["password"],
                                         handle=d["handle"], kdf_salt=secrets.token_bytes(16))
            t = Token.objects.create(user=u)
    except IntegrityError:   # lost a race with another sign-up for the same email or handle
        return Response({"detail": "That email or handle is taken."}, 400)
    return Response({"token": t.key, **UserSerializer(u).data}, 201)


ACCOUNT_FAILS, ACCOUNT_FAIL_WINDOW = 20, 3600   # wrong passwords per account per hour, from any number of IPs


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def login(req):
    from django.core.cache import cache
    email = str(req.data.get("email", "")).strip().lower()
    fails = f"login-fails:{email}"
    if cache.get(fails, 0) >= ACCOUNT_FAILS:
        return Response({"detail": "Too many wrong passwords. Try again in an hour, or reset your password."}, 429)
    u = User.objects.filter(email__iexact=email).first()
    if not u:
        User().set_password(req.data.get("password", ""))   # same work as a real check: timing doesn't reveal accounts
    if not u or not u.is_active or not u.check_password(req.data.get("password", "")):
        if not cache.add(fails, 1, ACCOUNT_FAIL_WINDOW):
            try:
                cache.incr(fails)
            except ValueError:   # expired between the two calls
                cache.set(fails, 1, ACCOUNT_FAIL_WINDOW)
        return Response(status=401)
    cache.delete(fails)
    t, _ = Token.objects.get_or_create(user=u)
    return Response({"token": t.key, **UserSerializer(u).data})


class ResetThrottle(AnonRateThrottle):
    scope, rate = "reset", "5/hour"   # each one sends an email


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ResetThrottle])
def reset(req):
    """Email a link to set a new sign-in password. The vault passphrase is separate and can't be reset.
    Same answer whether or not the email has an account."""
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode
    u = User.objects.filter(email__iexact=str(req.data.get("email", "")).strip(), is_active=True).first()
    if u:
        link = f"{settings.APP_URL}/reset/{urlsafe_base64_encode(force_bytes(u.pk))}/{default_token_generator.make_token(u)}"
        mail.try_send(u.email, "Ante Mortem: reset your password",
                      f"Set a new sign-in password: {link}\nThe link works for an hour. Your vault passphrase "
                      f"doesn't change. If you didn't ask for this, ignore it.")
    return Response(status=202)


@api_view(["POST"])
def logout(req):
    Token.objects.filter(user=req.user).delete()
    return Response(status=204)


class Me(APIView):
    def get(self, req):
        return Response(UserSerializer(req.user).data)

    def patch(self, req):
        s = UserSerializer(req.user, data=req.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)

    def delete(self, req):
        # In-app account deletion (App Store 5.1.1(v), Google Play). The password is asked again so an
        # unlocked phone can't erase an account in one tap. Everything cascades from the user: vault, note,
        # contacts, check-ins, release events, condolences they wrote, and the API token.
        if not req.user.check_password(req.data.get("password", "")):
            return Response({"password": "Wrong password."}, status=403)
        req.user.delete()
        return Response(status=204)


@api_view(["POST"])
def checkin(req):
    if req.user.status == "released":   # final: see views.checkin
        return Response({"detail": "Your Final Word has been released. A release can't be undone."}, 409)
    req.user.check_in()
    CheckIn.objects.create(user=req.user, via="app")
    return Response(UserSerializer(req.user).data)


class OwnedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasDiskSpace]

    def get_queryset(self):
        return self.serializer_class.Meta.model.objects.filter(owner=self.request.user).order_by("id")

    def perform_create(self, s):
        s.save(owner=self.request.user)


class VaultViewSet(OwnedViewSet):
    """The list leaves attachments out: unlocking shouldn't download up to 5 MB per entry. GET /vault/<id>/ has it."""
    serializer_class = VaultEntrySerializer

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related("grants")
        return qs.defer("blob_ct") if self.action == "list" else qs

    def get_serializer(self, *a, **kw):
        s = super().get_serializer(*a, **kw)
        if self.action == "list":
            s.child.fields.pop("blob_ct", None)
        return s


class ContactViewSet(OwnedViewSet):
    serializer_class = ContactSerializer

    @action(detail=True, methods=["post"])
    def grants(self, req, pk=None):
        """Add or replace this contact's copies of entry keys: [{entry, key_ct}]. Used when a contact is
        added and every entry addressed to everyone has to be wrapped for them."""
        c = self.get_object()
        s = GrantSerializer(data=req.data.get("grants") if isinstance(req.data, dict) else None, many=True)
        s.is_valid(raise_exception=True)
        ids = [g.get("entry") for g in s.validated_data]
        if None in ids or VaultEntry.objects.filter(owner=req.user, id__in=ids).count() != len(set(ids)):
            return Response({"grants": "Unknown entry."}, 400)
        for g in s.validated_data:
            VaultGrant.objects.update_or_create(entry_id=g["entry"], contact=c, defaults={"key_ct": g["key_ct"]})
        return Response(status=204)


class PublicNoteView(APIView):
    """PUT replaces the note wholesale: client re-encrypts, re-wraps to a new drand round,
    and re-splits the key whenever contacts change or the user logs in."""
    permission_classes = [IsAuthenticated, HasDiskSpace]

    def get(self, req):
        n = get_object_or_404(PublicNote, owner=req.user)
        return Response(PublicNoteSerializer(n).data)

    def put(self, req):
        n = PublicNote.objects.filter(owner=req.user).first()
        if n and n.released_at:
            return Response({"detail": "This note has been published and can't be changed."}, 409)
        s = PublicNoteSerializer(n, data=req.data)
        s.is_valid(raise_exception=True)
        if s.validated_data["shamir_threshold"] != req.user.contacts.count():
            return Response({"shamir_threshold": "must equal number of contacts"}, 400)
        s.save(owner=req.user)
        return Response(s.data, status.HTTP_200_OK if n else status.HTTP_201_CREATED)
