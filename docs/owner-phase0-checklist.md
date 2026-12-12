# Owner checklist — Phase 0 (do this while the build runs)

> **Update 2026-12-12:** the public part of the brief survey is done ([docs/15](15-campaign-survey-2026-12-12.md)): the
> niche fails the written gate as worded (decision D15). The shortened, current action list is
> [docs/17](17-owner-actions-and-brand.md); the pilot's rules are in [docs/16](16-pilot-readiness.md). Steps 1–2 below are
> superseded by those two documents; steps 3–10 still apply.

> Total ≈ 3 h, spread over day 0–1. Steps 1–3 need no money and no accounts, so start there.
> **Don't paste API keys or passwords into chat.** Nothing here needs me to touch an account, make a purchase or
> contact anyone. Order matters: survey → brand → price checks → purchases → accounts → joins.

## 1. Brief survey (≈ 1.5 h, free, no login needed for most pages)

**Where:** `contentrewards.com` discover page (campaign pages are public; some briefs link to an external page).
Fill one row per campaign in a copy of `tracker/brief-survey.template.csv`, saved as
`tracker/brief-survey.csv` (real data is git-ignored; only the template is tracked).

**Which campaigns:** business, technology, AI or entrepreneurship **podcasts**. Skip finance, investing, crypto,
trading and "get rich" content entirely (TikTok restricts it; OpusClip bans it).

**Record for each (the columns in the sheet):**
- Freshness: `launched_days_ago`. You want ≤ 7 days. Fresh ones still have budget.
- Eligibility: `open_join` vs application; `new_accounts_eligible`; any follower, age or "no new fan pages" rule.
- Source: `approved_source_material` (what footage you may use) and where the files or links are.
- Money: `min_views_to_pay`, `cpm_usd`, `max_payout_per_clip_usd`, `budget_total_usd`, `budget_remaining_usd`.
- Rules: platforms allowed; **whether the same edit may be posted to TikTok, Shorts and Reels**; originality or
  editing rules; required hashtags and mentions; **disclosure wording**; length limits; submission deadline
  (Content Rewards wants the link within 30 minutes of posting); banned topics.
- If a brief is vague on any of these, write `UNCLEAR` rather than guessing.

**Gate (decides whether you go on):**
- ≥ 5 campaigns launched in the last 7 days, open to join, open to new accounts, with budget remaining.
- If it fails: stop, do **not** create accounts, and tell me. I'll propose other niches.
- Also write down the **3 best campaigns** (fresh, decent CPM, minimum ≤ 2,000 views, source is a podcast with
  downloadable or linkable episodes).

## 2. Independent brand (≈ 20 min of thought; I'll propose options after step 1 passes)

Requirements for the name you pick:
- Not your name, not Presto Web Studio, not tied to any existing account.
- Describes the niche (e.g. "best moments from business and tech podcasts"), not a specific show.
- Available as the same or near-identical handle on TikTok, YouTube and Instagram (check by searching, don't register
  yet).
- Short, easy to read in a caption, no trademarked show or brand names.
- Nothing that implies you are the creator of the footage or affiliated with the creators.

## 3. Price and terms checks (≈ 20 min; do **before** buying anything)

**OpusClip Starter** (live pricing page and terms):
- Monthly price **billed monthly** (not annual), and what credits or minutes are included.
- Whether Starter outputs have a watermark, and any export limits.
- That the plan **allows commercial use** of generated clips (free tiers did not).
- Auto-renew behaviour and how to cancel; whether unused credits roll over.
- Overage or credit-pack prices (so you never buy one by accident).
- Write what you find in `docs/10-financial-model.md` §1 and tell me if anything differs from $15/month.

**Anthropic credits** (console billing page):
- The minimum prepaid purchase (plan: **$10**).
- **Auto-reload must stay OFF.** Check the setting after buying.
- Create a **separate API key just for this project** (name it clearly, e.g. `clipping-biz`).
- If you can, set a spend limit in the Console as an extra net. It is **not** a hard cap, and the code enforces its
  own $9.50 limit.

