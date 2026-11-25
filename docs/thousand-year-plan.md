# Ante Mortem: the thousand-year plan

**Status:** parked. Start once there are users and people clearly want it.

**Trigger:** steady sign-ups and the first real Final Words in the Necropolis. Step 1 first, the rest as money and users justify it.

---

## The principle

No server runs for 1,000 years. Institutions that last have a simple mission, an endowment and a line of succession; cemeteries do it routinely. So the Necropolis should **not need running**.

| Part | Has to last | Depends on |
|---|---|---|
| **The switch** (check-ins, contacts, time locks) | Decades: only while its users are alive | Servers, app stores, drand |
| **The Necropolis** (released Final Words) | Centuries | Nothing but copies of plain text |

Once released, a Final Word is public text. Public text can be preserved by people who've never heard of Django.

---

## 1. The archive outlives the software

- **Plain formats.** Every released Final Word is also published as UTF-8 text, a static HTML page and a JSON record. No database needed to read it.
- **Tamper evidence.**
  - An append-only log where each entry includes the hash of the one before.
  - The latest hash signed with a published key.
  - The signature timestamped on Bitcoin through OpenTimestamps.
  - Result: anyone can prove a text existed on a date and hasn't changed. That's what "truth after death" rests on.
- **Many copies:**
  - a public git repository (its history is tamper-evident too);
  - the Internet Archive;
  - content-addressed storage (IPFS or Arweave), so the text can be found by its hash once domains are gone;
  - Software Heritage for the source code.
- **Physical copies.** Every few years, the whole corpus goes to archival film in the Arctic World Archive in Svalbard, rated for about 1,000 years (GitHub did this in 2020), or onto ceramic tablets in Memory of Mankind in the Hallstatt salt mine.
- **A spec, not just code.** The envelope format, the hash log and signature checking, written so a stranger could implement them from scratch.

## 2. The organisation outlives the founder

- **Out of Rodella** and into a body that exists for the purpose: a charity, a foundation, or a purpose trust.
  - England: private trusts are capped at 125 years; charities can be perpetual, if preserving the record qualifies as charitable.
  - Bermuda: allows non-charitable purpose trusts and, I believe, removed the perpetuity limit for most trusts in 2009. **Ask a Bermudian trust lawyer.**
- **Charter**, short and hard to amend:
  1. Publish Final Words.
  2. Never edit them.
  3. Take down illegal content.
  4. Keep the archive public and free.
  5. Keep the source open.
- **Succession:** trustees, how they're replaced, and a fallback custodian if the body fails (the Internet Archive or a national library).

## 3. The money outlives the founder

- **Costs are tiny.** A million Final Words at about 5 KB each is 5 GB. People are the cost: moderation, and keeping the switch running.
- **A perpetual-care fund:**
  - An optional one-off plot fee per user goes into an endowment.
  - Only the investment income gets spent.
  - It's the cemetery model, and it doubles as the monetisation path: no ads, no subscription.

## 4. Private data decays safely

- **Vaults are deleted** a few years after release. Contacts have had their chance, and weak passphrases eventually fall to faster computers. Only Final Words are permanent.
- **drand may not last.** The written rule if it ends: notes release through contacts only. Notes are re-sealed every few months, so the time lock was never the main route.
- **Quantum computers.**
  - Safe: XChaCha20 with 256-bit keys, and Shamir splitting.
  - Not safe: the tlock pairing. It only guards the months before a note is re-sealed, so this is a problem for decades from now, not centuries.
- **Legal exposure shrinks with age.** In England the dead can't be defamed, and UK GDPR doesn't cover the dead. A century on, everyone named in the archive is dead.

---

## Order of work

| # | Step | Effort | When |
|---|---|---|---|
| 1 | Nightly export: static HTML, text and JSON, with a signed, hash-chained log, pushed to a public git repository and the Internet Archive | About a day | First sign of traction |
| 2 | Spec and charter | A page or two each | With step 1 |
| 3 | Plot fee and endowment | Small build, then legal and finance setup | Once users want permanence |
| 4 | Foundation or purpose trust (Bermuda worth a look) | Lawyers | When the endowment is worth protecting |
| 5 | Svalbard film or Hallstatt tablets | A purchase | When the corpus is worth sending |

Not legal or financial advice. Check the trust and charity points with a lawyer in the jurisdiction you choose.
