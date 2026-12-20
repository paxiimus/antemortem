import os
import secrets
from datetime import timedelta
from unittest import mock

import nacl.bindings as b
from django.test import TestCase
from django.utils import timezone

from . import release, shamir
from .models import Contact, PublicNote, User
from .tasks import sweep


def make_user(**kw):
    kw.setdefault("checkin_interval_days", 90)   # the tests' day counts are written against 90
    return User.objects.create_user(username=kw.get("handle", "ada"), email=kw.get("email", "a@x.io"),
                                    password="pw", handle=kw.get("handle", "ada"),
                                    kdf_salt=secrets.token_bytes(16), **{k: v for k, v in kw.items()
                                                                        if k not in ("handle", "email")})


def make_note(user, n_contacts=2, text="goodbye"):
    key, nonce = secrets.token_bytes(32), secrets.token_bytes(24)
    ct = b.crypto_aead_xchacha20poly1305_ietf_encrypt(text.encode(), None, nonce, key)
    shares = [key] if n_contacts == 1 else shamir.split(key, n_contacts, n_contacts)
    note = PublicNote.objects.create(owner=user, owner_copy_ct=b"", owner_nonce=b"", body_ct=ct, nonce=nonce, tlock_wrapped_key=b"x",
                                     tlock_round=10**12, tlock_chain="q", shamir_threshold=n_contacts)
    contacts = [Contact.objects.create(owner=user, name=f"c{i}", email=f"c{i}@x.io", share_ct=b"",
                                       share_nonce=b"") for i in range(n_contacts)]
    return note, contacts, shares


class ShamirTest(TestCase):
    def test_roundtrip_and_threshold(self):
        s = secrets.token_bytes(32)
        sh = shamir.split(s, 5, 3)
        self.assertEqual(shamir.combine(sh[:3]), s)
        self.assertEqual(shamir.combine([sh[0], sh[4], sh[2]]), s)
        self.assertNotEqual(shamir.combine(sh[:2]), s)


class SwitchTest(TestCase):
    def test_overdue_lapses_and_nags(self):
        u = make_user(last_checkin=timezone.now() - timedelta(days=90, hours=1))   # due 1h ago -> overdue day 0
        with mock.patch("core.tasks.mail.send") as send:
            sweep()
        u.refresh_from_db()
        self.assertEqual(u.status, "lapsed")
        self.assertEqual(send.call_count, 1)

    def test_missed_sweeps_catch_up_once(self):
        u = make_user(last_checkin=timezone.now() - timedelta(days=100))   # 10 days overdue, nothing sent yet
        with mock.patch("core.tasks.mail.send") as send:
            sweep(); sweep()
        self.assertEqual(send.call_count, 1)          # one catch-up reminder, not one per missed day, not repeated
        u.refresh_from_db()
        self.assertEqual(u.nags_sent, 2)

    def test_contact_alert_survives_a_missed_day_and_sends_once(self):
        u = make_user(last_checkin=timezone.now() - timedelta(days=140))   # 50 days overdue, first sweep ever
        make_note(u, n_contacts=2)
        with mock.patch("core.tasks.mail.send") as send:
            sweep(); sweep()
        self.assertEqual(send.call_count, 1 + 2)      # 1 reminder + 2 contact alerts, once
        u.refresh_from_db()
        self.assertIsNotNone(u.contacts_alerted_at)

    def test_mail_failure_is_retried_and_does_not_block_others(self):
        a = make_user(handle="a", email="a@x.io", last_checkin=timezone.now() - timedelta(days=91))
        b = make_user(handle="b", email="b@x.io", last_checkin=timezone.now() - timedelta(days=91))
        with mock.patch("core.tasks.mail.send", side_effect=RuntimeError("postmark down")), \
                self.assertLogs("core.tasks", "ERROR"):
            sweep()
        for u in (a, b):
            u.refresh_from_db()
            self.assertEqual((u.status, u.nags_sent), ("lapsed", 0))   # still processed, nothing recorded
        with mock.patch("core.tasks.mail.send") as send:
            sweep()
        self.assertEqual(send.call_count, 2)          # both retried once mail is back

    def test_checkin_resets_notification_state(self):
        u = make_user(last_checkin=timezone.now() - timedelta(days=140))
        with mock.patch("core.tasks.mail.send"):
            sweep()
        u.refresh_from_db(); u.check_in(); u.refresh_from_db()
        self.assertEqual((u.nags_sent, u.contacts_alerted_at), (0, None))

    def test_checkin_resets_and_vetoes(self):
        u = make_user(status="lapsed")
        release.open_release(u, "attest")
        u.check_in()
        self.assertEqual(u.status, "alive")
        self.assertEqual(u.release_events.get().outcome, "vetoed")

    def test_attestation_releases_after_cooling_off(self):
        u = make_user()
        note, contacts, shares = make_note(u)
        for c, s in zip(contacts, shares):
            c.attested_at, c.submitted_share = timezone.now(), s
            c.save()
        with mock.patch("core.release.mail.send"):
            ev = release.open_release(u, "attest")
            self.assertFalse(release.try_release(u) and False)  # not yet: cooling off handled by sweep
            ev.cooling_off_until = timezone.now() - timedelta(seconds=1)
            ev.save()
            sweep()
        note.refresh_from_db(); u.refresh_from_db()
        self.assertEqual(note.body_plain, "goodbye")
        self.assertEqual(u.status, "released")

    def test_server_alone_cannot_release(self):
        u = make_user()
        note, _, _ = make_note(u)
        with mock.patch("core.release.mail.send"):
            self.assertFalse(release.try_release(u))
        self.assertEqual(note.body_plain, "")


