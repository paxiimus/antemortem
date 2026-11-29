# Ante Mortem: Phase 2

**Status:** after launch. Phase 1 ships per-contact vault entries and timed entries.

**Phase 2:** paid media and storage in the vault, then the plot and endowment.

---

## 1. Paid media in the vault

**Scope:** photos, voice notes and video in **private vault entries only**. The public Necropolis stays text-only.

**Why vault-only**
- Public media would make Ante Mortem a file-hosting service in Ofcom's eyes. The CSAM risk rises sharply, and the measures (hash matching, moderators) cost money the project doesn't have.
- Private media released to chosen contacts is a much smaller change. **Redo the illegal-content risk assessment before shipping it** (`claude/online-safety-assessments.md`).

**How it works**
- **Encryption.** Files are encrypted on the phone in chunks under the entry's own key, the same per-entry key Phase 1 introduces. Contacts get media through the grants they already have, so there's no new crypto.
- **Storage.** Object storage (Cloudflare R2 or Hetzner Object Storage), not Postgres. The server signs uploads and downloads and counts bytes per user; the phone uploads straight to the store.
- **Caps.** `MAX_VAULT_BLOB_BYTES` is 0 today, which turns attachments off. Media gets its own per-user quota, enforced on the server when it signs an upload.
- **Cost.** R2 is about $0.015 per GB per month, with no charge for downloads. 10 GB for 25 years is about $45 of storage.

**Pricing**

| Option | Verdict |
|---|---|
| Subscription | **No.** It lapses when the card does, which is when it's needed. |
| **One-off, prepaid for N years** | **Yes.** For example, 10 GB held for 25 years from purchase or 10 years after release, whichever is later. Price it at storage cost plus margin. |
| Top-ups | One-off purchases that can be bought more than once (consumables in store terms) |

- **Free:** the Final Word, the text vault within today's caps, the switch, reading the Necropolis.
- **Paid:** media, more storage, and later premium timed letters if that proves wanted.
- **App stores:** storage unlocked in the app is a digital good, so it must use Apple and Google in-app purchase. Both take 15% under their small-business programmes; price it in.
- **Self-hosters** get everything under the AGPL.

**Work**
1. Object storage bucket, signed URLs, a per-user byte counter.
2. Chunked encryption in `packages/crypto` (libsodium's secretstream suits it).
3. App: attach from the camera roll or the mic; upload progress; playback after decryption.
4. In-app purchase: one product per storage tier; the server checks receipts.
5. Risk assessment update; App Store and Play listing update.

## 2. The plot and the endowment

**Scope:** an optional one-off "plot" purchase. It guarantees a permanent place in the Necropolis, adds vault space, and pays into a perpetual-care fund.

- **Fund.** Plot fees go into an endowment, and only the investment income is spent. This is how cemeteries pay for upkeep over centuries.
- **Legal home.** Starts inside Rodella, and moves to a foundation, charity or purpose trust when it's worth protecting. See `claude/thousand-year-plan.md` (Bermuda's purpose trusts are worth a lawyer's look).
- **Archive work.** The nightly hash-chained export, mirrors and physical copies from the thousand-year plan start alongside the first plot sales.

## Trigger

Start Phase 2 when either:
- people ask to attach photos or voice notes, or
- year-one numbers are on track (1,000 sealed Final Words with at least one contact; see `claude/go-to-market.md`).
