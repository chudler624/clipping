# Revised availability gates, marketplace comparison, niche choice and locked-brief review

> Observed 2026-12-12 from public pages (fetched by read-only agents; no accounts, no sign-ups, no scrapers).
> Labels: **VERIFIED** = read on an official page this session; **PROMOTIONAL** = a seller's own claim;
> **COMPETITOR** = a rival publisher's claim; **ANECDOTAL** = single report; **UNKNOWN** = not found. Nothing here
> was joined, bought, submitted or contacted. Operator figures from Content Rewards are *its own* statistics.
> Replaces the single "≥ 5 campaigns ≥ $400" test in [docs/15](15-campaign-survey-2026-12-12.md) §1 (that test is
> now only the first screening line of the framework below).

## 1. Two gates, one per question

The old test mixed two questions. They now have separate gates and separate consequences.

| | **Gate A: can we run the technical pilot?** | **Gate B: is there a sustainable commercial business?** |
|---|---|---|
| Question | Is there enough *authorized footage* from eligible campaigns for 3 episodes and a clean test? | Do eligible campaigns recur often enough, with enough money left, to pay for a person's time? |
| Evidence needed | Locked briefs read (owner screenshots) for the shortlisted campaigns | At least two observation dates ≥ 7 days apart (budget movement) plus the briefs |
| Status today | **Open — passable once ≥ 1 brief is read** (see §6) | **PROVISIONAL — not decidable from public pages**; stays provisional until real briefs and a second observation exist |
| If it fails | Pick another source from the shortlist; if none, stop before any ratings | Pilot still answers the *technical* question; do not scale, do not buy anything |

### 1.1 Per-campaign framework (lightweight; one row per campaign in the review notes, not a spreadsheet for you)

**Hard filters (pass/fail; any fail removes the campaign).** Unknown = "not yet verified", not a pass.

| # | Filter | Source of truth |
|---|---|---|
| H1 | Accepting submissions now (not paused/ended/$0 left) | public page, date-stamped |
| H2 | **Explicit** source authorization: the brief supplies the footage or states clipping the show is permitted for this campaign; licence terms readable | brief (locked → owner screenshot) |
| H3 | Open to a new account (no follower/age minimum, or one we can meet) | brief |
| H4 | Platform eligibility matches the accounts we will actually have | brief |
| H5 | Disclosure-compatible: rules do not forbid or hide paid-promotion disclosure | brief — **any conflict with `#ad`/platform toggle = reject** |
| H6 | Editing requirements achievable with the pipeline (length, captions, watermark, reframing, no forbidden edits) | brief |
| H7 | No regulated-finance, medical-claim, adult, gambling, political or investor-solicitation content | brief + topic |
| H8 | Submission is manual and ordinary (post, then paste link) — no scheduling hooks or bot-like requirements | brief |

**Attractiveness factors (recorded only where observable; never estimated from nothing).**

| Factor | How measured | If not observable |
|---|---|---|
| Remaining budget | public "left" figure with date; screening line ≥ $400 (provisional, §1.3) | UNKNOWN |
| Depletion rate | `$ spent` change between two dated observations ≥ 24 h apart; else not computed | "not measured" |
| Est. remaining life | remaining ÷ observed daily depletion, only if depletion was measured over ≥ 2 observations | "not estimated" |
| Payout rate (per 1K views) | public page; note "varies by audience country" | UNKNOWN |
| Minimum qualifying views / minimum payout | brief or page | UNKNOWN |
| Max payout per creator/clip | page | UNKNOWN |
| Competition | creators joined ÷ remaining budget (only if both visible) | "not measured" |
| Cross-posting / multi-platform allowed | brief | UNKNOWN |
| Submission requirements | brief (links, screenshots, analytics proof) | UNKNOWN |
| Rejection risk | forfeiture clauses, vague quality language, strict originality tests | UNKNOWN |

**Reading the result.** A campaign is *pilot-usable* if H1–H8 all pass. It is *commercially interesting* only if it also
has a measured or documented payout rate and a budget that will last the posting window. Fewer than three attractiveness
factors known = "insufficient evidence", not "unattractive".