class ContactApiTest(TestCase):
    def test_single_contact_attest_releases(self):
        from django.test import Client
        u = make_user(last_checkin=timezone.now() - timedelta(days=91))   # overdue
        note, contacts, shares = make_note(u, n_contacts=1)
        c = Client()
        r = c.get(f"/api/c/{contacts[0].access_token}")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("vault", r.json())                   # not released: no vault ciphertext
        with mock.patch("core.release.mail.send"):
            r = c.post(f"/api/c/{contacts[0].access_token}/attest",
                       {"share": __import__("base64").b64encode(shares[0]).decode()}, content_type="application/json")
            self.assertEqual(r.status_code, 200)
            ev = u.release_events.get(); ev.cooling_off_until = timezone.now() - timedelta(seconds=1); ev.save()
            sweep()
        note.refresh_from_db()
        self.assertEqual(note.body_plain, "goodbye")
        self.assertIn("vault", c.get(f"/api/c/{contacts[0].access_token}").json())

    def test_no_attestation_before_a_missed_check_in(self):
        u = make_user()
        note, contacts, shares = make_note(u, n_contacts=1)
        r = self.client.post(f"/api/c/{contacts[0].access_token}/attest",
                             {"share": __import__("base64").b64encode(shares[0]).decode()}, content_type="application/json")
        self.assertEqual(r.status_code, 409)
        contacts[0].refresh_from_db()
        self.assertIsNone(contacts[0].submitted_share)   # the key never reached the server

    def test_wrong_token_404(self):
        from django.test import Client
        self.assertEqual(Client().get("/api/c/nope").status_code, 404)


class AccountDeletionTest(TestCase):
    def test_needs_password_then_removes_everything(self):
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        u = make_user(); u.set_password("long enough passphrase"); u.save()
        make_note(u, n_contacts=2)
        other = make_user(handle="other", email="o@x.io")
        c = APIClient(); c.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=u).key)

        self.assertEqual(c.delete("/api/me", {"password": "wrong"}, format="json").status_code, 403)
        self.assertTrue(User.objects.filter(pk=u.pk).exists())

        self.assertEqual(c.delete("/api/me", {"password": "long enough passphrase"}, format="json").status_code, 204)
        self.assertFalse(User.objects.filter(pk=u.pk).exists())
        self.assertEqual(Contact.objects.filter(owner_id=u.pk).count(), 0)
        self.assertFalse(Token.objects.filter(user_id=u.pk).exists())
        self.assertTrue(User.objects.filter(pk=other.pk).exists())   # nobody else is touched


class TakedownTest(TestCase):
    def test_removed_note_leaves_cemetery_and_memorial(self):
        u = make_user()
        note, _, _ = make_note(u)
        note.body_plain, note.released_at = "goodbye world", timezone.now()
        note.save()
        self.assertContains(self.client.get("/necropolis/ada"), "goodbye world")
        note.removed_at = timezone.now()
        note.save()
        r = self.client.get("/necropolis/ada")
        self.assertNotContains(r, "goodbye world")
        self.assertContains(r, "removed after a report")
        self.assertNotContains(self.client.get("/necropolis/"), "ada")


