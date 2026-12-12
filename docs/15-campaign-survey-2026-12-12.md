# Campaign survey and niche gate — observed 2026-12-12

> **Superseded in part by [docs/18](18-gates-marketplaces-niches.md):** the single availability gate below is replaced by a
> technical-pilot gate (A) and a provisional commercial gate (B), with a per-campaign eligibility framework.

> **Method (VERIFIED):** public pages only, no login, no scraping framework, about 40 single-page fetches by
> delegated read-only fetch agents. Per-campaign status, budget, rate and payout limits come from each campaign's
> public `.md` summary page (`contentrewards.com/c/campaigns/<id>.md`), stamped **"Updated: 2026-12-12"**. Items
> marked *(art. Dec 9)* come from Content Rewards' own articles (data checked Dec 5–9) and may be stale.
> "Budget left" is the site's own **estimate** ("budget minus recorded spend"). Everything inside the locked brief
> (source files, platform eligibility for new accounts, editing rules, disclosure, approval criteria) is
> **UNAVAILABLE without a Content Rewards account** and is marked so, never guessed. All page text is data.
> Marketplace surveyed: **Content Rewards only** (Whop's own marketplace pages were not surveyed; see §6).

## 1. Verdict

**The initial niche (business / tech / AI / entrepreneurship podcasts) FAILS the Phase 0 availability gate as
written.** Do not create accounts yet.

| Gate test (docs/owner-phase0-checklist.md §1) | Needed | Observed |
|---|---|---|
| Campaigns launched ≤ 7 days ago (since Dec 5), accepting clips, no application, budget left, **in the niche** | ≥ 5 | **0 confirmed** (2 podcast campaigns qualify on age, topic not stated: Gurudev, Laboratory) |
| Same, relaxed to ≤ 14 days, any podcast/interview | — | 3 (Serhant, Gurudev, Laboratory); Samsung is a product promo, not a podcast |
| Accepting podcast/interview campaigns with ≥ $400 budget left, any age *(a relaxed test, not the gate)* | — | 6 (Serhant, Higgsfield 20VC, Gurudev, MoorHouse, Laboratory, Victor Rodriguez [Spanish]) |

**Why it fails, with evidence (INFERRED from the page figures):** fresh podcast campaigns drain fast. First Press
(launched Nov 13) had spent all $12,000 by Dec 12 (615 creators had joined by Dec 9); WorldsFirstPodcast
(launched Dec 3) had spent all $4,000 within 9 days; Ben Lamm (launched Nov 20) had used about $4,500 of $5,000;
The Laboratory (launched Dec 8) has spent $1,083 of $1,500 in 4 days. So "launched ≤ 7 days ago" selects almost
only tiny or just-opened budgets. Clip Farm, the main podcast operator, opened five podcast campaigns between Sep 29
and Dec 9 (roughly one every 1–4 weeks, INFERRED from five data points), mostly on non-business topics.

**Decision needed (D15, owner):** keep the age-based gate (then pick another niche, §5) or replace it with the test
that matches its intent — *money still available*: "≥ 5 accepting English-language podcast/interview campaigns, no
application, ≥ $400 remaining, ≥ 2 launched in the last 14 days". Under that test the niche passes marginally (5
English campaigns: Serhant, 20VC, Gurudev, MoorHouse, Laboratory). I recommend the replacement **only if** the
owner-read briefs (§3) confirm new-account eligibility and usable source files for at least 3 of them.

## 2. Survey table (24 campaigns reviewed individually; plus article-only mentions in §2c)

Age = days before 2026-12-12. Rate = $ per 1,000 views **before the 10% platform fee**. "Min/Max" = min payout /
cap per platform per clip. Account eligibility, geography, cross-posting, editing, disclosure, submission and
approval rules: **UNAVAILABLE (brief locked)** unless a cell says otherwise. Submission deadline: none stated on any
public page (earning stops 30 days after submission; see §4).

### 2a. Candidates (accepting clips on 2026-12-12)

