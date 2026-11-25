# Ante Mortem: go-to-market and guerrilla plan

**Budget:** £0. **Time:** about 4 hours a week, in free time. **Goal for year one:** prove people want it: sealed Final Words, not downloads.

---

## 1. The one problem this plan has to solve

**The Necropolis is empty at launch, and it fills only as users die.** That could take years. So the thing people come for, reading other people's final words, doesn't exist yet. Plan for that, don't hide it.

- **What sells in year one is the act**, not the archive: *writing* the thing you'd only say once nobody can answer back.
- **What spreads is the seal**, not the text. People can share *that* they've had their say without saying what it is (see the seal card, section 6).
- **The archive becomes the engine later.** Every released Final Word is a shareable page, so growth compounds slowly.

Never fill the Necropolis with invented Final Words presented as real. Examples on the site are labelled fictional, and they stay that way. A fake record ruins "the truth after death" permanently.

## 2. Positioning

- **One line:** *Have the final word.*
- **What it is:** a dead man's switch for the truth. Write what you'd only say once nobody can answer back. It's encrypted on your phone, and published to the Necropolis when you're gone.
- **The story to tell everywhere:** the OJ trial. What if he'd had somewhere to tell the truth after death? Plus Scalzi's *The Interdependency*: the dead speaking to everyone who comes after.
- **Proof for sceptics:** open source, end-to-end encrypted, the server never holds a key, a drand time lock, Shamir split between contacts. And say plainly that it's unaudited, before anyone else does.

## 3. Who first, in order