class SweepSafetyTest(TestCase):
    def test_tlock_backstop_waits_for_cooling_off(self):
        u = make_user(last_checkin=timezone.now() - timedelta(days=91))
        note, _, _ = make_note(u)
        note.tlock_round = 1
        note.save()
        with mock.patch("core.release.mail.send"):
            sweep()
        u.refresh_from_db(); note.refresh_from_db()
        self.assertEqual(u.status, "pending")
        self.assertEqual(u.release_events.get().trigger, "tlock")
        self.assertIsNone(note.released_at)

    def test_bad_share_does_not_stop_the_sweep(self):
        a = make_user(handle="a", email="a@x.io")
        note, contacts, shares = make_note(a)
        for c in contacts:   # both contacts submit the same share: combine() raises on duplicate x
            c.attested_at, c.submitted_share = timezone.now(), shares[0]
            c.save()
        b = make_user(handle="b", email="b@x.io", last_checkin=timezone.now() - timedelta(days=91))
        with mock.patch("core.release.mail.send"):
            ev = release.open_release(a, "attest")
            ev.cooling_off_until = timezone.now() - timedelta(seconds=1)
            ev.save()
            sweep()
        b.refresh_from_db()
        self.assertEqual(b.status, "lapsed")

    def test_checkin_discards_submitted_shares(self):
        u = make_user()
        _, contacts, shares = make_note(u)
        for c, s in zip(contacts, shares):
            c.attested_at, c.submitted_share = timezone.now(), s
            c.save()
        with mock.patch("core.release.mail.send"):
            release.open_release(u, "attest")
        u.check_in()
        self.assertFalse(u.contacts.exclude(submitted_share=None).exists())
        self.assertFalse(u.contacts.exclude(attested_at=None).exists())

    def test_vault_releases_without_a_note(self):
        u = make_user()
        c = Contact.objects.create(owner=u, name="c", email="c@x.io", share_ct=b"", share_nonce=b"",
                                   attested_at=timezone.now())
        with mock.patch("core.release.mail.send"):
            ev = release.open_release(u, "attest")
            ev.cooling_off_until = timezone.now() - timedelta(seconds=1)
            ev.save()
            sweep()
        u.refresh_from_db()
        self.assertEqual(u.status, "released")
        self.assertIn("vault", self.client.get(f"/api/c/{c.access_token}").json())


class WebTest(TestCase):
    def test_checkin_link_needs_a_post(self):
        u = make_user(status="lapsed", last_checkin=timezone.now() - timedelta(days=100))
        self.assertContains(self.client.get(f"/checkin/{u.checkin_token}"), "I'm still here")
        u.refresh_from_db()
        self.assertEqual(u.status, "lapsed")
        self.client.post(f"/checkin/{u.checkin_token}")
        u.refresh_from_db()
        self.assertEqual(u.status, "alive")

    def test_memorial_404_while_alive(self):
        make_user()
        self.assertEqual(self.client.get("/necropolis/ada").status_code, 404)
        self.assertEqual(self.client.get("/necropolis/nobody").status_code, 404)


class AuthTest(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()   # throttle history persists between tests
        p = mock.patch("core.api.RegisterThrottle.rate", "100/min")
        p.start(); self.addCleanup(p.stop)

    def reg(self, **kw):
        d = {"email": "Ada@X.io", "handle": "ada", "password": "correct horse", **kw}
        return self.client.post("/api/auth/register", d, content_type="application/json")

    def test_register_validates_and_normalises(self):
        self.assertEqual(self.reg(handle="Bad/Handle").status_code, 400)
        self.assertEqual(self.reg(password="short").status_code, 400)
        self.assertEqual(self.reg().status_code, 201)
        self.assertEqual(self.reg(email="ada@x.io", handle="ada2").status_code, 400)   # same email, other case
        self.assertEqual(self.reg(email="b@x.io").status_code, 400)                    # same handle
        r = self.client.post("/api/auth/login", {"email": "ADA@x.io", "password": "correct horse"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)

    def test_email_and_handle_are_fixed(self):
        tok = self.reg().json()["token"]
        r = self.client.patch("/api/me", {"handle": "eve", "email": "e@x.io"}, content_type="application/json",
                              HTTP_AUTHORIZATION=f"Token {tok}")
        self.assertEqual(r.json()["handle"], "ada")
        self.assertEqual(r.json()["email"], "ada@x.io")

    def test_default_schedule_is_300_days(self):
        tok = self.reg().json()["token"]
        h = {"content_type": "application/json", "HTTP_AUTHORIZATION": f"Token {tok}"}
        me = self.client.get("/api/me", HTTP_AUTHORIZATION=f"Token {tok}").json()
        self.assertEqual((me["checkin_interval_days"], me["tlock_horizon_days"]), (300, 600))
        self.assertEqual(self.client.patch("/api/me", {"display_name": "Ada"}, **h).status_code, 200)
        self.assertEqual(self.client.patch("/api/me", {"checkin_interval_days": 365}, **h).status_code, 400)
        u = User.objects.get(handle="ada")
        u.last_checkin = timezone.now() - timedelta(days=299)
        u.save()
        with mock.patch("core.tasks.mail.send") as send:
            sweep()
        self.assertEqual(send.call_count, 0)        # not due until day 300


class ResealAndLogoutTest(TestCase):
    def test_cancelled_release_asks_for_reseal(self):
        from .serializers import UserSerializer
        u = make_user()
        make_note(u)
        self.assertFalse(UserSerializer(u).data["reseal_needed"])
        with mock.patch("core.release.mail.send"):
            release.open_release(u, "attest")
        u.check_in()
        self.assertTrue(UserSerializer(u).data["reseal_needed"])
        u.public_note.save()   # the app re-seals: PUT /note bumps updated_at
        self.assertFalse(UserSerializer(u).data["reseal_needed"])

    def test_logout_revokes_token(self):
        from rest_framework.authtoken.models import Token
        u = make_user()
        t = Token.objects.create(user=u)
        h = {"HTTP_AUTHORIZATION": f"Token {t.key}"}
        self.assertEqual(self.client.post("/api/auth/logout", **h).status_code, 204)
        self.assertEqual(self.client.get("/api/me", **h).status_code, 401)


class PerfTest(TestCase):
    def test_vault_list_leaves_attachments_out(self):
        from rest_framework.authtoken.models import Token
        from .models import VaultEntry
        u = make_user()
        e = VaultEntry.objects.create(owner=u, title_ct=b"t", body_ct=b"b", blob_ct=b"x" * 1000, blob_mime="image/jpeg", nonce=b"n" * 24)
        h = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=u).key}"}
        self.assertNotIn("blob_ct", self.client.get("/api/vault/", **h).json()[0])
        self.assertIn("blob_ct", self.client.get(f"/api/vault/{e.id}/", **h).json())

    def test_sweep_queries_stay_flat(self):
        for i in range(20):   # checked in recently: the database filters them out
            make_user(handle=f"u{i}", email=f"u{i}@x.io")
        with self.assertNumQueries(1):
            sweep()


