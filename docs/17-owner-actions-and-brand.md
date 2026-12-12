# Owner actions, brand shortlist and account setup

> Nothing here has been done. I have not created accounts, bought anything, joined a campaign, contacted anyone,
> or used any paid API. Work in the order below; each step says what unlocks next and who does it.
> **Never paste an API key or password into chat or a file in the repo.**

> **Update 2026-12-12 (later):** the gate is now two gates and the brief-reading step is shortened and prioritised in
> [docs/18](18-gates-marketplaces-niches.md) §1 and §5 (start with Ryan Serhant, then Higgsfield on 20VC). Where this
> file and docs/18 differ, docs/18 wins. Nothing here has been done for you.

## 0. Decisions only you can make (in this order)

| ID | Question | My recommendation |
|---|---|---|
| **D15** | The niche fails the written "≥ 5 campaigns launched in the last 7 days" gate (0 confirmed). Keep that gate (and choose another niche), or replace it with "≥ 5 accepting English podcast/interview campaigns, no application, ≥ $400 left, ≥ 2 launched in the last 14 days"? | Replace it, **but only after step 1 below confirms the briefs**. See [docs/15](15-campaign-survey-2026-12-12.md) §1. |
| D14 | Pilot size | **Decided**: 3 episodes, exploratory (see [docs/16](16-pilot-readiness.md)). |
| Loudness | −16.5 LUFS | **Decided**: accept for the validation period. |

## 1. Free first step: read the briefs (≈ 30–40 min, no money, no social accounts)

The public pages do not show the brief, the source-file links, or new-account rules. They are behind a free sign-in.

1. Open `contentrewards.com` and create a Content Rewards account **only if it asks for no payment and no ID**. If
   sign-up asks for a payment method, a tax form or ID to *view* a brief, stop and tell me (UNVERIFIED either way).
2. Open these four campaign pages and read the brief, rules and reference files (do **not** click anything that
   joins, applies or submits):
   - Theinsidedeal × Ryan Serhant (ClipUp Official)
   - Higgsfield on 20VC (Clip Farm)
   - Gurudev Podcast Clipping (Clip Farm)
   - MoorHouse Media Network
3. For each: take a full-page screenshot (Windows: `Win+Shift+S`, or Edge `Ctrl+Shift+S` web capture) and save it
   as `tracker/briefs/<campaign>-2026-12-12.png`. Copy the visible brief text into a `.txt` beside it.
4. Give me the file names. I will extract: eligibility, source material, editing rules, disclosure, cross-posting,
   deadlines, approval criteria, and anything contradictory, and fill `tracker/manifests/*.json`.

Safe to skip: anything that asks you to join a Discord, a Whop community or a "clipping chat". Tell me instead.

## 2. Brand (you choose; I check conflicts)

Requirements met by all five: unrelated to you or Presto, no show or creator names, nothing implying an official
relationship, works on TikTok/Instagram/YouTube, room to widen into other business and tech topics.

**YouTube handle check (VERIFIED 2026-12-12 by public page fetch: HTTP 404 = no channel at that handle).** TikTok and
Instagram could **not** be checked automatically (the pages are blank shells), so those two are UNVERIFIED for
every name. Trademark: only a general web search was done (no hits for the names as podcast or clip brands);
**no USPTO search was run**, and this is not legal advice.

| # | Name | Suggested handle | YouTube | Why it works | Watch-outs |
|---|---|---|---|---|---|
| 1 | **Offsite Notes** | `@offsitenotes` | not found | Evokes the candid conversations from company retreats; neutral to any topic; easy to say | "Offsite" is a common word; check USPTO |
| 2 | **Roadmap Reels** | `@roadmapreels` | not found | Product/startup vocabulary; invites tech, AI and business | Alliteration may be common on TikTok |
| 3 | **Backlog Brief** | `@backlogbrief` | not found | Short, dev-flavoured, "the brief" suggests short takeaways | Narrower: reads technical |
| 4 | **Fieldwork Reels** | `@fieldworkreels` | not found | Suggests real-world operator lessons; broad | "Fieldwork" can imply academic research |
| 5 | **Greenfield Cuts** | `@greenfieldcuts` | not found | "Greenfield" = new ground, startups; "Cuts" signals clips | "Greenfield" is also a real-estate/finance term; a mild finance association |

