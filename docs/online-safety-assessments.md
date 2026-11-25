# Ante Mortem: Online Safety Act assessments

**Draft for review. Not legal advice.**

| | |
|---|---|
| Provider | Rodella UK LTD (company no. [NUMBER]) |
| Service | Ante Mortem: mobile app (iOS, Android), api.antemortem.fyi, antemortem.fyi |
| Assessor | [NAME], director |
| Named person accountable for online safety | [NAME], director |
| Assessment date | [DATE] |
| Next review | 12 months from the assessment date, or before any significant change (in-app condolences, browsing by place, search) |

Method: Ofcom's four steps: identify the risks, assess likelihood and impact, decide measures, then record, report and review. Ofcom says a new service must complete its first assessment within three months of launch.

---

## 1. The service and its user-to-user features

Ante Mortem is a dead man's switch for adults (18+ under the terms of use). Users write a "Final Word" and keep a private vault. Both are end-to-end encrypted on the user's phone, so the provider can't read them before release. Users check in periodically. If they stop and every trusted contact confirms their death (followed by a 14-day cooling-off), or a time lock expires, the Final Word is released into the Necropolis.

These features make it a user-to-user service:

| Feature | Who sees it | Notes |
|---|---|---|
| Released Final Word in the Necropolis: in the app (a tab, and a public screen reachable signed out) and on the web (`/necropolis/<handle>`) | Anyone | Text only. Listed newest first, 20 at a time. No search, no ranking, no filters. Each one says how it was released and that Ante Mortem doesn't verify the author or the death. |
| Condolences on a web Final Word page | Anyone on the web | Text only, 2,000 characters, signed-in authors. Not yet usable (no web sign-in), not shown in the app. Reassess when enabled. |
| Contact pages (`/c/<token>`) | The one named contact | Private, one-to-one. Shows the owner's name and status, and the vault after release. |
| Private vault | The owner, then their contacts after release | End-to-end encrypted. Never public. |

**Not present:** direct messaging between users, search, recommendations, ranking, feeds based on behaviour, likes, comments in the app, groups, images, video, audio, livestreaming, anonymous posting, or links that users can click (Final Words are plain text). The Necropolis list is chronological browsing, the only form of discovery.

**Risk factors from Ofcom's risk profiles:**
- Content is posted publicly, and the in-app Necropolis puts it in front of people who didn't go looking for that person.
- Content can't be moderated before release, because it's encrypted until then. That's deliberate.
- The author is usually dead when the content appears, so the deterrent of accountability is gone. This is unusual, and it drives the higher-rated risks below. The product is pitched as "have the final word", which invites confessions and settled scores.
- The scale is small, with text only and no algorithmic amplification.

---

## 2. Illegal content risk assessment

Ratings are negligible, low, medium or high, after existing controls.

| Kind of priority illegal content | Rating | Reasoning |
|---|---|---|
| **Terrorism** | **Medium** | A dead man's switch can publish a statement or manifesto after an attack, and Ante Mortem can't inspect it beforehand. Rare but high-impact, and the risk most specific to the product. |
| **Encouraging or assisting suicide or serious self-harm** | **Medium** | The product is about death. A Final Word could be a suicide note, and its publication could encourage others. Impact: severe. |
| **Harassment, stalking, threats and abuse** | **Medium** | Final Words naming living people are a foreseeable use, encouraged by the "final word" framing, because the author can't be held to account. |
| Hate | Low | Possible in a Final Word, but there's no ranking or search; it scrolls away as newer ones arrive. |
| Controlling or coercive behaviour | Low | One-to-one contact flows exist, but there's no messaging between users. |
| CSEA, grooming, CSAM (images or URLs) | Negligible to low | Text only, adults only, no contact between users, no images, no links rendered. |
| Intimate image abuse, extreme pornography, cyberflashing | Negligible | No images or media of any kind. |
| Sexual exploitation of adults, human trafficking, unlawful immigration | Negligible | No marketplace or messaging. |
| Fraud and financial services, proceeds of crime | Low | A Final Word could carry a scam, but it's one-off, posthumous and unranked. |
| Drugs and psychoactive substances; firearms, knives and other weapons | Low | No marketplace and no contact between users. |
| Foreign interference | Negligible | No reach or amplification. |
| Animal cruelty | Negligible | Text only. |

Non-priority illegal content: **defamation** isn't a criminal offence, so it falls outside the Act. It's still a civil risk for the publisher (Rodella) when a Final Word names living people, handled under the terms of use and the takedown process. Also watch for confessions that identify victims of sexual offences (lifelong anonymity) or prejudice active proceedings: take those down on sight.