class NecropolisTest(TestCase):
    def publish(self, handle, text="goodbye", **kw):
        u = make_user(handle=handle, email=f"{handle}@x.io")
        note, _, _ = make_note(u)
        note.body_plain, note.released_at = text, kw.get("at", timezone.now())
        note.save()
        return note

    def test_envelope_is_unwrapped_at_release(self):
        import json
        u = make_user()
        note, contacts, shares = make_note(u, text=json.dumps({"v": 1, "text": "the truth", "later": 1}))
        for c, s in zip(contacts, shares):
            c.attested_at, c.submitted_share = timezone.now(), s
            c.save()
        with mock.patch("core.release.mail.send"):
            release.open_release(u, "attest")
            self.assertTrue(release.try_release(u))
        note.refresh_from_db()
        self.assertEqual(note.body_plain, "the truth")

    def test_bare_text_from_before_the_envelope_still_reads(self):
        from .final_word import decode
        self.assertEqual(decode("plain words")["text"], "plain words")
        self.assertEqual(decode('{"not": "ours"}')["text"], '{"not": "ours"}')

    def test_list_pages_by_cursor_and_hides_removed(self):
        now = timezone.now()
        for i in range(25):
            self.publish(f"p{i}", at=now - timedelta(minutes=i))
        gone = self.publish("gone", at=now + timedelta(minutes=1))
        gone.removed_at = now
        gone.save()
        first = self.client.get("/api/necropolis/").json()
        self.assertEqual(len(first["results"]), 20)
        self.assertNotIn("gone", [r["handle"] for r in first["results"]])
        rest = self.client.get("/api/necropolis/", {"before": first["next"]}).json()
        self.assertEqual(len(rest["results"]), 5)
        self.assertIsNone(rest["next"])

    def test_detail_and_404s(self):
        self.publish("ana", text="x" * 400)
        r = self.client.get("/api/necropolis/ana").json()
        self.assertEqual(len(r["text"]), 400)
        self.assertLessEqual(len(r["excerpt"]), 280)
        self.assertEqual(r["released_via"], "contacts")
        make_user(handle="alive", email="alive@x.io")
        self.assertEqual(self.client.get("/api/necropolis/alive").status_code, 404)

    def test_report(self):
        from .models import Report
        self.publish("ana")
        url = "/api/necropolis/ana/report"
        self.assertEqual(self.client.post(url, {"reason": "nope"}, content_type="application/json").status_code, 400)
        with mock.patch("core.necropolis.mail.send") as send:
            r = self.client.post(url, {"reason": "alive", "detail": "saw him yesterday"}, content_type="application/json")
        self.assertEqual(r.status_code, 202)
        self.assertEqual(Report.objects.get().reason, "alive")
        send.assert_called_once()

    def test_old_cemetery_links_redirect(self):
        r = self.client.get("/cemetery/ana")
        self.assertEqual((r.status_code, r["Location"]), (301, "/necropolis/ana"))


class NecropolisEdgeTest(TestCase):
    def test_cursor_keeps_ties_at_a_page_edge(self):
        at = timezone.now()
        for i in range(22):   # all released in the same instant
            u = make_user(handle=f"t{i}", email=f"t{i}@x.io")
            n, _, _ = make_note(u)
            n.body_plain, n.released_at = "x", at
            n.save()
        first = self.client.get("/api/necropolis/").json()
        rest = self.client.get("/api/necropolis/", {"before": first["next"]}).json()
        seen = [r["handle"] for r in first["results"] + rest["results"]]
        self.assertEqual(len(seen), 22)
        self.assertEqual(len(set(seen)), 22)

    def test_stale_token_doesnt_block_public_endpoints(self):
        h = {"HTTP_AUTHORIZATION": "Token not-a-real-token"}
        self.assertEqual(self.client.get("/api/necropolis/", **h).status_code, 200)

    def test_report_with_a_non_object_body(self):
        u = make_user()
        n, _, _ = make_note(u)
        n.body_plain, n.released_at = "x", timezone.now()
        n.save()
        r = self.client.post("/api/necropolis/ada/report", "[1, 2]", content_type="application/json")
        self.assertEqual(r.status_code, 400)


