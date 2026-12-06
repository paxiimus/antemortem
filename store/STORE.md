# App Store and Google Play submission

Everything the two stores ask for, in the order to do it. Listing text below is within each store's character limits.

## 0. Before you submit anything

- **Fill in the company details.** Every page on `site/` names Rodella UK LTD as the operator, and has highlighted gaps for the place of registration, company number and registered office. UK company websites must show these. Then `make deploy-site`.
- **Backend and site live.** Reviewers use the production API. Check `https://api.antemortem.fyi/api/health/ready/`, and that `/privacy.html`, `/terms.html`, `/support.html` and `/delete-account.html` load on `https://antemortem.fyi`.
- **Release test.** The full release (missed check-ins, contacts confirm, cooling-off, publish) hasn't been run end to end on the drand testnet. Until it has, ship to **TestFlight and Play closed testing only**. Apple rejects apps presented as betas (guideline 2.2), so don't call the store version "pre-alpha": test it, then submit.
- **Developer accounts.** Both are Rodella UK LTD organisation accounts, so the company is the seller on both stores. Google's 12-tester, 14-day closed-testing rule is written for personal accounts created after 13 November 2023 ([Google](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en-GB)), so it shouldn't apply. If Play Console doesn't show it on your dashboard, you can go straight to production review.
- **UK obligations** (not legal advice):
  - **ICO fee.** Most organisations and sole traders that process personal data must pay the ICO data protection fee. Check [ico.org.uk/fee](https://ico.org.uk/for-organisations/data-protection-fee/).
  - **Online Safety Act.** The Necropolis (in the app and on the web) is a user-to-user service. That means a written illegal-content risk assessment, a reporting route (memorial pages now have a "Report this page" link) and a takedown process.
  - **Encryption export.** `app.json` declares `usesNonExemptEncryption: true`, because the app does its own encryption with libsodium. App Store Connect then asks export-compliance questions. Standard algorithms used to protect the user's own data usually qualify for the mass-market treatment, but read Apple's [encryption export guidance](https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations) and answer it yourself.

## 1. URLs

| Field | URL |
|---|---|
| Marketing / website | https://antemortem.fyi |
| Support | https://antemortem.fyi/support.html |
| Privacy policy | https://antemortem.fyi/privacy.html |
| Account deletion (Google Play) | https://antemortem.fyi/delete-account.html |

## 2. Listing

**Name:** Ante Mortem
**iOS subtitle:** Have the final word
**Play short description:** Your Final Word, encrypted on your phone and published only after you're gone.
**iOS promotional text:** Write what you could never say while alive. It stays encrypted on your phone, and is published only after you stop checking in and the people you trust confirm.
**iOS keywords:** dead man's switch,final word,last words,digital legacy,farewell,letter,encrypted,vault,memorial
**Category:** Productivity (secondary: Lifestyle)

**Description (both stores):**

> Ante Mortem is a dead man's switch for the things you'd only say once you're gone.
>
> Write your Final Word: what you'd only say once nobody can answer back, published when you die. Keep a private vault for the people you trust: passwords, where the will is kept, who gets the dog. Both are encrypted on your phone before they leave it. The server stores only ciphertext, so nobody can read them, including us.
>
> HOW IT WORKS
> • Check in with one tap, every 30 to 365 days. You choose.
> • Miss a check-in and you get reminders. Thirty days past due, your trusted contacts are asked whether anyone has heard from you.
> • Every contact must confirm. Then a 14-day cooling-off starts, and one tap from you cancels it.
> • Your Final Word enters the Necropolis, where anyone can read it.
> • Your vault entries go to the contacts you choose: when you die, on a date, or a set time after. A letter for your daughter's 18th birthday, a password for your brother only.
> • A time lock on the drand randomness network is the backstop: it opens your note even if your contacts never act.
>
> BUILT TO BE TRUSTED
> • Argon2id and XChaCha20-Poly1305, run on your phone.
> • The decryption key is split between your contacts. The server never holds a share.
> • Open source: read every line at github.com/paxiimus/antemortem.
> • No ads, no analytics, no tracking.
>
> GOOD TO KNOW
> • Your vault passphrase can't be recovered. Write it down somewhere safe.
> • A note isn't a will and has no legal effect.
> • The code hasn't been independently audited yet.

**Screenshots:** iPhone 6.9" (1320 × 2868) and 2 to 8 Android phone screenshots. Take them from a build with the demo data below: Home (the seal), Final Word, the Necropolis, Vault, Contacts, and Unlock for a new vault. Use fictional names only.
**Play graphics:** `store/play-icon-512.png` (hi-res icon) and `store/feature-graphic.png` (1024 × 500). Regenerate with `python3 scripts/make-store-art.py`.

## 3. Privacy answers

These answers err on the side of disclosing. Nothing is used for tracking or advertising, and nothing is shared beyond the processors in the privacy policy.

**Apple (App Privacy):** Data Linked to You, purpose **App Functionality** for each:
- Contact Info: Email Address, Name (display name, optional)
- Identifiers: User ID (account and handle)
- User Content: Other User Content (encrypted vault and note; the names and emails of contacts you add)

Not collected: location, health, financial, contacts (address book), browsing, search, usage data, diagnostics. **Tracking: No.**

**Google (Data safety):**
- Collected (not shared): Personal info: Email address (required), Name (optional), User IDs, Other info (your contacts' names and emails). App activity: Other actions (check-in times). Other user-generated content (encrypted vault and note).
- Encrypted in transit: Yes. Users can request deletion: Yes, in the app (Settings, Delete account) and at the deletion URL.
- Purpose for all: App functionality, account management.

## 4. Age rating

Answer the questionnaires honestly. The app deals with death and **shows user-generated content**: the Necropolis publishes released Final Words, unfiltered, in the app. Answer the user-generated content questions yes. Guideline 1.2 asks for a way to report content (Report on every Final Word), to hide it (Hide, per phone), a published contact address (`/support.html`) and timely action on reports (the takedown action in admin). Expect a 17+ / Mature rating: be ready to argue it down to 12+/Teen if you want, but don't count on it.

## 5. Demo account and review notes

Create this on **production** before submitting, with fictional data: two vault entries, a sealed note and two contacts (use addresses you control).

App Store Connect, review notes:

> Ante Mortem is a dead man's switch. Sign in with the demo account below, then enter the vault passphrase to unlock (it's separate from the password, and everything is decrypted on the device).
>
> Account email: [demo email]
> Account password: [password]
> Vault passphrase: [passphrase]
>
> The account has two vault entries, a sealed Final Word and two contacts. Nothing is published during review: release needs 90+ days without a check-in plus confirmation from every contact. "Still here" on Home is the check-in.
>
> The contact flow opens from a link emailed to contacts (https://api.antemortem.fyi/c/<token>). To see it: [contact link from the demo account]. Please don't press "I confirm they have died"; it starts a release for the demo account (which the account holder can still cancel).
>
> No sign-in with third-party services, no purchases, and no data collection beyond what's needed to run the switch. Account deletion: Settings, Delete account.

## 6. Building and submitting

iOS builds run on EAS, so no Mac is needed. Version and build numbers are managed by EAS (`appVersionSource: remote`, `autoIncrement`).

**Apple**
1. Enrol in the Apple Developer Program, then create the app in App Store Connect with bundle ID `com.paxiimus.antemortem`.
2. `make store-ios` builds and uploads to App Store Connect. It goes to TestFlight first; test there.
3. When the release test has passed, fill in the listing, privacy answers and review notes, and submit for review.

**Google**
1. Create the developer account and the app in Play Console. Complete the store listing, Data safety, content rating and the account deletion URL.
2. **The first upload is manual:** `cd app && eas build --platform android --profile production`, download the `.aab`, and upload it to **Closed testing** in Play Console.
3. Test with whoever you like on that track. With an organisation account there's no minimum tester count or waiting period.
4. After that, `make store-android` builds and submits to the closed-testing track. When the release test has passed, promote the release to production in Play Console.

**After the stores sign the app** (for links in emails to open the app):
- Set `IOS_APP_ID=<TeamID>.com.paxiimus.antemortem` and `ANDROID_CERT_FINGERPRINTS=<SHA-256 of the Play app signing key>` (Play Console, App integrity) in the server's `.env`, then `make restart-hard`.
- Check `https://api.antemortem.fyi/.well-known/apple-app-site-association` and `/.well-known/assetlinks.json`.