### 1.2 Gate A (technical pilot) — provisional criteria
Pass when **all** hold:
1. ≥ 1 pilot-usable campaign (H1–H8 pass) whose provided/licensed source material gives **3 distinct episodes or
   sessions**, English speech, ≥ 20 min each; or 2 usable campaigns that together provide 3.
2. A second pilot-usable campaign exists as a fallback (so one pause does not stop the pilot).
3. Hard boundary retained: nothing is posted or submitted without your approval.

Gate A says nothing about money; it only guarantees the quality test has legitimate input.

### 1.3 Gate B (sustainable business) — provisional criteria
Thresholds are **screening heuristics, not derived from data**; recalibrate against the break-even in
[docs/10](10-financial-model.md) after the first two real briefs. Provisional pass requires, measured over two
observations ≥ 7 days apart:
- ≥ 5 pilot-usable campaigns open at once, from ≥ 3 different rights-holders/sources;
- ≥ 2 *newly launched* pilot-usable campaigns per 14 days (recurrence);
- combined remaining budget of pilot-usable campaigns ≥ $2,500, and no counted campaign with measured life < 7 days;
- median advertised rate in the chosen niche ≥ $1.00 per 1K views (Content Rewards' operator-published median is
  ~$1.00–1.35 overall — **so this is the floor, not an advantage**);
- the projected per-clip minimum-payout hurdles are reachable by a new account (H3 evidence).

Today: **Gate B = UNDECIDED (insufficient evidence)**, not failed and not passed. Only one observation date exists and
the briefs are locked. Do not describe the business as validated or invalidated on public-page evidence.

## 2. Marketplace comparison (beyond Content Rewards)

Looked for: exists; legitimate paid opportunities; payout mechanism; US participation; source authorization;
accessible terms; upfront payments; engagement-manipulation. Evidence kind in brackets.

| Marketplace | Exists / live supply visible to a new US clipper | Payout structure | Terms found | Concerns | Verdict |
|---|---|---|---|---|---|
| **Content Rewards** (contentrewards.com) | **Yes**, ≈ 700+ live campaigns, all public pages date-stamped [VERIFIED page; counts operator self-reported] | CPM; 10% creator fee; 7-day accrual + 3-day hold; $1 withdrawal minimum via Whop [VERIFIED page] | Licence "limited, revocable, non-exclusive, only to create and post the Campaign's Clip"; disclosure article requires start-of-video disclosure + platform toggles; briefs/source files locked behind a free account [VERIFIED page] | Operator is also a comparison publisher (COMPETITOR bias possible); "$18M+ paid" is PROMOTIONAL; 12–15% need application; 42–50% of listed budget already spent; no independent payout-reliability evidence | **Strongest by a wide margin** |
| **Ssemble Clip Rewards** | 171 live campaigns, $486K "left" [PROMOTIONAL counts]; some listed with $0 rate; several are resold Content Rewards campaigns [VERIFIED page text] | Own campaigns: 1,000-view minimum, payable 5 days after posting, Stripe, $10 min (another source $20: conflict) [page vs UNVERIFIED] | Footage/licence, approval, age, new-account rules not found; help pages unreadable | Rate range "$0.05–$15" vs FAQ "$0.35–$4" contradict | Possible later *secondary* listing; not independent supply today |
| **Vyro** (vyro.com) | **No public campaign list**; brand-facing, $1,000 minimum brand budget [VERIFIED] | Creator terms: **$25 minimum total payout**, one withdrawal / 7 days, via Whop, no payout until campaign ends + review [VERIFIED summary; page truncated] | Creators grant a **perpetual, irrevocable, sublicensable licence incl. generative-AI/training use**; selected content gets an 18-month exclusive [VERIFIED] | Rights grab; rates/caps ($1–3 CPM, 5,000-view floor) are COMPETITOR claims and conflict with the terms summary | **Reject for now** (rights terms) |
| **Clipster** (clipster.com) | Discover list showed **0 campaigns** at fetch [VERIFIED] | $50 minimum, 5% fee, earnings only after campaign ends, 30-day retention, engagement-rate thresholds 0.2–3% [VERIFIED page] | Discord appeals | "$10M+ paid, 460K creators" PROMOTIONAL; odd corporate address on a compliance page | Watch only |
| **Kick Bounties** | Challenge/prize format [VERIFIED landing] | No rates/terms on the landing page | T&Cs not read | Live-stream clips, prize-based | Not comparable; skip |
| **Clipping.net / ClipAffiliates** | Marketing claims only (77,000+ clippers, $60M+ paid are COMPETITOR/PROMOTIONAL); ClipAffiliates 403, NPR unreadable | Per-campaign view minimums 10K/100K/500K; $0 below minimum [COMPETITOR] | — | No published bot detection | Unverified; skip |
| **Independent trade press** (Digiday, May 2025) | — | Typical $1–5 CPM; Whop 10% cut [VERIFIED article] | FTC disclosure enforcement gap | **No payout-reliability evidence for any marketplace found** | Context only |

