"""Storage caps and the free-disk guard. The guard applies only to endpoints that add user data; check-ins
always work, because refusing them on a full disk could release the notes of people who are alive."""
import shutil
import time

from django.conf import settings
from rest_framework.exceptions import APIException
from rest_framework.permissions import BasePermission

from . import mail

_free = (float("-inf"), 0)


def free_bytes() -> int:
    """Free space on the server's disk, re-read at most every 30 seconds."""
    global _free
    if time.monotonic() - _free[0] > 30:
        _free = (time.monotonic(), shutil.disk_usage(settings.DISK_CHECK_PATH).free)
    return _free[1]


class DiskFull(APIException):
    status_code = 507
    default_detail = "The server is low on storage. Try again later."


class HasDiskSpace(BasePermission):
    def has_permission(self, req, view):
        if req.method in ("GET", "HEAD", "OPTIONS", "DELETE") or free_bytes() >= settings.DISK_MIN_FREE_BYTES:
            return True
        raise DiskFull()


def warn_if_low():
    """Run by the daily sweep: email the operator before writes start being refused."""
    u = shutil.disk_usage(settings.DISK_CHECK_PATH)
    if u.free < 2 * settings.DISK_MIN_FREE_BYTES or u.free < 0.15 * u.total:
        mail.try_send(settings.OPS_EMAIL, "Ante Mortem: disk space low",
                      f"{u.free / 1024**3:.1f} GB free of {u.total / 1024**3:.1f} GB. New vault entries, notes, "
                      f"contacts and sign-ups are refused below {settings.DISK_MIN_FREE_BYTES / 1024**3:.1f} GB free.")