**Total cap:** $50, planned ≈ $26–30. Any charge that would go past $50 needs your approval first.

## 4. Purchases and key handling (you only)

- Buy OpusClip Starter (monthly) and set a calendar reminder 3 days before renewal.
- Buy $10 of Anthropic credits with auto-reload off.
- Store the API key in **Windows Credential Manager → Windows Credentials → Add a generic credential**, with the
  address `clipping-biz/anthropic`, any user name, and the key as the password. Never put it in a file or in chat.
  (I'll write the code that reads it in Task 2.)
- Record each cost in `tracker/costs.csv` (columns `date,item,usd`).

## 5. Social accounts (by hand, after the gate passes and the brand is picked)

- A dedicated email address for the brand, with 2-factor authentication on every account.
- **TikTok**, **YouTube channel** and **Instagram Professional (Creator)** accounts, all under the brand, with the
  same handle where possible. Consistent name, bio, avatar and pinned intro.
- No links to or from your personal accounts or Presto accounts. Don't connect any third-party scheduler or app.
- Check in each app where the **paid-promotion setting** lives and what it needs:
  - TikTok: "branded content" toggle.
  - YouTube: "includes paid promotion".
  - Instagram: "paid partnership" label. I couldn't verify whether it requires tagging a partner account, so note
    exactly what the app asks for.
- Link the three accounts to your Content Rewards account (read-only OAuth or a verification code in the bio).
- **Content Rewards sign-up:** you must be 18+, accept its terms, and complete payout verification (handled through
  Whop). Confirm which tax form it asks for; as a US person in Georgia, assume the income is taxable
  self-employment income and keep records (a CPA can confirm).

## 6. Join 2–3 campaigns and capture evidence (≈ 30 min)

Pick from your best-3 list. For each:
- Save the brief as a PDF or screenshot into `tracker/briefs/` and note the date.
- Compute its SHA-256 and put it in the tracker. In PowerShell: `Get-FileHash tracker\briefs\<file> -Algorithm SHA256`.
- Note the exact source links or downloadable files you were given.

## 7. Authorized source material (what counts)

- Only footage that a **joined campaign's brief** says you may use, or footage with written permission.
- Public availability is not permission.
- Prefer files the campaign supplies. If you must download from YouTube, tell me; I'll only do it for
  campaign-linked sources and never with your browser cookies.
- For the benchmark I need **3 episodes**, each ≥ 20 minutes, **from different shows if possible**, and each
  covered by a campaign you've joined.

## 8. Positive-control moments (≈ 10 min per episode)

For each benchmark episode's show, open the creator's channel, sort their Shorts or clips by **Popular**, and note
the **first spoken line** of their 2–3 most popular clips that come from episodes we have. Put them in
`runs/e1/<episode>/proven.txt`, one per line. These are "proven" moments; I locate them in the episode and render
them like every other arm. Skip a show if it has no such clips.

## 9. Independent raters

- You rate the clips, plus **at least one other person** who is not a developer and is in the target audience for
  the niche (someone who actually listens to business or tech podcasts).
- Each person needs about 60–75 minutes in total for 3 episodes, in 2–3 sittings. They will watch short clips in a
  browser and click a rating; they never see which method made which clip.
- Ask now, since availability is the usual blocker. If no one is available, say so; results are then labeled
  "single rater" and only provisional.

## 10. Housekeeping

- The old project folder on OneDrive (`Desktop\clipping-biz`) is still a backup. Delete it only when you're happy
  with `C:\dev\clipping-biz`.
- Tell me when each numbered step is done. I'll update the status block in `CLAUDE.md`.

## Time log (start now)

Keep a running note by activity (campaign discovery, campaign evaluation, setup, technical evaluation). Setup and
technical-evaluation time are logged separately from daily operating time, as D11 requires.