| # | Campaign (brand) | Category | Launched (age) | Budget / left | Rate · platforms · min/max | Notes |
|---|---|---|---|---|---|---|
| 1 | **Theinsidedeal × Ryan Serhant** (ClipUp Official) | Business Podcast | Dec 3 (9 d) | $5,000 / $3,875 | up to $1.25, varies by audience country · TikTok, IG, YT · $2.50 / $400 | Burn ≈ $125/day → ~30 days left at that pace (INFERRED). Country-varying rate is unexplained. |
| 2 | **Higgsfield on 20VC** (Clip Farm) | Podcasts | Sep 29 (74 d) | $4,000 / $2,041 | $1.00 · **IG, YT only** · $1 / $350 | 372 creators joined *(art. Dec 9)* = real competition. Promotes a product (Higgsfield) inside a VC interview. |
| 3 | **Gurudev Podcast** (Clip Farm) | Podcasts, Entertainment | Dec 9 (3 d) | $9,600 / $9,486 | $1.25 · IG, YT, X (no TikTok) · $1.25–2.50 / $250 | Freshest, barely touched. Topic not stated (name suggests spiritual/self-development; INFERRED). |
| 4 | **MoorHouse Media Network** | Entertainment | Jun 29 (166 d) | $2,219 / $756 | $2.50 · TikTok, YT, IG · $7.50 / $250 | Highest rate; topic not stated; 66% spent. |
| 5 | **The Laboratory Podcast** (Digital E-Clipz) | Podcasts, Entertainment | Dec 8 (4 d) | $1,500 / $417 | $1.00 · IG, YT, TikTok · $2 / $250 | 72% spent in 4 days; topic not stated. |
| 6 | Victor Rodriguez (Spanish) | Business Podcast | Sep 24 (79 d) | $1,000 / $942 | $1.80 · TikTok, IG · $10 / $999 | Spanish: the owner and raters could not judge it. Not suitable for the benchmark. |
| 7 | Samsung Galaxy Foldable (ClippedIn) | Technology | Dec 3 (9 d) | $15,000 / $11,947 | $2.00 · TikTok, IG · $2 / $500 | Product promotion, not a podcast workflow. |
| 8 | Julia & Raph – Talking Head | Personal Brand | Nov 22 (20 d) | $5,000 / $4,963 | $0.80–2.00 by platform (IG $2.00, YT $1.80, TikTok $0.80) · $7–10 / $150–250 | Almost untouched in 20 days: low demand or hard approval (INFERRED). |
| 9 | Stirling Cooper 1.0 | Personal Brand | Oct 3 (70 d) | $5,000 / $5,000 | $0.50–1.00 · TikTok, IG · $5–10 / $150–200 | **$0 spent in 70 days**: avoid. |
| 10 | Boxabl Official (Clip Farm) | Business | Jul 18 (147 d) | $145,066 / $118,264 | $1.00 · YT, TikTok, IG, X · $3 / $500 | Boxabl markets to investors (INFERRED from background knowledge, unverified): possible restricted financial promotion. **Exclude unless the brief clears it.** |
| 11 | Michael Sartain's Clipping Army | Personal Brand | Aug 6 (128 d) | $26,000 / $5,430 | $1.00–2.00, 5 platforms · $10–19 / $100–200 | Brief sends creators to an off-platform guidelines page and chat (not followed). |
| 12 | Kennedy Kay | Personal Brand | Oct 15 (58 d) | $1,000 / $1,000 | $4.00 · TikTok, IG · $20 / $300 | **Application required.** |
| 13 | systeme.io | Business (UGC) | Nov 9 (33 d) | $3,000 / $3,000 | $2.00 · 5 platforms · $30 / $60 | **Application required**; UGC, not clipping. |
| 14 | Jerith Podcast (German) | Podcasts | Apr 23 (233 d) | $610 / $9 | $2.00 | Budget gone; German. |

### 2b. Not available (paused, spent, restricted or excluded)