**Findings.** (1) Content Rewards is the only marketplace where a new US clipper can *see* campaigns, dated budgets and
a payout mechanism without a sale or application — the others either list no public supply, bury terms, or take broad
content rights. (2) No marketplace — including Content Rewards — has independent evidence of payout reliability;
every payout and fee figure is operator-published. That is a Gate B limitation, not a reason to pivot. (3) No upfront
fee was found for clippers on any official page. (4) Creator-run programs and X-native clipping were not found as
public, repeatable supply during this pass (UNKNOWN, not disproved).
**Why Content Rewards stays primary:** it is the only visible, dated, English-language supply with readable payout
rules; the alternatives are worse on rights (Vyro), emptier (Clipster), or derivative (Ssemble).

## 3. Niche comparison (research categories only — this is not approval for multiple accounts or brands)

Data: Content Rewards' own category medians (Nov 10 / Nov 30 captures) and the live pages read on 2026-12-12.
"Fit" = how well the *transcript-driven* selection and Clipsmith's podcast/talk framing apply.

| Category | Legitimate campaigns seen | Remaining budgets (examples) | New-opportunity frequency | Typical rate / min payout | Competition | Source quality | Fit to automated selection | Compliance risk | Positioning |
|---|---|---|---|---|---|---|---|---|---|
| **Business / entrepreneurship** | Serhant (accepting), Higgsfield×20VC (accepting) | $3,875/$5,000; $2,041/$4,000 | Thin: 0 confirmed launches ≤ 7 days in-niche; ~15 category campaigns | median $1.00–1.20; $2.50 min | Moderate (372 joined Higgsfield) | Good (long interviews) | **High** — claims, stories, numbers are textual | Low (avoid finance advice) | Strong |
| **Tech / AI** | Category had the most campaigns of the podcast-suited groups (25→32) | Product-launch pools e.g. Canva AI $13,102/$14,500 (promo, not podcast) | Higher | median **$2.00** (best of suited categories) | Moderate | Mixed; many are product launches with strict brand messaging | Medium-High for interviews/talks; low for product ads | Low–medium (brand claims) | Good |
| **Psychology / relationships** | Seen but mostly paused/drained (Dulude $75/$10,500 left; Hagaman $107) | Small | Low | $1.00–3.00 | Unknown | Variable | High (transcripts) | Medium (therapy-like claims) | Fair |
| **Personal development / interviews** | Gurudev ($9,486/$9,600, Dec 9), MoorHouse, Laboratory | $417–$9,486 | Moderate (Clip Farm launches regularly) | $1.00–2.50 | Unknown | Good | **High** | Low–medium | Strong |
| **Educational** | Not listed as a category | — | Unknown | Unknown | Unknown | Unknown | High | Low | Fits brand; no supply evidence |
| **Entertainment / comedy** | Many (≈ 85–105 campaigns) | Mostly < $1,000; some $13K product pools | Highest | $1.00–1.33 | **High** | Mixed (rights vary) | Low-Medium: humour relies on timing, audio | Medium (music, clips-of-clips) | Crowded |
| **Fitness / wellness** | 16 open Nov 20; Dr. Deep $3,232/$4,000 | $1–4K each | Steady | $0.85–$2 (top $3); caps ~$250 | High (57–328 joined) | OK | Medium-High | **High: medical-claim rules** | Risky |
| **Gaming / streaming** | Largest fresh pools (Jynxzi $15,000, CORE $16,813) | $1–19K | High | ~$1.00; min $10 max $500 | **Very high** | Live-stream rights; reaction/visual-driven | **Low** — selection relies on video, not transcript | Medium (brand/rights, minors) | Mismatch |

