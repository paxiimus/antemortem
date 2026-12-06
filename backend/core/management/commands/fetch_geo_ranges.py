"""Download DB-IP's free IP-to-country CSV and keep only the blocked countries' ranges.
Run when the image is built (backend/Dockerfile.prod); each deploy refreshes the data."""
import csv
import gzip
import io
import ipaddress
import urllib.request
from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

URL = "https://download.db-ip.com/free/dbip-country-lite-{}.csv.gz"


def months_back(n):
    d = date.today().replace(day=1)
    for _ in range(n):
        yield d.strftime("%Y-%m")
        d = (d.replace(day=1) - date.resolution).replace(day=1)


class Command(BaseCommand):
    help = "Fetch the IP ranges of the countries in GEO_BLOCK into GEO_RANGES_FILE."

    def add_arguments(self, p):
        p.add_argument("--from-file", help="Use a local dbip-country-lite CSV (.csv or .csv.gz) instead of downloading")

    def handle(self, *a, from_file=None, **kw):
        countries = set(settings.GEO_BLOCK)
        if not countries:
            raise CommandError("GEO_BLOCK is empty")
        data = open(from_file, "rb").read() if from_file else self.download()
        if data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        rows = []
        for start, end, cc, *_ in csv.reader(io.StringIO(data.decode())):
            if cc in countries:
                s, e = ipaddress.ip_address(start), ipaddress.ip_address(end)
                rows.append((s.version, int(s), start, end))
        if not rows:
            raise CommandError(f"No ranges found for {sorted(countries)}: the file format may have changed")
        rows.sort()
        out = settings.GEO_RANGES_FILE
        with open(out, "w") as f:
            f.writelines(f"{start},{end}\n" for _, _, start, end in rows)
        self.stdout.write(f"{len(rows)} ranges for {','.join(sorted(countries))} → {out}")

    def download(self):
        for month in months_back(3):   # this month's file appears early in the month; fall back if it isn't out yet
            try:
                with urllib.request.urlopen(URL.format(month), timeout=60) as r:
                    return r.read()
            except Exception as e:
                self.stderr.write(f"{month}: {e}")
        raise CommandError("Couldn't download the DB-IP country file")