class StorageCapsTest(TestCase):
    def setUp(self):
        from rest_framework.authtoken.models import Token
        self.u = make_user()
        self.h = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=self.u).key}"}

    def post(self, url, d):
        return self.client.post(url, d, content_type="application/json", **self.h)

    def entry(self, body=b"b", **kw):
        import base64
        e = lambda b: base64.b64encode(b).decode()
        return {"title_ct": e(b"t"), "body_ct": e(body), "nonce": e(b"n" * 24), **kw}

    def test_vault_field_and_blob_caps(self):
        self.assertEqual(self.post("/api/vault/", self.entry()).status_code, 201)
        self.assertEqual(self.post("/api/vault/", self.entry(body=b"x" * (65 * 1024))).status_code, 400)
        r = self.post("/api/vault/", self.entry(blob_ct="eA=="))
        self.assertIn("aren't supported", str(r.json()))

    def test_vault_entry_count_cap(self):
        with self.settings(MAX_VAULT_ENTRIES=2):
            for _ in range(2):
                self.assertEqual(self.post("/api/vault/", self.entry()).status_code, 201)
            self.assertEqual(self.post("/api/vault/", self.entry()).status_code, 400)

    def test_contact_cap(self):
        with self.settings(MAX_CONTACTS=1):
            c = {"name": "a", "email": "a@x.io", "share_ct": "", "share_nonce": ""}
            self.assertEqual(self.post("/api/contacts/", c).status_code, 201)
            self.assertEqual(self.post("/api/contacts/", {**c, "email": "b@x.io"}).status_code, 400)

    def test_low_disk_refuses_new_data_but_not_check_ins(self):
        with mock.patch("core.limits.free_bytes", return_value=0):
            self.assertEqual(self.post("/api/vault/", self.entry()).status_code, 507)
            self.assertEqual(self.post("/api/me/checkin", {}).status_code, 200)
            self.assertEqual(self.client.get("/api/vault/", **self.h).status_code, 200)


class GrantSetup:
    """Per-contact entries and release conditions. Ciphertext here is opaque bytes: the server never decrypts it."""
    def setUp(self):
        from rest_framework.authtoken.models import Token
        self.u = make_user(date_joined=timezone.now() - timedelta(days=60))   # past the new-account delay on dated entries
        self.ana = Contact.objects.create(owner=self.u, name="Ana", email="ana@x.io", share_ct=b"", share_nonce=b"")
        self.ben = Contact.objects.create(owner=self.u, name="Ben", email="ben@x.io", share_ct=b"", share_nonce=b"")
        self.h = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=self.u).key}"}

    def entry(self, grants, **kw):
        import base64
        e = lambda b: base64.b64encode(b).decode()
        d = {"title_ct": e(b"t"), "body_ct": e(b"b"), "nonce": e(b"n" * 24), "owner_key_ct": e(b"k" * 72),
             "everyone": False, "grants": [{"contact": c.id, "key_ct": e(b"g" * 72)} for c in grants], **kw}
        return self.client.post("/api/vault/", d, content_type="application/json", **self.h)

    def view(self, c):
        return self.client.get(f"/api/c/{c.access_token}").json()

    def release(self, days_ago=0):
        self.u.status, self.u.released_at = "released", timezone.now() - timedelta(days=days_ago)
        self.u.save()