**Overall: not a low-risk service.** Three kinds are rated medium, which probably makes it a small multi-risk service under Ofcom's Codes. Check the Codes table for the extra measures that brings. They're mostly written down: internal content policies, moderation resources, and guidance for whoever moderates.

---

## 3. Measures

### In place
- **Accountable person:** named above. Reports, decisions and this record are reported to them.
- **Terms of use** forbid illegal content and say published Final Words may be removed. They link to the complaints procedure (`/terms.html`).
- **Reporting:**
  - In the app, every Final Word has **Report**, with reasons (illegal content; threats or harassment; suicide or self-harm; this person isn't dead; something else) and an optional note. No account needed. Each report is stored (admin: Reports) and emailed to the operator.
  - On the web, every page has a "Report this page" link (email).
- **Report log:** each Report record holds the reason, detail and time; the moderator records the outcome and resolution date on it. That's the log section 5 asks for.
- **Content moderation (takedown):** Django admin "Take down memorial page" removes a Final Word from the Necropolis (app and web); its web page then says it was removed after a report. The note is kept so the decision can be reviewed. "Hide condolence" does the same for condolences. Illegal content is taken down as soon as we know about it.
- **User controls:** **Hide** removes a Final Word from the Necropolis on that phone (it isn't a report).
- **Context on every Final Word:** how it was released (all contacts confirmed, or the time lock), and "Ante Mortem doesn't verify who wrote this, or that they died".
- **Complaints procedure** is published on `/support.html`: acknowledge within 2 working days, decide within 7, appeals answered within 14 and reviewed by someone else where possible. It also points to Ofcom.
- **Account deletion and contact** information are published (`/delete-account.html`, `/support.html`).
- **No amplification features:** chronological list only; no search, ranking or recommendations.

### Considered and not adopted
- **Pre-publication review of released Final Words.** Not adopted. Moderation is reactive: report, then takedown. Releases are rare, the list isn't ranked, and the takedown action removes a Final Word as soon as it's reported. We accept the medium residual risk below and will reconsider it at each review, or if a report about terrorism or suicide content comes in.
- **Executor approval** (a contact the author names approves publication before the Final Word goes public). Not adopted at current scale. Revisit at 1 million users, or sooner if reports show the reactive approach isn't working.
- **Support signposting** (for example, Samaritans: 116 123) on the Final Word screen: optional, not yet done.

### Residual risk
Terrorism, suicide and harassment content stay **medium**: the first anyone knows of a Final Word is when it's published, and the measures limit how long it stays up. Every other kind is **low or negligible**.

---

## 4. Children's access assessment

**Stage 1: is it possible for children to access the service?** **Yes.** The terms require users to be 18+, but there's no age assurance, and the Necropolis is public in the app and on the web. Without highly effective age assurance, Ofcom expects you to assume children can access the service.

**Stage 2: is the child user condition met?** It's met if a significant number of children use the service, or it's likely to attract them.
- **Purpose and appeal:** end-of-life planning and posthumous publication, with no games, social features, feeds or content aimed at children.
- **Marketing:** aimed at adults; no youth channels.
- **App store age rating:** expected 17+ / Mature, because the app shows unfiltered user-generated content.
- **Evidence:** none yet. It's pre-launch. Check sign-up ages and support contacts after launch.

**Conclusion: the child user condition is not met.** The children's risk assessment and children's safety duties don't apply. Review annually, or sooner if there's evidence of children using the service or a feature that might attract them.

---

## 5. Records and review
- Keep this record, the measures taken, and the report log (admin: Reports, with outcomes) plus emailed reports from the web.
- Review at least every 12 months, when Ofcom updates its risk profiles, and **before** significant changes: in-app condolences, browsing the Necropolis by place, search, images or voice notes in public content.
- Ofcom's [record-keeping template](https://www.ofcom.org.uk/siteassets/online-safety/documents/illegal-content-duties-record-keeping-template2.odt) and [online toolkit](https://ofcom.org.uk/os-toolkit/task-list-page) can be used to check this draft.

Sources: [Ofcom: risk assessments](https://ofcom.org.uk/online-safety/information-for-industry/guide-for-services/risk-assessments) · [Ofcom: risk assessment guidance and risk profiles](https://www.ofcom.org.uk/siteassets/resources/documents/online-safety/information-for-industry/illegal-harms/risk-assessment-guidance-and-risk-profiles.pdf) · [Ofcom: codes of practice](https://www.ofcom.org.uk/online-safety/illegal-and-harmful-content/codes-of-practice)
