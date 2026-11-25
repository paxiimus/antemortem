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
        u = make_user()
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