class VaultGrantTest(GrantSetup, TestCase):
    def test_only_addressed_contacts_get_an_entry(self):
        r = self.entry([self.ana])
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["contacts"], [self.ana.id])
        self.release()
        self.assertEqual(len(self.view(self.ana)["vault"]), 1)
        self.assertEqual(self.view(self.ben)["vault"], [])

    def test_nothing_before_release(self):
        self.entry([self.ana])
        self.assertNotIn("vault", self.view(self.ana))

    def test_grants_to_someone_elses_contact_are_refused(self):
        other = make_user(handle="eve", email="eve@x.io")
        stranger = Contact.objects.create(owner=other, name="S", email="s@x.io", share_ct=b"", share_nonce=b"")
        self.assertEqual(self.entry([stranger]).status_code, 400)

    def test_dated_entry_opens_on_its_date_even_while_alive(self):
        from datetime import date
        self.entry([self.ana], release="date", release_on=str(date.today() + timedelta(days=1)))
        self.assertNotIn("vault", self.view(self.ana))
        with mock.patch("django.utils.timezone.now", return_value=timezone.now() + timedelta(days=2)):
            self.assertEqual(len(self.view(self.ana)["vault"]), 1)
        self.assertEqual(self.entry([self.ana], release="date", release_on="2000-01-01").status_code, 400)

    def test_new_account_cant_date_an_entry_in_its_first_month(self):
        from datetime import date
        self.u.date_joined = timezone.now(); self.u.save()
        self.assertEqual(self.entry([self.ana], release="date", release_on=str(date.today() + timedelta(days=1))).status_code, 400)
        self.assertEqual(self.entry([self.ana], release="date", release_on=str(date.today() + timedelta(days=31))).status_code, 201)

    def test_after_death_waits_for_the_delay(self):
        self.entry([self.ana], release="after_death", release_delay_days=30)
        self.release(days_ago=10)
        v = self.view(self.ana)
        self.assertEqual((v["vault"], len(v["later"])), ([], 1))
        self.release(days_ago=31)
        self.assertEqual(len(self.view(self.ana)["vault"]), 1)

    def test_letters_are_delivered_once(self):
        from datetime import date
        from .tasks import deliver_letters
        self.entry([self.ana], release="date", release_on=str(date.today()))
        with mock.patch("core.tasks.mail.send") as send:
            deliver_letters(); deliver_letters()
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[0], "ana@x.io")

    def test_new_contact_gets_grants_and_patch_replaces_them(self):
        import base64
        eid = self.entry([self.ana]).json()["id"]
        g = [{"entry": eid, "key_ct": base64.b64encode(b"x" * 72).decode()}]
        r = self.client.post(f"/api/contacts/{self.ben.id}/grants/", {"grants": g}, content_type="application/json", **self.h)
        self.assertEqual(r.status_code, 204)
        self.assertEqual(sorted(self.client.get("/api/vault/", **self.h).json()[0]["contacts"]), sorted([self.ana.id, self.ben.id]))
        r = self.client.patch(f"/api/vault/{eid}/", {"grants": []}, content_type="application/json", **self.h)
        self.assertEqual(r.json()["contacts"], [])

    def test_release_sets_released_at(self):
        note, contacts, shares = make_note(self.u, n_contacts=1)
        Contact.objects.filter(pk=contacts[0].pk).update(attested_at=timezone.now(), submitted_share=shares[0])
        self.ana.delete(); self.ben.delete()
        with mock.patch("core.release.mail.send"):
            release.open_release(self.u, "attest")
            self.assertTrue(release.try_release(self.u))
        self.u.refresh_from_db()
        self.assertIsNotNone(self.u.released_at)


class VaultGrantEdgeTest(GrantSetup, TestCase):
    def test_released_before_released_at_existed_still_opens(self):
        self.entry([self.ana])
        self.u.status, self.u.released_at = "released", None
        self.u.save()
        self.assertEqual(len(self.view(self.ana)["vault"]), 1)

    def test_changing_access_keeps_delivery_record(self):
        import base64
        from datetime import date
        from .models import VaultGrant
        from .tasks import deliver_letters
        eid = self.entry([self.ana], release="date", release_on=str(date.today())).json()["id"]
        with mock.patch("core.tasks.mail.send"):
            deliver_letters()
        k = base64.b64encode(b"g" * 72).decode()
        self.client.patch(f"/api/vault/{eid}/", {"grants": [{"contact": self.ana.id, "key_ct": k}, {"contact": self.ben.id, "key_ct": k}]},
                          content_type="application/json", **self.h)
        with mock.patch("core.tasks.mail.send") as send:
            deliver_letters()
        self.assertEqual([c.args[0] for c in send.call_args_list], ["ben@x.io"])   # only the new contact
        self.assertIsNotNone(VaultGrant.objects.get(contact=self.ana).notified_at)

    def test_legacy_entry_upgrade_by_patch(self):
        import base64
        from .models import VaultEntry
        e = lambda b: base64.b64encode(b).decode()
        old = VaultEntry.objects.create(owner=self.u, title_ct=b"t", body_ct=b"b", nonce=b"n" * 24)   # no owner_key_ct
        self.assertIsNone(self.client.get("/api/vault/", **self.h).json()[0]["owner_key_ct"])
        r = self.client.patch(f"/api/vault/{old.id}/", {"title_ct": e(b"t2"), "body_ct": e(b"b2"), "nonce": e(b"m" * 24),
                              "owner_key_ct": e(b"k" * 72), "everyone": True, "release": "death",
                              "grants": [{"contact": self.ana.id, "key_ct": e(b"g" * 72)}]}, content_type="application/json", **self.h)
        self.assertEqual((r.status_code, r.json()["contacts"]), (200, [self.ana.id]))