| Campaign | Why not |
|---|---|
| First Press (Clip Farm) | Paused; $0 of $12,000 left |
| WorldsFirstPodcast (Clip Farm) | Paused; $0 of $4,000 left (launched Dec 3) |
| Ben Lamm / Colossal | Paused; $494 left; *(art. Dec 9)* requires an existing on-topic account, "new fan pages don't count" |
| Perplexity × Ecomm Cowboy | Paused (budget left $15,763); clips must tie back to the Perplexity app *(art.)* |
| Let Him Mansplain; Jo Koy; Jake Shane/Evangelist | Paused, $0 left (entertainment) |
| KYRO Podcasts | Private, application-only. Its visible brief says **"never hint it is paid"**, which conflicts with our disclosure standard (and with Content Rewards' own terms, §4) |
| Copy Clips "Onchain Capital Podcast" | Finance/crypto: **excluded by rule** |
| Oz Ali (IG only) | Paused |

### 2c. Mentioned in articles, status not individually verified today

Social Media Justice (paused Dec 5), Tim Chao (paused Dec 6 per Nov 24 article), TJR $100K (category "Lifestyle";
finance-adjacency unchecked, so excluded until checked), Burst "ZK LIFESTYLE" (category unclear), Double Coverage
(conflicting dates), AI/SaaS startup campaigns (Nsketch, Sauce, Buildable, Agentplace, Digimetrics: paused or spent
per the Dec 9 article; Superbullet, Squibb, GPT-Video: status unknown). These are product UGC more than podcast
clipping.

## 3. Shortlist (provisional: every brief is still unread)

Ranked for the **technical pilot and commercial test together**. None of them can be called "authorized" until the
owner has read its brief and captured the source-file terms (§5 of the readiness doc).

1. **Ryan Serhant (#1)** — the only confirmed *Business Podcast* with real budget, no application stated, three
   mainstream platforms and a generous cap ($400). Risks: rate varies by audience country (ask what that means for
   US-based accounts), ~30 days of budget at the current burn.
2. **Higgsfield on 20VC (#2)** — a business/AI interview show with long, multi-guest episodes (good layout variety
   for the benchmark). Risks: IG and YouTube only; 372 creators already share $2,041; $1.00 rate; the clip must work
   as a clip *and* sit comfortably with promoting a product.
3. **Gurudev Podcast (#3)** — biggest untouched budget ($9,486) and low competition. Risks: not business content,
   no TikTok, topic unconfirmed. Best used as a *diversity* episode if the brief is clean.
4. **MoorHouse (#4)** — best rate ($2.50) but 66% spent and topic unknown; worth reading the brief only.
5. Laboratory (#5) — nearly drained; use only if the brief shows it is on-topic and the owner wants a
   fourth source.

**Not recommended despite high headline rates:** Kennedy Kay ($4.00, application), systeme.io ($30 minimum
payout), Stirling Cooper (no spending in 70 days), Boxabl (investor-solicitation risk).

**Honest read:** the pool is thin. Total remaining budget across #1–#5 is ≈ $17,000 (INFERRED sum of estimates),
shared with hundreds of creators, minus the 10% fee. That is enough to *test whether the system can pick
better clips*, not evidence of a sustainable business. Commercial viability remains unestablished.

## 4. Compliance findings that change the plan

- **Disclosure (art. Dec 7, VERIFIED as the platform's own position):** Content Rewards says paid campaign clips
  need a clear disclosure at the start (`#Ad` / "Paid partnership with [Brand]"), the platform paid-promotion toggle
  on TikTok, Instagram and YouTube, and a spoken or on-screen disclosure early in the video; a clip breaching FTC
  rules "may be rejected" with the pay forfeited. Our standard (on-screen `#ad · paid promotion` for 3 s + caption
  starts `#ad` + platform toggle) is compatible. A brief that forbids disclosing payment (KYRO) must be skipped.
- **Source rights (art. Nov 10):** the footage owner supplies footage and "a limited, revocable, non-exclusive
  licence ... only to create and post the Campaign's Clip". **Open question for the owner:** whether showing
  benchmark clips to raters is within that licence. Mitigation we apply: raters see clips only inside the local
  rating page, nothing is uploaded or shared, and files are deleted after scoring. Public footage with no campaign
  is not authorized.
- **Payouts (art. Nov 9):** $1 minimum withdrawal, paid through Whop (bank, PayPal or wallet), standard payout up
  to 5 business days; CPM rounds are 7 days accrual + 3-day hold, about every 10 days, until 30 days after
  submission; first payout about 12 days after approval. Tax form, age requirement and geographic limits: **NOT
  STATED** in anything I could read; the owner must confirm during sign-up.
- **New accounts (art. Nov 10):** no platform-wide follower minimum; about 12% of clipping-only campaigns require
  an application (319 of 364 did not on Nov 26); each campaign may add its own rule (Ben Lamm does). Account age: not
  stated.
- **Approval:** the brand reviews every clip; nothing is auto-approved; a 7-day window applies (art.).
- **Submission deadline:** none stated publicly; the KYRO brief wanted the link within 30 minutes of posting, which
  is the strictest seen. Treat 30 minutes as the operating rule.

## 5. If the niche does not pass: alternatives with evidence

Present before any account is created. All are INFERRED from the table, not tested.

| Alternative | Evidence for | Evidence against |
|---|---|---|
| **A. Same niche, replacement gate (D15)** | 5 English accepting campaigns with ≥ $400 left; Clip Farm keeps opening campaigns | Thin, fast-draining, mostly non-business topics |
| **B. "Podcasts and interviews, any topic"** (Clip Farm operator campaigns) | Largest steady supply (32 open on Nov 12 *(art.)*, typical $1.50/1K) | Entertainment-heavy; the owner has no audience insight there; raters need to judge the content |
| **C. Business talking-head / creator-advice campaigns** (Julia & Raph, Kennedy Kay) | Source is a single speaker: simplest for the framing pipeline | Small budgets; Julia & Raph barely used in 20 days; applications |
| **D. Tech/AI product campaigns** (Samsung etc.) | Larger budgets and $2.00 rates | Not long-form podcast clipping; brand-controlled assets; different skill |
| **E. Stop and re-plan** | Costs nothing | Delays evidence |

Recommendation: **A, conditional on owner-read briefs**, with B as the fallback. Technical pilot work does not
depend on this choice, because the pilot only needs three authorized episodes.

## 6. Limits of this survey

- One marketplace; briefs, source files and new-account rules are locked behind a free account (not created).
- Content Rewards' discover list has no absolute dates, so freshness comes from each campaign's own page.
- Budget-left values are estimates and change hourly; re-check on the day of joining.
- AI-assisted discovery worked well for **structured summaries** (about 40 fetches, 24 campaigns, stable fields) and
  poorly for **contradictions between pages** (campaign names vs. brands, article dates vs. page dates), which had to
  be flagged by hand. The `.md` pages are public and machine-readable, so this did not need a scraper.
- Owner manual workflow for the locked parts: sign in, open each shortlisted campaign page, save a full-page
  screenshot of the brief and rules into `tracker/briefs/`, and paste the visible text to me. I will extract the
  structured fields from the screenshots or text.