**Recommendation.**
1. **Primary: business / entrepreneurship and personal-development long-form interviews (English).** Best fit for a
   transcript-based selector, lowest compliance risk, strongest sources in the shortlist (Serhant, Higgsfield×20VC,
   Gurudev, MoorHouse). Weakness: thin recurring supply — exactly what Gate B must test.
2. **Secondary: tech/AI interviews and talks** (highest median rate among suitable categories, more campaigns) —
   to be used when a brief passes H1–H8; skip product-launch promos.
Not chosen: gaming/streaming (largest advertised pools but poor fit and the pools are the campaigns most contested), fitness
(medical-claim exposure, crowded), entertainment (crowded; fit weak). Largest advertised pool was deliberately not the criterion.
All recommendations are INFERRED from one-day snapshots plus operator category medians; none is a validated forecast.

## 4. Campaign shortlist (start here)

Direct URLs are Content Rewards public campaign pages (`https://contentrewards.com/c/campaigns/<id>`); open them
logged-out to see the public summary, or logged-in (free) to see the locked brief.

| Priority | Campaign | Status when read | Link |
|---|---|---|---|
| 1 | Theinsidedeal × Ryan Serhant (ClipUp Official) | accepting; $3,875/$5,000; up to $1.25 (varies by country); TT/IG/YT; min $2.50, max $400 | https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c |
| 2 | Higgsfield on 20VC (Clip Farm) | accepting; $2,041/$4,000; $1.00; IG + YouTube only; launched Sep 29 (older) | https://contentrewards.com/c/campaigns/1ccf8238-ca36-4ff3-a6d1-76956d865ada |
| 3 | Gurudev Podcast Clipping (Clip Farm) | accepting; $9,486/$9,600; $1.25; IG/YT/X; launched Dec 9 | https://contentrewards.com/c/campaigns/cfdca3fe-26df-4679-bae7-7ed4542a2703 |
| 4 | MoorHouse Media Network | $756/$2,219; $2.50 | https://contentrewards.com/c/campaigns/d425dd80-81d0-41ca-8d1e-b9a91660fd62 |
| 5 | Laboratory | $417/$1,500; launched Dec 8 | https://contentrewards.com/c/campaigns/4eaa8d0f-295b-4d10-a713-058cf97624a6 |

**Suitability note (newer evidence reviewed):** Serhant and Higgsfield×20VC remain the best pilot candidates; Higgsfield's age
(Sep 29) and 372 joined creators make its remaining $2,041 the more likely to drain, but it is the older and larger
source library. Gurudev is the freshest large budget but its topic (spiritual teaching) must pass the H7/claims filter.
**Excluded:** KYRO (brief says never hint it is paid — conflicts with disclosure), Copy Clips Onchain (finance), Boxabl
(possible investor solicitation; UNVERIFIED), Samsung Foldable and Canva AI (product promotions, not podcast sources).
(The Higgsfield campaign is a brand's marketing on a podcast; I use no Higgsfield service and spend no credits.)

## 5. Locked-brief review — what to bring me (for each of the top 2 campaigns first)

I extract the requirements myself. **Send screenshots or paste the text — whichever is easier.** No spreadsheet. Do not
click Join, Apply or Submit; do not create social accounts for this step. A free Content Rewards sign-in is needed only to
see the brief; if it asks for payment, ID or a tax form to *view* a brief, stop and tell me.

For **Ryan Serhant**, then **Higgsfield on 20VC** (then Gurudev if time allows), capture:
1. The campaign page top to bottom (title, status, remaining budget, rate, min/max payout, platforms, dates).
2. The **brief / rules** section in full (everything about what to post, what not to post, hashtags, disclosure, length).
3. The **source material** section: where the footage comes from and any usage/licence wording (copy the links as text;
   do not download or open third-party downloader tools).
4. Anything about **eligibility** (new accounts, follower/age minimums, countries, application requirement).
5. The **submission** and **payout** rules (how views are checked, minimum views/payout, holds, rejection reasons).
6. The date and time you captured it.

I will reject any campaign whose rules conflict with the disclosure standard (on-screen `#ad · paid promotion` for the first
3 seconds, caption starting `#ad`, and the platform's paid-promotion toggle).