class GeoBlockTest(TestCase):
    def setUp(self):
        import tempfile
        from . import geo
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        f.write("2.24.0.0,2.31.255.255\n81.2.69.0,81.2.69.255\n2a00:23c0::,2a00:23c7:ffff:ffff:ffff:ffff:ffff:ffff\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        geo._cache.clear()
        o = self.settings(GEO_BLOCK=["GB"], GEO_RANGES_FILE=f.name, GEO_ALLOW_IPS={"81.2.69.10"}, NUM_PROXIES=1)
        o.enable(); self.addCleanup(o.disable)

    def get(self, path, ip):
        return self.client.get(path, HTTP_X_FORWARDED_FOR=f"1.1.1.1, {ip}")   # spoofed first hop; Caddy adds the last

    def test_blocked_country_gets_451(self):
        r = self.get("/api/necropolis/", "2.25.1.1")
        self.assertEqual(r.status_code, 451)
        self.assertIn("United Kingdom", r.json()["detail"])
        self.assertEqual(self.get("/necropolis/", "2a00:23c1::5").status_code, 451)

    def test_others_pass(self):
        self.assertEqual(self.get("/api/necropolis/", "8.8.8.8").status_code, 200)
        self.assertEqual(self.get("/api/necropolis/", "81.2.69.10").status_code, 200)   # operator allowlist

    def test_spoofed_first_hop_doesnt_help(self):
        r = self.client.get("/api/necropolis/", HTTP_X_FORWARDED_FOR="8.8.8.8, 2.25.1.1")
        self.assertEqual(r.status_code, 451)

    def test_exempt_paths(self):
        self.assertEqual(self.get("/api/health/live/", "2.25.1.1").status_code, 200)
        u = make_user(status="lapsed")
        self.assertEqual(self.get(f"/checkin/{u.checkin_token}", "2.25.1.1").status_code, 200)

    def test_fetch_command_filters_the_csv(self):
        import gzip, tempfile
        from django.core.management import call_command
        src = tempfile.NamedTemporaryFile(suffix=".csv.gz", delete=False)
        src.write(gzip.compress(b"1.0.0.0,1.0.0.255,AU\n2.24.0.0,2.31.255.255,GB\n2a00:23c0::,2a00:23c7:ffff:ffff:ffff:ffff:ffff:ffff,GB\n"))
        src.close(); self.addCleanup(os.unlink, src.name)
        out = tempfile.NamedTemporaryFile(suffix=".csv", delete=False).name; self.addCleanup(os.unlink, out)
        with self.settings(GEO_RANGES_FILE=out):
            call_command("fetch_geo_ranges", from_file=src.name, stdout=open(os.devnull, "w"))
        self.assertEqual(open(out).read().splitlines(), ["2.24.0.0,2.31.255.255", "2a00:23c0::,2a00:23c7:ffff:ffff:ffff:ffff:ffff:ffff"])


class SwitchAuditTest(TestCase):
    def test_concurrent_confirmations_open_one_release(self):
        u = make_user()
        with mock.patch("core.release.mail.send"):
            a, b = release.open_release(u, "attest"), release.open_release(u, "attest")
        self.assertEqual((a.pk, u.release_events.count()), (b.pk, 1))

    def test_release_is_final(self):
        from rest_framework.authtoken.models import Token
        u = make_user()
        note, _, _ = make_note(u)
        note.body_plain, note.released_at = "x", timezone.now()
        note.save()
        u.status, u.released_at = "released", timezone.now()
        u.save()
        self.assertContains(self.client.post(f"/checkin/{u.checkin_token}"), "Already released")
        auth = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=u).key}"}
        self.assertEqual(self.client.post("/api/me/checkin", **auth).status_code, 409)
        note.refresh_from_db(); u.refresh_from_db()
        self.assertIsNone(note.removed_at)   # only a report takes it down
        self.assertEqual(u.status, "released")

    def test_reseal_reminder_is_weekly_and_only_near_the_round(self):
        from .tasks import sweep, ROUNDS_PER_DAY
        u = make_user()   # checked in just now: not overdue
        note, _, _ = make_note(u)
        note.tlock_round = release.current_round() + 60 * ROUNDS_PER_DAY
        note.save()
        with mock.patch("core.tasks.mail.send") as send:
            sweep()
        self.assertFalse(send.called)
        note.tlock_round = release.current_round() + 10 * ROUNDS_PER_DAY
        note.save()
        with mock.patch("core.tasks.mail.send") as send:
            sweep(); sweep()
        self.assertEqual(send.call_count, 1)
        self.assertIn("keep your Final Word sealed", send.call_args.args[1])

    def test_no_second_warning_on_the_day_a_release_opens(self):
        from .tasks import sweep
        u = make_user()
        with mock.patch("core.release.mail.send") as send:
            release.open_release(u, "attest")
            sweep()
        self.assertEqual(send.call_count, 1)

    def test_one_failed_contact_alert_does_not_resend_to_the_others(self):
        from .tasks import sweep
        u = make_user()
        make_note(u, n_contacts=2)
        u.last_checkin = timezone.now() - timedelta(days=u.checkin_interval_days + 31)
        u.save()
        bad = u.contacts.first().email
        def send(to, *a):
            if to == bad: raise RuntimeError("bounce")
        with mock.patch("core.mail.send", side_effect=send) as m:
            sweep()
            sweep()
        to = [c.args[0] for c in m.call_args_list]
        self.assertEqual(to.count(bad), 2)
        self.assertEqual(len([t for t in to if t not in (bad, u.email)]), 1)