| # | Audience | Why them | Where they are (free) |
|---|---|---|---|
| 1 | **Privacy and security techies** | Will actually check the crypto, trust it once they have, and amplify it. Your YouTube audience already overlaps. | Hacker News, Lobsters, r/privacy, r/selfhosted, Mastodon (infosec.exchange), Bluesky, the drand / League of Entropy community |
| 2 | **The death-positive movement** | Already talk openly about death. Want tools, not taboos. | Death Cafés (volunteer-run, worldwide), The Order of the Good Death community, r/death, end-of-life doulas, Dying Matters Week (UK, May) |
| 3 | **True crime and history fans** | The OJ hook, deathbed confessions, famous last words: endless content. | YouTube Shorts, TikTok, Instagram Reels, true-crime subreddits (read each sub's rules on self-promotion) |
| 4 | **Digital-legacy and estate planners** | The private vault solves a real problem for them: passwords, where the will is, who gets the dog. | Will-writing and estate-planning communities, personal finance forums, LinkedIn |

**Never market into** suicide, self-harm or grief-support spaces, or at recently bereaved people. It's wrong, it's exactly the risk in the Online Safety Act record, and it would be the story that sinks the app.

## 4. Launch sequence

### Before launch (now until the stores approve)
1. **Seal your own Final Word, for real.** You're the first user, and you can say so in every post.
2. **20 testers from your own network**, on TestFlight and Play closed testing. Fix what confuses them.
3. **Make the GitHub repo public** and make the README excellent: the threat model first, the crypto second. This is your landing page for audience 1.
4. **Record the build video:** "I built a dead man's switch for the truth". Your channel already does build videos.
5. **Pre-write every launch post** (section 7) so launch week is just posting.

### Launch week (spread it out, one big push a day)
| Day | Channel | Angle |
|---|---|---|
| Tue | **Show HN** (around 8am US Eastern) | "Show HN: Ante Mortem, a dead man's switch with a drand time lock and Shamir split between contacts". Technical, honest about it being unaudited. Stay in the comments all day. |
| Wed | **r/selfhosted** and **r/privacy** | Self-hosting guide in DEPLOY.md, and the threat model |
| Thu | **YouTube build video** and Shorts cut from it | The OJ story, then the build |
| Fri | **Lobsters** (needs an invite: ask someone), Mastodon, Bluesky, LinkedIn | Link to the HN discussion if it went well |
| Next week | **Product Hunt** | A different crowd. Ask testers to look, never ask for upvotes |

### Months 1–3: steady state
- **One piece of content a week** (section 5).
- **One community action a week:** a forum answer, a Death Café, a meetup talk.
- **Pitch one journalist a month** (section 7).
- **Submit to the lists:** awesome-selfhosted, awesome-privacy, the drand showcase. Free, permanent backlinks.

## 5. The content engine (an hour a week)

Short vertical video, posted to YouTube Shorts, TikTok and Reels. Every video ends with "What would you say if nobody could answer back?" and the app's name.

- **Famous last words.** One per video: the real story behind it. History is out of copyright, and it never runs out.
- **Deathbed confessions in history.** Real, documented cases.
- **"What would you say?"** Street interviews, or friends on camera: one question, no answers revealed. The answers people give *on* camera matter less than their faces.
- **Build log.** The crypto explained in 60 seconds: why the server can't read it, what a drand time lock is.
- **Necropolis stories, later.** Once real Final Words are released and public, read them out (respectfully; ask the family first where you can).

## 6. Guerrilla mechanics (free, built into the product)

These are small builds worth doing because they're how a £0 plan spreads:

1. **The seal card.** After sealing, the app offers a shareable image: *"I've had my say. Sealed 25 Nov 2026. Opens when I'm gone."* Plus a short hash of the sealed text, so it's provably that note and can't be swapped later. It reveals nothing and invites "what did you write?". **This is the main loop.**
2. **Preview cards for Final Words.** Every web Final Word page gets a generated image (name, first line, ember seal) so links look good on every platform.
3. **"Read the Necropolis" with no sign-up**, already built. Link straight to it.
4. **Translated store listings** (free to add): Spanish, Portuguese, Japanese first (section 8).

## 7. Free press and community

- **Pitch angle:** "A London developer built an app for deathbed confessions." The OJ story makes it a feature, not a product announcement.
- **Where:** tech desks (Wired UK, The Register, TechCrunch), death and culture writers, BBC Click, true-crime podcasts. Free journalist-request services (Qwoted, Featured) for anything about digital legacy or privacy.
- **Talks:** London tech and privacy meetups, Open Rights Group events, university philosophy and law societies. "Is a promise to the dead binding?" works for law students, and you have the LLB.
- **Death Cafés:** go to one, listen, and only mention the app if it fits. Hosting one is free (deathcafe.com), and you get the room.

## 8. Global: ride the calendar

Death has a festival in every culture. Each one is a free hook for content and a translated store listing.

| When | Where | Hook |
|---|---|---|
| Apr | China and the diaspora | **Qingming**, tomb-sweeping day |
| May | UK | **Dying Matters Awareness Week** |
| Aug | Japan | **Obon**. Japan already has a big *shūkatsu* (end-of-life planning) culture, with "ending notes" sold in shops. Ante Mortem is the digital version. **Strongest foreign market.** |
| Oct 31–Nov 2 | Mexico, Latin America, everywhere | **Halloween, Día de Muertos, All Souls**: the peak week for death content |
| Always | Bermuda | Home turf: small, word of mouth, local press (Royal Gazette, Bernews). Easy first headline. |
| Always | South Korea | **Living funerals**: people rehearsing their own funeral and writing farewell letters |

## 9. Measuring it (without breaking the no-tracking promise)

The app promises no analytics, so count on the server, in aggregate only:

| Metric | Why |
|---|---|
| Sign-ups per week | Reach |
| **Sealed Final Words with at least one contact** | **Activation. The number that matters.** |
| Check-ins at 90 days | Do people keep the switch alive? |
| Seal-card shares (count only) | Is the loop working? |
| Necropolis page views (server logs, no IPs kept) | Later: is the archive pulling people in? |

A small admin page with these five numbers is enough.

**Year-one targets:** 1,000 sealed Final Words with at least one contact. Hit that, and the thousand-year plan starts (`claude/thousand-year-plan.md`).

## 10. Rules

- **No fake Final Words, reviews, testimonials or sock-puppet posts.** Apart from the ethics, Reddit and HN find out and ban you, and it kills "truth after death".
- **Follow each community's self-promotion rules.** Contribute first; link second.
- **No stunts in real cemeteries**, and no stickers or chalk on property that isn't yours.
- **Don't oversell the security.** "Unaudited" goes in every technical post. The first commenter to find a hole should get a thank-you and a fix, publicly.

## 11. Your four hours a week

| Hour | Task |
|---|---|
| 1 | One short video (or a script and a batch recording every other week) |
| 2 | One community action: answer threads, a Death Café, a meetup |
| 3 | Reply to comments, issues and email |
| 4 | Product: the next small growth build (the seal card first) |

Plus one journalist pitch a month, and the calendar hooks in section 8.