**Rejected after checking:** `operatornotes`, `leadindicator`, `moatmoments`, `builderbrief`, `northstarnotes`,
`standupcuts`, `cofoundercuts` (a channel with that handle already exists on YouTube), `founderframes` and
`signalandscale` (existing channels with different names).

**Niche check (2026-12-12, docs/18 §3):** the recommended niche is business/entrepreneurship plus personal-development
long-form interviews, with tech/AI interviews as the secondary. **Offsite Notes remains appropriate**: "notes" suits
interview and educational takeaways, nothing implies a show or creator, and it can widen to tech or personal development.
It is a *candidate*, not final; don't register it until the USPTO and in-app handle checks below pass. If the niche shifts
to fitness or gaming (not recommended), revisit: "Notes" would then fit less well.

My pick: **Offsite Notes**. Before registering anything, do a free USPTO trademark search for your pick
(`tmsearch.uspto.gov`; look for any live mark on "offsite notes" in video, social-media or education classes) and
check the TikTok and Instagram handle inside the apps.

## 3. Price checks (free; before any purchase)

Follow [docs/owner-phase0-checklist.md](owner-phase0-checklist.md) §3: OpusClip monthly price, commercial-use terms,
watermark, renewal, cancellation; Anthropic minimum prepaid purchase and the auto-reload setting. Tell me anything
that differs from $15/month or $10.

## 4. Purchases (only when I say the pilot code is ready *and* you have approved)

| Item | Cost | Setting that must be right |
|---|---|---|
| OpusClip Starter, **monthly** | ≈ $15 | Not annual; reminder 3 days before renewal; confirm it permits commercial use |
| Anthropic API credits | $10 | **Auto-reload OFF**; a separate key named `clipping-biz` |

**Store the key without typing it into chat or a file:**
1. Windows search → **Credential Manager** → **Windows Credentials** → **Add a generic credential**.
2. Internet or network address: `clipping-biz/anthropic`. User name: anything (for example `api`). Password: paste
   the key. Save.
3. Tell me only "stored". I read it at run time from that credential, never from a file. Use the Console's spend
   limit as an extra safety net; the code enforces its own $9.50 cap.

## 5. Social accounts (only after D15 and the brief check; never connect a scheduler)

For each of TikTok, Instagram and YouTube: create the account under the brand and a **dedicated email** with
2-factor authentication; same handle if available; a plain bio ("clips from podcasts, posted under licence"); no
links to your personal or Presto accounts. Platform-specific:

| Platform | Account type | Paid-promotion setting (check where it lives, note what it asks) |
|---|---|---|
| TikTok | Personal is enough; Content Rewards needs a public profile you can verify | Post settings → "Content disclosure" / branded content toggle |
| Instagram | **Professional (Creator)** account | "Paid partnership" label; whether it demands a brand tag is UNVERIFIED |
| YouTube | Channel with the brand name | Video details → "Includes paid promotion" |

Content Rewards: you must be 18+ and finish payout setup through Whop. Tax form, age and country rules for
payouts are **NOT STATED** in what I could read; confirm during sign-up. As a US person (Georgia), assume the money
is taxable self-employment income and keep records.

## 6. Authorized footage

Only what a **joined** campaign brief gives you, or written permission. Public availability is not permission.
Save links or files the brief supplies into `C:\dev\clipping-biz\runs\sources\` (git-ignored). If a source is only
a YouTube link, tell me before I touch it; I only download campaign-linked sources and never use your browser
cookies. Content Rewards' own terms say the brand grants "a limited, revocable, non-exclusive licence ... only to
create and post the Campaign's Clip": please check that the brief allows **internal evaluation copies shown to
raters**, or ask the brand. Raters see clips only in the local rating page; nothing is uploaded.

## 7. Raters

You, plus **at least one person who is not a developer and listens to business or tech podcasts**. About 60–75
minutes each across the three episodes, in 2–3 sittings, in a browser. They never see which method made a clip. If
nobody is available, tell me; results are then labelled single-rater and provisional.

## 8. What I do not ask you for

No API keys in chat, no passwords, no screen-sharing of accounts, no campaign submission, no posting.