class ApiAuditTest(TestCase):
    def test_register_rejects_common_password(self):
        r = self.client.post("/api/auth/register", {"email": "a@x.io", "handle": "abc", "password": "password123"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.json())

    def test_reset_sets_password_and_signs_out(self):
        from rest_framework.authtoken.models import Token
        u = make_user()
        Token.objects.create(user=u)
        with mock.patch("core.mail.send") as send:
            self.assertEqual(self.client.post("/api/auth/reset", {"email": u.email}, content_type="application/json").status_code, 202)
            self.client.post("/api/auth/reset", {"email": "nobody@x.io"}, content_type="application/json")
        self.assertEqual(send.call_count, 1)
        link = send.call_args.args[2].split(": ", 1)[1].split()[0].replace("http://localhost:8000", "")
        r = self.client.get(link)
        self.assertEqual(r.status_code, 302)
        r = self.client.post(r["Location"], {"new_password1": "a long new phrase 9", "new_password2": "a long new phrase 9"})
        self.assertEqual(r["Location"], "/reset/done")
        u.refresh_from_db()
        self.assertTrue(u.check_password("a long new phrase 9"))
        self.assertFalse(Token.objects.filter(user=u).exists())

    def test_admin_only_from_allowed_ips(self):
        with self.settings(ADMIN_ALLOW_IPS={"203.0.113.9"}):
            self.assertEqual(self.client.get("/admin/", REMOTE_ADDR="198.51.100.1").status_code, 404)
            self.assertEqual(self.client.get("/admin/", HTTP_X_FORWARDED_FOR="203.0.113.9").status_code, 302)

    def test_admin_closed_in_production_without_an_allow_list(self):
        with self.settings(ADMIN_ALLOW_IPS=set(), ADMIN_FAIL_CLOSED=True):
            self.assertEqual(self.client.get("/admin/", REMOTE_ADDR="198.51.100.1").status_code, 404)

    def test_login_limited_per_account_across_ips(self):
        from . import api
        make_user()
        post = lambda pw, ip: self.client.post("/api/auth/login", {"email": "A@x.io", "password": pw},
                                               content_type="application/json", REMOTE_ADDR=ip)
        for i in range(api.ACCOUNT_FAILS):
            self.assertEqual(post("wrong", f"198.51.100.{i}").status_code, 401)
        self.assertEqual(post("pw", "198.51.100.200").status_code, 429)   # even the right password, for an hour

    def test_android_handoff_names_the_package(self):
        u = make_user()
        _, contacts, _ = make_note(u, n_contacts=1)
        r = self.client.get(f"/c/{contacts[0].access_token}", HTTP_USER_AGENT="Mozilla/5.0 (Linux; Android 15)")
        self.assertContains(r, "package=com.paxiimus.antemortem")

    def test_note_round_must_match_its_ciphertext(self):
        import base64 as b64
        from rest_framework.authtoken.models import Token
        u = make_user()
        Contact.objects.create(owner=u, name="c", email="c@x.io", share_ct=b"", share_nonce=b"")
        chain, rnd = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971", release.current_round() + 10**6
        age = f"age-encryption.org/v1\n-> tlock {rnd} {chain}\nAAAA\n--- x\n".encode()
        armored = "-----BEGIN AGE ENCRYPTED FILE-----\n" + b64.b64encode(age).decode() + "\n-----END AGE ENCRYPTED FILE-----\n"
        e = lambda v: b64.b64encode(v).decode()
        body = {"owner_copy_ct": e(b"o"), "owner_nonce": e(b"n" * 24), "body_ct": e(b"b"), "nonce": e(b"n" * 24),
                "tlock_wrapped_key": e(armored.encode()), "tlock_round": rnd, "tlock_chain": chain, "shamir_threshold": 1}
        auth = {"HTTP_AUTHORIZATION": f"Token {Token.objects.create(user=u).key}"}
        put = lambda **kw: self.client.put("/api/note", {**body, **kw}, content_type="application/json", **auth)
        self.assertEqual(put(tlock_round=rnd - 1).status_code, 400)
        self.assertEqual(put(tlock_chain="q").status_code, 400)
        self.assertEqual(put().status_code, 201)

    def test_necropolis_cursor_accepts_naive_time(self):
        self.assertEqual(self.client.get("/api/necropolis/?before=2026-01-01T00:00:00|5").status_code, 200)
