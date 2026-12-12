# A. Business Economics of Paid Clipping Campaigns

Researcher stance: skeptical business analyst. Research date: 2026-12-11. No accounts created, no logins, no paid tools used.

**Labels used throughout**
- **VERIFIED**: read on the cited page during this session. The page says what is stated. This does not mean the claim itself is true; operator-published numbers are still self-reported.
- **INFERRED**: my own calculation or reasoning from verified inputs.
- **ASSUMPTION**: a number I chose for the model, with no direct source.
- **UNKNOWN**: could not be found or verified.
- **PROMOTIONAL**: earnings claims from course sellers, tool vendors, or marketplace marketing. These are not evidence of typical outcomes.

Source caveat: most granular marketplace data comes from **Content Rewards' own articles** (operator, takes a 10% fee) and from **competitor or tool-vendor blogs** (FindClout, ClipSpeed, Clipfarm, FORKOFF, OpusClip). Independent journalism (NPR, Digiday, Bloomberg, Tubefilter, TechCrunch) supplies context but almost no clipper-level earnings distributions.

---

## 1. Summary

1. **The market is real and concentrated in one marketplace.** Content Rewards (formerly "Whop Content Rewards", its own app since Aug 2026, with Whop processing payouts) reports $18M+ paid, 3M+ signups, 600k+ people who have posted, and about 700–770 live campaigns. A Content Rewards article reports that 83% of 865 open clipping campaigns tracked by one aggregator were on Content Rewards. [VERIFIED operator claims: S2, S3, S10]
2. **Rates are low and stable around $1 to $1.50 per 1,000 views.** Median advertised CPM was $1.35 across 705 campaigns (Nov 30, 2026), with an interquartile range of $1.00–$2.00. Podcast campaigns are typically $1.00–$1.50. The creator fee is 10%. [VERIFIED: S6, S5, S1]
3. **The effective rate is roughly half the advertised rate.** On Nov 27, 2026 brands spent $1.37M on 2.12B tracked views, about $0.65 per 1,000 tracked views, because of caps, minimums, and exhausted budgets. [VERIFIED operator data: S11]
4. **The typical clipper earns very little per campaign.** In campaigns with 10+ clippers, the median spend per clipper per campaign was about $24, on about 3 approved clips. The typical approved clip earned about $8.26 before fees (≈6,800 views). [VERIFIED operator data: S9]
5. **Lifetime average per poster is about $30.** $18M paid divided by 600k+ people who posted is about $30 each. Divided by 3M signups, it is about $6. [INFERRED from S10]
6. **The earnings distribution is very skewed, but no audited distribution data exists.** An anonymous Reddit poster claims "<5% of clippers earn over $100/month, ~1% over $1k/month". [UNVERIFIED, secondhand via S30] Content Rewards' own data shows the top 20 campaigns by views held 79% of tracked views. [VERIFIED: S11]
7. **Budgets can run out in days.** The WorldsFirstPodcast campaign ($4,000, launched Dec 3) was paused with about $16 left by Dec 11–12. The Laboratory Podcast campaign ($1,500, launched Dec 8) had spent about $1,020 by Dec 12. Podcast campaigns draw 200–615+ creators each. [VERIFIED: S15, S16, S5]
8. **Cold-start views fall short of break-even.** Buffer found median TikTok views per post of about 500 regardless of posting frequency (11.4M posts). vidIQ found the typical first Short of a new channel at about 1,362 views after 30 days, with only 56.6% of Shorts reaching 1k views and 20.9% reaching 10k. [VERIFIED: S36, S35]
9. **Break-even for $500/month net needs about 0.45–0.62M paid views per month** at $1.00–$1.50 CPM, after the 10% fee and $0–60 of tools. Measured in raw tracked views at the observed effective rate, it is about 0.85–0.96M. That works out to about 1,600–3,900 *paid* views per post at 4–10 posts per day, against a median new-account post of about 500–1,400 *total* views. [INFERRED: §9]
10. **All three platforms now penalize reposted content.** YouTube Shorts (Oct 1, 2026) cuts distribution for channels that mainly re-upload others' content. Instagram makes aggregators ineligible for recommendations. TikTok makes "unoriginal or reused material without anything new" ineligible for the For You feed (FYF). Clip-only accounts carry this structural risk even when the footage is authorized. Whether licensed clips are exempt is UNKNOWN. [VERIFIED: S40, S39, S41]
11. **Platform creator funds don't help early.** TikTok Creator Rewards needs 10k followers and videos of 1 minute or more, and excludes sponsored content. YouTube Shorts revenue requires the YouTube Partner Program (YPP), and new applicants will need 1k subscribers plus 20M Shorts views in 90 days from Feb 1, 2027. Shorts RPM is about $0.07–$0.33 per 1,000 views. [VERIFIED/secondary: S43, S44, S45]
12. **Retainers look better per hour and depend less on the algorithm.** Podcast clip packages are publicly priced at about $500–$1,000 per month for 15–40 clips (Fame Clips $700 for 15, Clip Craft $497 for 20, Vidpros $1,000 for 20–40). Upwork postings offer $30–$60 per clip. [VERIFIED listings, not audited outcomes: S47–S51]
13. **Payouts are slow and conditional.** Content Rewards pays CPM in rounds of 7 days of earning plus a 3-day hold. First payout comes about 12 days after submission, then Whop takes up to 5 business days to a bank. Brands have 7 days to review, and an open fraud flag pauses payout. Appeals succeed only "from budget the Campaign still has". [VERIFIED: S1, S2, S12]
14. **Verdict: paid clipping is a poor first *income* strategy for $500/month net at 30–60 minutes a day, but a cheap first *experiment*.** In the model, conservative new-account outcomes are about $0–$250 gross per month. Run a 21-day manual test (no custom pipeline) alongside retainer outreach, and build automation only if the go thresholds in §10 are met.
15. **The biggest unknowns** are: (a) the real share of a new account's clips that clear the minimum *and* get approved, (b) whether the platforms' originality systems suppress authorized clip accounts, and (c) the true distribution of clipper earnings (no independent dataset exists).

---

## 2. Definitions: what "views" and "earnings" mean

| Term | Meaning | Source/label |
|---|---|---|
| Public/displayed views | The platform's public counter. Content Rewards reads public counts on a schedule, so its figures lag the live count. | VERIFIED S1 |
| Tracked views | Views Content Rewards records on submitted posts, including views above caps or after the budget ran out. | VERIFIED S11 |
| Qualified/paid views | Views that earn money: the clip is approved, has passed the minimum payout, is under the per-clip cap, is inside the 30-day window, and the campaign still has budget. | VERIFIED mechanics S1, S12 |
| Pending ("Queued") | Earnings still under review or accruing. Nothing is set aside while a clip awaits review. | VERIFIED S1 |
| Approved, in hold ("Arriving") | Final for the round but inside the 3-day hold. An open fraud flag pauses settlement. | VERIFIED S1, S12 |
| Received | Settled to the Content Rewards balance and withdrawable (minimum $1) to the Whop balance, then to a bank (standard transfer up to 5 business days; instant transfer for a fee). | VERIFIED S1 |
| Clawback | Unsettled payouts are reversed if a clip is rejected after approval or a fraud flag is upheld. Settled balances are generally not reversed, but the Terms allow offsets for confirmed fraud or after a ban. | VERIFIED S1, S12 |

---

## 3. Marketplaces table

| Marketplace | Model and mechanics | Rate (CPM) | Min / cap | Platforms | View tracking | Payout timing and fees | Eligibility / KYC | Account requirements | Label / source |
|---|---|---|---|---|---|---|---|---|---|
| **Content Rewards** (formerly Whop Content Rewards; contentrewards.com since Aug 2026; Whop processes payouts) | Open marketplace. Brands fund campaigns (minimum $1,000). Four models: CPM, per post, retainer, pool. Creators post from their own account and submit the link within 30 minutes of posting. Humans review every submission; brands have 7 days to decide. | Median advertised $1.35 (Nov 30, n=705); IQR $1.00–$2.00. By platform: TikTok $1.35, Instagram $1.50, YouTube $1.50, X $1.50. Effective about $0.65 per 1k tracked views (Nov 27). | Median minimum payout $2.00–$3.00, about 2,000 views at the campaign's rate. 62% of campaigns pay from 2,000 views or fewer; 26% need 4,000 or more. Median per-clip cap $175 (half between $100 and $300). No per-creator cap stated. | TikTok, Instagram, YouTube, X, Facebook | Linked account via platform OAuth or a verification code in the bio, channel description, or Facebook caption. Read-only access. Public view counts are read on a schedule. A per-submission "bot likelihood score" is shown, and independent third-party view verification is in beta. | CPM: 7-day earning round plus 3-day hold, about every 10 days, until 30 days after submission. First payout about 12 days after submission. 10% creator fee on CPM and pool payouts; per-post and retainer campaigns are 0% at budgets of $5k or more. Then up to 5 business days via Whop. | 18 or older; OFAC/sanctions screening; KYC handled by Whop. One Content Rewards account per person; multiple social accounts can be linked. | No platform-wide follower minimum. About 12–15% of campaigns require an application. Some briefs set follower counts or bar new fan pages (e.g., the Ben Lamm campaign). Instagram OAuth needs a Professional account. | VERIFIED S1, S2, S6, S7, S8, S9, S12 |
| **Vyro** (MrBeast-backed) | Curated campaign board ("more selective roster"); some campaigns are invite-only. | Reported $1.00–$2.00 (avg $1.69, read Sep 13, 2026). A $3 figure from 2025 coverage is outdated. | Minimum: 5,000 views per post according to Content Rewards' comparison; other third-party sources say 1,000 views. Cap: up to $1,000 per clip (reported). | TikTok, Instagram Reels, YouTube Shorts, X | Connected accounts; metrics read directly from the platforms; compliance and fraud checks before views count. | Earnings pending until the campaign closes plus final review (7–10 days); $10 minimum withdrawal once a week via Stripe or PayPal (third-party report). | 18 or older, residency in a supported territory, payment-provider approval (per Content Rewards' comparison). | At least 1 registered social account. Vyro reports 125k social accounts in its network. | Homepage VERIFIED S26; terms secondary S13, S27 (UNVERIFIED) |
| **Clipster** | Campaign marketplace | Not published | Set per campaign | Stats must be public (platforms not specified) | Not stated | Paid after the campaign ends; 5% withdrawal fee; $50 minimum withdrawal | 18 or older; bank options EU/India only | Posts must stay up 30 days after the campaign; bans paid promotion and engagement groups | Secondary (Content Rewards comparison) S13 |
| **Clipping.io / "Clipping"** (Anthony Fujiwara) | Agency/marketplace. Clients pay subscriptions of $2,500–$10,000+ per month. | $300–$1,500 per 1M views = **$0.30–$1.50 CPM** (Discord data reported by Bloomberg) | Not published | Cross-app | Not published | Not published | Not published | 23,300 contract editors reported (Bloomberg) | VERIFIED via Bloomberg syndication S24; site terms UNKNOWN S29 |
| **FindClout** | Vetted network (about 1 in 20 applicants accepted) | Not published | Not stated | Instagram | Data taken directly from Instagram | Not stated | Not stated | Pages with hundreds of thousands of followers and ≥40% US audience. **Not accessible to a new entrant.** | Self-published by FindClout S29 |
| **Agencies posting on Content Rewards** (Clip Farm/Airrack, Clipping Culture, Reach, ClipHaus, ClippedIn, Artist Influence, etc.) | Agencies run brand and creator campaigns using Content Rewards' rails. Some agencies are "Verified", and their rejections are final (no appeal). | Same as Content Rewards | Same | Same | Same | Same | Same | Same | VERIFIED S4, S7, S12 |
| **Creator-run programs** (MrBeast, N3on/Adin Ross, Clavicular, Kick-funded) | Discord or private networks paying per view | MrBeast $50 per 100k ($0.50 CPM). N3on $40–$50 per 100k ($0.40–$0.50 CPM). Clavicular reportedly "$30 per 1,000 views" (GQ via Business of TV; treat with caution). | Not published | Short-form cross-posting | Not published | N3on paid $1.4M to 303 clippers in 5 weeks (Business Insider via Tubefilter) | Not published | Usually established clip pages | VERIFIED secondary S21, S22, S24 |
| **Kick** | "Kick Bounties" challenges (bounties.kick.com). A direct Kick payment of $40–$50 per 100k views is reported from documents shared with Business Insider. | See left | n/a | Kick and short-form | Not stated | Not stated | Per bounty | Per bounty | Secondary S13, S21 |
| **X Original Content Rewards and native clipping** (launched Nov 9, 2026) | Clip videos already on X; both the clipper and the original creator can earn through Original Content Rewards. | Not disclosed | Not disclosed | X only | Native | Not disclosed | Eligibility thresholds not disclosed (Premium required according to third parties) | Must be enrolled | VERIFIED S25; thresholds UNKNOWN S46 |
| **Whop Clips** (Whop's own community) | Pays per view for content promoting Whop itself | Not verified | Not verified | Not verified | Not verified | Not verified | Not verified | 980,533 members (Whop listing, Aug 2026, as cited by a competitor) | Secondary S28-related; UNVERIFIED |

Notes:
- docs.whop.com's Content Rewards page returned only "Log in", so the Whop-side docs require login. [VERIFIED]
- On "how many accounts": the Content Rewards Terms allow **one Content Rewards account per creator**, with multiple linked social accounts (S12). TikTok allows multiple accounts "but not to deceive others or break the rules" (S41). YouTube's spam policy lists posting the same content across one or more channels as spam (S42). INFERRED: the safest start is one account per platform, with no duplicate edits across your own accounts on the same platform.

---

## 4. Campaign sample table

Data is from the public Content Rewards discover page and campaign pages (readable **without login**; VERIFIED fetch on 2026-12-11; some pages show "Updated 2026-12-12", probably a UTC rebuild). The discover cards show "X/Y" without labels. I read X as spent and Y as budget (INFERRED, consistent with the Laboratory Podcast campaign page). "Creators" is the count shown on the card and may include people who joined without posting (UNKNOWN). The "mean $/creator" column is INFERRED (spent ÷ creators) and is a **mean**; the median is much lower, given the skew.

| Campaign (organizer) | Niche | CPM | Spent / budget | Creators | Mean $/creator (INFERRED) | Min / max per clip | Platforms | Rules noted | Status/date | Src |
|---|---|---|---|---|---|---|---|---|---|---|
| WorldsFirstPodcast (Clip Farm) | Podcasts | $1.50 | ≈$3,984 / $4,000 | n/s | n/s | $3.00 (≈2,000 views) / $250 | TT, IG, YT | n/s | Launched Dec 3; **paused, ≈$16 left** by Dec 11–12 | S15 |
| The Laboratory Podcast (Digital E-Clipz) | Podcasts | $1.00 | ≈$1,020 / $1,500 | 50 | ≈$20 | $2.00 / $250 | IG, YT, TT | n/s | Launched Dec 8; **68% spent in ≈4 days** | S16, S4 |
| Onchain Capital Podcast (Copy Clips) | Finance | $3.00 | ≈$466 / $1,000 | n/s | n/s | $4.50 (1,500 views) / $150 | TT, IG, YT, X | n/s | Launched Nov 26; accepting | S14 |
| Double Coverage Podcast (Reach), group | Podcast/sports | $0.75–$2.00 | $9.6k / $15k | 1.3k | ≈$7 | n/s | n/s | "Content must be from the [episode]"; full rules on an external site | Live | S4, S17 |
| First Press: Willie Litvack | Podcast | $1.50 | ≈$10.5k / $12k | 615 | ≈$17 | n/s / $350 | TT, IG, YT | n/s | ≈$1,540 left on Dec 9 | S5 |
| Higgsfield on 20VC | Podcast/AI | $1.00 | n/s (≈$2.1k left) | 372 | n/s | n/s / $350 | IG, YT | n/s | Dec 9 | S5 |
| 2 Bears 1 Cave (Nov) | Podcast/comedy | $1.00 | $5,000 / $5,000 | 206 | ≈$24 | n/s / $200 | n/s | 4.7M views (≈$1.06 per 1k) | Used up; paused by Nov 27 | S5 |
| Jo Koy: Blue in the Face (Variety) | Podcast | $1.25 (IG) | $17,500 / $17,500 | n/s | n/s | n/s / $500 | IG only | Instagram only | Fully spent; paused Dec 9 | S5 |
| Perplexity x Ecomm Cowboy | Podcast/tech | $2.00 | Mostly unspent / $16,000 | n/s | n/s | n/s / $250 | n/s | Each clip must tie back to the Perplexity app | Paused Dec 7 | S5 |
| Let Him Mansplain | Podcast | $0.50 | ≈$10k / $10.5k | n/s | n/s | n/s / $100 | TT, IG, YT | n/s | ≈$480 left Dec 9 | S5 |
| Ben Lamm / Colossal | Podcast/science | $1.00 | ≈$3.4k / $5k | n/s | n/s | n/s / $150 | TT, IG, YT, X | **Post from an existing account on the topic; new fan pages don't count** | Dec 9 | S5 |
| TJR $100k (Reach) | Lifestyle | $0.50 | $55k / $100k | 1k | ≈$55 | n/s | n/s | n/s | 1 week old | S4 |
| ForgeGUI (BloxClips) | Tech/Roblox | $1.00 | $253.8k / $268.4k | 4.6k | ≈$55 | n/s | n/s | n/s | 7 months old | S4 |
| FR Yomi Denzel | French business | $0.70 | $361.8k / $367.7k | 367 | ≈$986 | n/s | n/s | n/s | 1 year old | S4 |
| BOXABL (Clip Farm) | Business | $1–$2 | $30.5k / $170.1k | 1k | ≈$31 | n/s | n/s | n/s | 4 months old | S4 |
| Samsung Galaxy Foldable (ClippedIn) | Tech | $2.00 | $2.7k / $15k | 57 | ≈$47 | n/s | n/s | n/s | 1 week old | S4 |
| Tom Segura Clips (YMH Studios) | Comedy podcast | $1.00 | $0 / $5k | 0 | n/a | n/s | n/s | n/s | Posted 1 day ago | S4 |
| Polymarket (Mar 2026, archived) | Prediction markets | $0.50 | n/s / $70,000 | n/s | n/s | n/s | n/s | n/s | Cited by NPR | S18 |

Aggregate snapshots (VERIFIED operator data):
- **Nov 12:** 32 open podcast and interview campaigns with ≈$139.5k listed budgets, ≈$96.8k left, and 41.9M views on clips. 28 of the 32 could be joined without applying. (S5)
- **Nov 30:** 705 CPM campaigns with $2.42M listed, of which $1.02M (42%) was spent. (S6)
- **Dec 8:** median remaining budget ≈$1,000 per live campaign; only 58 campaigns had $5k or more left. (S9)

**Login-gated or unavailable:** submission-level leaderboards, per-clip view distributions, approval and rejection rates, and full briefs hosted externally (e.g., reachclipping.com). The Whop docs require login. Hashtag and disclosure rules are mostly inside briefs and were not visible on the public summaries. Content Rewards' guidance says a disclosure should open **every** clip (S7).

---

## 5. Rejections, fraud, disputes, payment risk

**Content Rewards' stated rejection reasons** (VERIFIED, S2, S7):
- wrong platform;
- missing tags, handle, or **FTC disclosure** (valid grounds regardless of the brief);
- reused content (the same final edit in two campaigns, or a swapped competitor logo);
- post edited or deleted after submission;
- unpermitted co-posting (e.g., Instagram Collab);
- a missed brief detail (hook, length, banned element).

Submission-time failures include a post older than 30 minutes, an unlinked account, a duplicate submission, or the wrong campaign (which cannot be re-routed).

**Anti-fraud** (VERIFIED, S7, S12):
- Bought or fake views or engagement, or collusion, means a permanent ban. Related accounts may be considered together.
- Bot score (0–100) is one input. An open botting flag pauses payout, and a human makes the decision.
- Appeals: one per decision. Botting decisions and bans can be appealed within 180 days, rejections within 30. The response target is 10 business days.
- **Rejections by "Verified Organizations" cannot be appealed.**
- A successful appeal pays **only from remaining campaign budget**, so a won appeal on an exhausted campaign may pay nothing (INFERRED from §10.4).
- Liability is capped at the greater of 12 months' fees or $500. Disputes go to AAA arbitration in Delaware.

**Dispute and complaint evidence** (mostly secondary or anecdotal):
- **Brand side:** a SaaS marketer (StreamAlive) reportedly spent about $1,500 for about 845k views and estimated that nearly all were bots. Clips "always get the exact amount of views needed to get the maximum payout", and clips were deleted after the campaign. Reported via FindClout, a competitor; the original post was not found. [UNVERIFIED, S28]
- **Clipper side:**
  - A Trustpilot review reports a $196.63 balance "Upcoming for over a month".
  - A BlackHatWorld post says "take days to approve your clip". [secondhand, S28; links not provided]
  - Mixed Whop agency reviews include "payments delay, delay in everything". [search snippet, S28-adjacent]
- **Industry:**
  - Digiday (Nov 25, 2026) quotes Brian Blum: clipping "doesn't have necessary protections to prevent viewbotting or fraud". The same piece says clipper pay at Clip Tech waits until flagged views are cleared. [VERIFIED S20]
  - Business of TV calls paid clipping "a house of cards". [VERIFIED S22]
- INFERRED: honest clippers bear the cost of fraud through holds, flags, and brands leaving. Fraud also inflates the denominator: botted views consume budget that honest clippers would otherwise earn.

**Platform-policy risk (high relevance for clip-only accounts):**
- **YouTube** (TeamYouTube post, Oct 1, 2026): Shorts recommendations prioritize original content. "Channels identified as mainly reposting other creators' videos will likely see less distribution." Minor or template edits don't count as original. [VERIFIED S40]
- **YouTube's spam policy** names posting the same content across one or more channels; penalties include loss of monetization or termination. [VERIFIED S42] The July 2025 "inauthentic content" rename targets mass-produced or repetitive content. [secondary S57]
- **Instagram** (Apr 30, 2026): accounts that mostly post unoriginal content are not recommended. Adding only a border, watermark, subtitles, or credit is not original; eligibility returns after a rolling 30-day period of original posts. [VERIFIED S39]
- **Instagram's content-protection tool:** rights holders can find matches and hide them or add a credit. [VERIFIED S20]
- **TikTok:** "unoriginal or reused material without anything new" is FYF-ineligible; automation tools or scripts used to bypass systems are banned. [VERIFIED S41]
- **UNKNOWN:** whether platform originality classifiers treat *authorized* podcast clips posted on third-party accounts differently. The policies quoted do not mention licensing exemptions. INFERRED: an AI pipeline producing near-template edits is exactly the pattern these systems target.

---

## 6. Earnings evidence

### 6a. Credible or quasi-independent (journalism)

| Finding | Label / source |
|---|---|
| NPR (May 12, 2026): MLB clips at $1/1k; an AI startup at $25/1k; Polymarket at $0.50/1k with a $70k budget. One 19-year-old clipper says he makes about $4,000/month. Bayraktar runs a 40,000-clipper network (average age 16–24). No failures are reported. | VERIFIED S18; anecdotes are self-reported |
| Bloomberg (Cecilia D'Anastasio, Oct 28, 2025, via Spokesman-Review): Clipping pays $300–$1,500 per 1M views. 23,300 contract editors; about $7.7M in sales that year. One clipper earned $600 on MrBeast clips and paid subcontractors. 520 clippers made 11,000 videos for 430M views (company claim). | VERIFIED S24 |
| Business Insider via Tubefilter (Apr 29, 2026): N3on paid $1.4M to 303 clippers in 5 weeks at $40–$50 per 100k. Top clippers make "$100,000+ each month". No median is given. | VERIFIED S21 |
| Digiday (May 18, 2026): Clipping (the company) sold about $7.7M in 10 months with 20,000+ clippers. Forbes: 1M views costs "$100 to $1,000". | VERIFIED S19 |
| Digiday (Nov 25, 2026): "the age of the clip farm may be over". Platforms are cracking down; creators are bringing clipping in-house (Kai Cenat); agencies are becoming selective. "A quick cut and post won't get you very far." | VERIFIED S20 |
| Forbes (Apr 2026), reportedly: Whop's marketplace paid about $40k/day. | UNVERIFIED secondhand S28 |

### 6b. Operator and vendor data (self-reported, unaudited, but the most granular available)

| Finding | Label / source |
|---|---|
| Typical approved clip ≈$8.26 before fee; bottom quarter ≤$2.19; top quarter ≥$17.80. Typical approved clip ≈6,800 views. Median spend per clipper per campaign ≈$24; typical clipper has about 3 approved clips (Dec 8, 2026, 665 campaigns). | VERIFIED operator S9 |
| Effective $0.65 per 1k tracked views vs a $1.30 advertised median. The top 20 campaigns hold 79% of tracked views at ≈$0.55 per 1k. | VERIFIED operator S11 |
| A typical brand uses ≈$1.08 of budget per 1k views (432 campaigns with ≥50k views, Nov 18). | VERIFIED operator S6 |
| Clipfarm (tool vendor, scraping Content Rewards, Dec 9): $1.58M paid on 317,163 approved clips ≈ $4.98 per approved clip. Average per clipper per campaign ≈$35–$40. Effective $0.52 per 1k. "Typical clip gets a few hundred to a few thousand views." Figures are internally inconsistent. | Vendor, S32 |
| $18M+ paid / 600k+ posters ≈ $30 per poster lifetime (≈$6 per signup). | INFERRED from S10 |

### 6c. Promotional claims (collected, not evidence)
- "People are making $500–$21,000/week" (clippa guide).
- "$3,000/month with OpusClip + Vyro" (OpusClip blog).
- "$30,000 per month" Vyro clippers.
- FORKOFF tiers: a "median full-time solo" clipper at $300–$2,500/month (labelled "estimated").
- "60% of the budget gets taken by 2 people within 24 hours" (single vendor blog).

All PROMOTIONAL or unverified (search results, S30).

### 6d. Failure evidence
- **Budgets drain in days:** WorldsFirstPodcast ($4k) was gone in about 8–9 days. The Laboratory Podcast spent 68% in about 4 days. 2 Bears 1 Cave and Jo Koy were fully spent. [VERIFIED S15, S16, S5]
- **Most clips earn nothing:** clips below the minimum earn $0. Content Rewards' "typical approved clip" metric excludes unapproved and below-minimum clips (survivorship). [VERIFIED mechanics S1; INFERRED bias]
- **Distribution:** "<5% earn >$100/month; ~1% >$1k/month". Anonymous Reddit poster in r/passive_income (Jan 2026) claiming agency interviews; Reddit was not fetchable, so this is cited via FORKOFF. [UNVERIFIED, S30, S31]
- **FORKOFF's own 13-day sprint:** 3,085 clips produced 1.19M views, about 386 views per clip. [Vendor data, S30]
- **Rate floor:** CPMs have been flat at about $1 to $1.35 through November; there is no upward trend evidence for open campaigns. [VERIFIED S6, S10]

**Summary: there is no independent, audited distribution of clipper earnings.** Every source points to a heavily skewed distribution with a median near zero. [INFERRED]

---

## 7. Saturation and competition

- **Clippers per campaign:** podcast campaigns typically show 50–615 creators. Large brand campaigns show 1k–4.6k. Iced Coffee Hour x Greg Lav had 440 creators for 11.5M views. [VERIFIED S4, S5]
- **Agencies and organized networks:** Bayraktar runs 40k clippers, Clipping has 23k, Clipping Culture claims 100k+, N3on about 1,000, MrBeast 1,000+. [VERIFIED/secondary S18, S24, S34, S21] Agencies running many accounts compete directly for the same budget pool. Top clippers run "up to 18 near-identical uploads per day" (Trends.vc). [secondary S34]
- **Budget size vs. participants:** median remaining budget is about $1,000 per live campaign (Dec 8). Total live listed budgets are about $1.4–$1.8M across about 700–770 campaigns. [VERIFIED S9, S6, S32]
- **Money pool vs. headcount:** if Content Rewards pays about $1–1.4M per month (inferred from the Nov snapshot and the unverified Forbes $40k/day), then **$560/month gross would be about 0.04–0.06% of the entire marketplace's monthly payouts.** The number of active monthly posters is UNKNOWN. With 600k+ cumulative posters, even 50k monthly actives would imply a mean of about $20–$28 per active per month. [INFERRED; active count is an ASSUMPTION]
- **Can new entrants still earn?** Yes in principle: there is no follower floor, 85%+ of campaigns are open-join, and new campaigns appear daily, some at $0 spent. Expected value is low unless the accounts produce outlier clips. The first 24–72 hours of a new campaign appear to be the window with remaining budget (INFERRED from S15, S16). Vendor advice says the first 48 hours (PROMOTIONAL).
- **Structural headwinds:**
  - All three platforms are de-prioritizing reposters (S39–S41).
  - X launched native clipping (S25).
  - Creators are moving clipping in-house (S20).
  - TikTok views per video fell about 45–48% in 2026 vs 2025 according to Metricool's 317M-post study (S38).

---

## 8. Cold-start distribution (new short-form accounts)

| Metric | Value | Label / source |
|---|---|---|
| TikTok median views per post (11.4M posts, 150k accounts) | 489 (1 post/week), 506 (2–5/week), 487 (6–10/week), 459 (11+/week). p90: 3,722 / 6,983 / 10,092 / 14,401 | VERIFIED S36 (Buffer, Oct 2025) |
| YouTube Shorts, new channels (367k channels created H1 2025, ≥10 Shorts in 90 days) | Typical first Short 1,362 views at 30 days; 10th Short 1,344 (flat). Per Short: 56.6% reach ≥1k, 20.9% reach ≥10k. Best of the first 10: median 8,832. | VERIFIED S35 (vidIQ, Jul 2026; survivorship-biased upward) |
| Average (mean) views for accounts with <2k followers | TikTok 2,429; Reels 1,484; Shorts ≈1,290 | VERIFIED S37 (Metricool, 6.18M videos; means are inflated by outliers) |
| Average for accounts with 2k–10k followers | TikTok 11,429; Reels 6,635; Shorts 5,466 | VERIFIED S37 |
| TikTok trend | Impressions down 48% and views per video down about 45% in 2026 vs 2025 | VERIFIED S38 |
| New-channel rule of thumb (blog) | 50–500 views per Short in the first 48 hours for channels under 1k subscribers | Secondary blog (search result), low confidence |
| Power law | Buffer's p90/median ratio grows from 7.6x to 31.4x as frequency rises: volume buys more lottery tickets, not a better median. vidIQ's best-of-10 is about 6.5x the typical Short. | VERIFIED S35, S36; INFERRED interpretation |
| Posting frequency norms | Buffer recommends 2–5 posts/week on TikTok, with diminishing per-post lift beyond that. Metricool: 2–4 Shorts/week perform best per post. Instagram: the largest reach lift is going from 1–2 to 3–5 posts/week. | VERIFIED S36; secondary for Metricool and Instagram |
| Spam thresholds | No platform publishes a numeric posts-per-day limit. YouTube treats "excessively posted, repetitive" content as spam. | UNKNOWN numeric; VERIFIED policy S42 |

INFERRED implication: a campaign minimum of about 2,000 views sits **above the median** new-account post on TikTok (about 500) and Shorts (about 1,300). A majority of new-account posts will likely earn $0. My planning estimate for the share of new-account posts clearing about 2,000 views is **15–35%**. This is an ASSUMPTION interpolated from vidIQ's 56.6% at ≥1k and 20.9% at ≥10k, and from Buffer's p90 values.

---

## 9. Alternative monetization comparison

| Model | Price evidence | Human time per month (ASSUMPTION) | Net $/active hour (INFERRED) | Algorithm dependence | Main risk | Sources |
|---|---|---|---|---|---|---|
| **(a) Podcast clipping retainer** | Fame Clips $700/mo for 15 clips ($46/clip), $1,000 for 25, $2,350 for 60. Clip Craft $497/mo for 20. Vidpros $1,000/mo for 20–40. Castos $990/mo. Upwork postings $30–$60/clip or $20–$40/h. Fiverr gigs from $5–$35 (race to the bottom). | One client, 20 clips: about 3–5 h production with AI assistance plus 2–3 h client management. Sales: 10–20 h to land the first client (ASSUMPTION). | $400–$500/mo client at ~7 h/mo ≈ **$50–$70/h** once landed; lower in month 1 because of sales time. | Low (paid per deliverable). Churn if the clips don't grow the show. | Client acquisition; not doable in 30 min/day during the sales phase; churn. | S47–S51 |
| **(b) Performance deal direct with a podcaster** (e.g., small base plus per-view bonus) | Podcasters already pay about $1–$2 per 1k views via Content Rewards (budgets $1k–$17.5k), which shows willingness to pay. Direct deals avoid the 10% fee and the 200–600-clipper scramble. | Similar to (a) plus reporting | Highly variable; between (a) and (c) | Medium to high | Still view-dependent; the podcaster may prefer the marketplace (hundreds of clippers for the same budget). | S5; INFERRED |
| **(c1) Own YouTube Shorts channel ad revenue** | Shorts RPM about $0.07–$0.20 median across niches; US median about $0.33 (AIR, 274 channels). Creator share is 45%. YPP needs 1k subscribers plus 10M Shorts views in 90 days (new applicants from Feb 1, 2027: 1k subscribers plus 20M Shorts views, or 8k watch hours). | n/a | About $0 for the first 6+ months; 1M views/month ≈ $70–$330 *after* YPP | Very high | Cannot qualify early. | S43, S44 |
| **(c2) TikTok Creator Rewards** | Needs 10k followers, 100k views in 30 days, videos ≥1 minute; ads and sponsored content excluded. Third-party RPM estimates $0.40–$1.00. | n/a | About $0 early; **campaign clips are sponsored and therefore excluded** | Very high | Eligibility | Secondary (S45) |
| **(c3) X Original Content Rewards** | Thresholds and rates undisclosed; Premium likely required | n/a | UNKNOWN | High | Opaque | S25, S46 |
| **(d) Short-form editing for an existing web agency's SMB clients** | Listings: $375/mo for 3 reels to $1,000/mo for 8 (freelancer); $600–$1,500/mo retainers; $99/mo bottom-tier subscriptions. Local SMB packages of about $300–$1,000/mo for 4–8 reels if the client supplies footage (INFERRED from listings). | 4–8 reels ≈ 4–8 h including coordination | ≈ **$40–$100/h**; warm leads cut acquisition time | Low | Footage quality depends on the client; scope creep; SMB churn | S52, S53 |
| **Paid clipping campaigns (this study)** | $1.00–$1.50 CPM minus 10% fee | 15–30 h (30–60 min/day) | **−$1 to +$22/h** for pessimistic to moderate scenarios (§10) | Very high | Algorithm, saturation, policy, fraud flags | §10 |

**Ranking by expected profit per active hour, with low algorithm dependence:** (d) ≈ (a) > (b) > paid clipping > (c). INFERRED. The catch with (a) and (d) is upfront sales effort, which a 30–60 min/day budget handles poorly at first. Their advantages: the same AI pipeline serves them, and they pay within weeks regardless of views.

---

## 10. Financial model

### 10a. Inputs with ranges

| Input | Range used | Basis | Label |
|---|---|---|---|
| Advertised CPM | $1.00–$1.50 (podcasts typically $1.00–$1.50) | Content Rewards indices: median $1.25–$1.35; IQR $1–$2 | VERIFIED S5, S6, S11 |
| Creator fee | 10% | Content Rewards Terms §5.1 | VERIFIED S12 |
| Effective spend per 1k tracked views | $0.52–$1.08 (overall $0.65; non-top-20 campaigns $1.02) | Operator and vendor data | VERIFIED S11, S6, S32 |
| Minimum per clip | Median $2–$3, about 2,000 views (1,000–5,000 range) | Content Rewards data | VERIFIED S1, S8, S9 |
| Per-clip cap | Median $175 (IQR $100–$300) | Content Rewards data | VERIFIED S9 |
| Share of new-account posts clearing the minimum | 10%–45% | vidIQ (56.6% ≥1k, 20.9% ≥10k), Buffer (median about 500) | ASSUMPTION/INFERRED |
| Average views on qualifying posts | 3,500–20,000 | Content Rewards' typical approved clip about 6,800 views; long tail | ASSUMPTION anchored on S9 |
| Approval rate | 65%–90% | No published approval rates | ASSUMPTION (UNKNOWN) |
| "Budget still available" factor | 0.75–0.90 | Campaigns drain in days | ASSUMPTION anchored on S15, S16 |
| Posts per day (all platforms) | 4–10 (e.g., 2–3 edits × 3 platforms) | 30–60 min/day at about 5–10 min of human time per post, with AI drafting | ASSUMPTION |
| Accounts | 1 per platform (3 total) | Content Rewards allows 1 account with multiple linked socials; duplicates across own channels risk spam rules | VERIFIED S12, S42; INFERRED |
| Payout delay | First payout about 12 days after submission, plus up to 5 business days to bank. A 30-day earning window means about 4 rounds per clip. | Content Rewards docs | VERIFIED S1, S2 |
| Costs | $30–$60/mo (e.g., OpusClip Starter $15 or Pro $29, LLM API, storage). Electricity negligible. Taxes excluded. | OpusClip pricing (secondary) | VERIFIED-secondary S55; ASSUMPTION |

### 10b. Formulas
- Paid views per post = P(clears minimum) × average views of qualifying posts (capped) × approval rate × budget-available factor
- Monthly paid views V = posts/day × 30 × paid views per post
- Gross = V / 1000 × CPM
- Received = Gross × (1 − 0.10)
- Net = Received − tool costs
- Net $/active hour = Net / (minutes/day × 30 / 60)
- **Break-even paid views** = (Target net + costs) / ((1 − fee) × CPM / 1000)

### 10c. Scenario outputs (steady state, approximately month 2–3; month 1 cash is lower because of the 12–17-day payout lag)

| Scenario | Posts/day | P(clears min) | Avg views of qualifiers | Approval | Budget factor | CPM | Paid views/post | Paid views/mo | Gross/mo | After 10% fee | Costs | **Net/mo** | Min/day | **Net $/h** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pessimistic (≈ population-typical) | 4 | 10% | 3,500 | 65% | 0.75 | $1.00 | 171 | 20,475 | $20 | $18 | $30 | **−$12** | 45 | **−$0.51** |
| Conservative (disciplined new accounts, no breakout) | 6 | 25% | 6,800 | 80% | 0.80 | $1.25 | 1,088 | 195,840 | $245 | $220 | $40 | **$180** | 45 | **$8.01** |
| Moderate (accounts gain traction) | 8 | 35% | 10,000 | 85% | 0.90 | $1.25 | 2,678 | 642,600 | $803 | $723 | $50 | **$673** | 60 | **$22.43** |
| Optimistic (established accounts, regular outliers) | 10 | 45% | 20,000 | 90% | 0.90 | $1.50 | 7,290 | 2,187,000 | $3,281 | $2,952 | $60 | **$2,892** | 60 | **$96.42** |

All scenario inputs are ASSUMPTIONS anchored to the sources in 10a. Calibration check (INFERRED):
- The *conservative* case (about $245 gross) already exceeds the anonymous "<5% of clippers earn >$100/month" claim. It also exceeds the median spend per clipper per campaign (about $24) unless you win in about 10 campaigns a month.
- The *moderate* case requires about 640k paid views/month. That is about 2,700 paid views per post, roughly 2–5x the median new-account post's *total* views.
- The *optimistic* case is a top-percentile outcome.

### 10d. Break-even for $500/month net

| Tool costs | CPM $1.00 | CPM $1.25 | CPM $1.50 | At effective $0.65/1k tracked | At effective $1.02/1k tracked |
|---|---|---|---|---|---|
| $0 | 555,556 paid views | 444,444 | 370,370 | 854,701 tracked | 544,662 tracked |
| $30 | 588,889 | 471,111 | 392,593 | 905,983 | 577,342 |
| $60 | 622,222 | 497,778 | 414,815 | 957,265 | 610,022 |

Per post (at $1.25 CPM, $30 costs):

| Posts/month | Paid views needed per post |
|---|---|
| 120 | ≈3,926 |
| 180 | ≈2,617 |
| 240 | ≈1,963 |
| 300 | ≈1,570 |

Per hour: $500 net requires **$33/h at 30 min/day** (15 h/month) or **$17/h at 60 min/day** (30 h/month). [INFERRED]

---

## 11. Verdict and validation experiment

**Verdict:** Paid clipping is **not a good first *income* strategy** for this person's $500/month net goal at 30–60 min/day, but it is a **good, cheap first *experiment*.** [INFERRED]

Why not as the income plan:
- Break-even needs about 0.45–0.6M paid views per month from new accounts.
- The likely median outcome for new accounts is in the pessimistic-to-conservative band (about −$10 to $180 net).
- The model is fully algorithm-dependent.
- Platform originality policies are tightening against clip-only accounts.
- Budgets get contested by 200–600+ clippers and drain within days.

Why still test it:
- It costs about $0–$30.
- It gives real feedback in 2–3 weeks.
- It produces a public portfolio of clips with view counts, which is the key sales asset for the retainer models (a) and (d).

**Do not build the custom automated pipeline first.** The pipeline only reduces minutes per post. The binding constraint is paid views per post, which tooling cannot fix.

**Fastest, cheapest experiment (21 days, about $0–$30):**
1. **Setup (day 0–1):** one new account each on TikTok, YouTube Shorts, and Instagram (Professional), all in one niche (e.g., business/tech podcasts, where CPMs run about $1.50–$2.00). Link them to Content Rewards.
2. **Production:** use a commercial tool (OpusClip free or Starter at $15, or CapCut) and native posting. No custom code.
3. **Volume:** 2–3 distinct edits per day, each posted to the 3 platforms. That is 6–9 posts per day, about 130–190 posts total.
4. **Campaign choice:** only open-join podcast or business campaigns that are under 72 hours old or have more than 50% of budget left. Read each brief; add a disclosure at the start of every clip and meaningful edits (hook text and context, not just subtitles).
5. **Log per post:** time spent; campaign; views at 24 h, 72 h, and 7 days; cleared minimum (Y/N); approved/rejected and reason; Queued, Arriving, and Received dollars.
6. **In parallel (Track B, about 15 min/day):** make 3 sample clips from public episodes of 15–20 small or mid podcasts, for pitch use only (not posted). Pitch a $300–$500/month, 15–20 clip pilot. Separately, ask the web agency about 3–5 SMB clients who would pay for 4–8 reels per month.

**Go/no-go thresholds** (ASSUMPTIONS derived from the break-even math):

| Metric at day 21 | GO: build the pipeline for clipping | Pivot / no-go |
|---|---|---|
| Approved earnings, week 3 run-rate | ≥$60/week (about 45% of the $130/week target) and rising | <$25/week |
| Share of posts clearing the campaign minimum | ≥30% | <15% |
| Approval rate on submitted posts | ≥75% | <50% |
| Approved $ per active hour | ≥$10/h and rising | <$5/h |
| Received payout to Whop (proves settlement) | ≥1 received | No settlement by day 21 |
| Account health | No restrictions or "unoriginal" flags | Any restriction, originality flag, or bot flag |
| Track B | — | If ≥1 paid pilot at ≥$250/month is signed, prioritize retainers and build the pipeline for client delivery regardless of the Track A result. |

**Decision rule:** build automation only if Track A passes GO **or** Track B lands a client. If both fail, stop. The opportunity cost is low: about 15–20 hours and under $30.

---

## 12. Unknowns

- **Approval and rejection rates**, and the share of submitted clips that clear minimums, platform-wide and for new accounts. Not published.
- **The true distribution of clipper earnings** (median, top-decile share). Only an anonymous Reddit claim and operator aggregates exist.
- **Number of monthly active clippers** on Content Rewards, which is needed to estimate the competitive density per dollar.
- **Platform treatment of authorized clips:** whether YouTube, Instagram, and TikTok originality systems distinguish licensed podcast clips posted by third parties from reposts.
- **Vyro's current minimums and caps** (1,000 vs 5,000 views; the $1,000 cap) and Clipping.io's terms.
- **Whether cross-posting the same edit to TikTok, Instagram, and YouTube within one campaign is allowed** in every brief (likely, since caps are per platform, but brief-dependent).
- **X Original Content Rewards** thresholds and rates.
- **Long-run CPM direction:** flat in Nov 2026; supply growth (AI tools, X native clipping) may push rates down. Agencies say rates are rising for selective, high-quality pages (Digiday).
- **Primary sources not fetched:** Reddit (fetch blocked), the original Business Insider and Forbes articles (not retrieved), the StreamAlive brand post (not found), and the BBC "little to nothing" quote (not found; excluded).
- **Tax treatment and Whop KYC details by country:** not researched in depth.

---

## 13. Sources (all accessed 2026-12-11)

1. Content Rewards, "How Clipping Payouts Work: CPM Math, Caps, Holds and Fees": https://contentrewards.com/articles/clipping-payouts-explained.md
2. Content Rewards FAQs (updated 2026-12-01): https://contentrewards.com/faqs.md
3. Content Rewards homepage (3M+ creators, 200 agencies, $1,000 minimum budget): https://contentrewards.com
4. Content Rewards Discover (public listing): https://contentrewards.com/c/discover
5. Content Rewards, "Podcast Clipping Campaigns" (data Nov 12–Dec 9, 2026): https://contentrewards.com/articles/podcast-clipping-campaigns.md
6. Content Rewards, "Clipping CPM rates, November 2026" (705 campaigns): https://contentrewards.com/articles/clipping-cpm-rates-november-2026
7. Content Rewards, "Why Clips Get Rejected…and How to Appeal" (Nov 9, 2026): https://contentrewards.com/articles/why-clips-get-rejected
8. Content Rewards, "How to start clipping with no followers": https://contentrewards.com/articles/how-to-start-clipping-with-no-followers
9. Content Rewards, "Does Clipping Actually Make Money? Real Pay Data" (Dec 8, 2026): https://contentrewards.com/articles/does-clipping-actually-make-money.md
10. Content Rewards, "Is Clipping Worth It?" ($18M+ paid, 3M signups, 600k posted): https://contentrewards.com/articles/is-clipping-worth-it.md
11. Content Rewards, "How Much Do Clippers Make?" (effective $0.65 per 1k, Nov 27): https://contentrewards.com/articles/how-much-do-clippers-make.md
12. Content Rewards Terms: https://contentrewards.com/terms
13. Content Rewards, "Best Clipping Platforms for Paid Work" (Vyro, Clipster, Kick): https://contentrewards.com/articles/whop-clipping-alternatives.md
14. Content Rewards campaign, Onchain Capital Podcast: https://contentrewards.com/c/campaigns/42dac4c2-b40e-4e6c-9116-3a7d2efa08fd.md
15. Content Rewards campaign, WorldsFirstPodcast (Clip Farm): https://contentrewards.com/c/campaigns/ff5ccfe9-84ea-47a5-a96e-9dd3d2e11aff.md
16. Content Rewards campaign, The Laboratory Podcast (Digital E-Clipz): https://contentrewards.com/c/campaigns/4eaa8d0f-295b-4d10-a713-058cf97624a6.md
17. Content Rewards campaign, Double Coverage x David Benavidez (Reach): https://contentrewards.com/c/campaigns/d0d5cba6-fb08-4a09-adbf-6974753b7a91?group=1
18. NPR (Bobby Allyn), "The clipping economy…" May 12, 2026 (KPBS reprint): https://www.kpbs.org/news/science-technology/2026/05/12/the-clipping-economy-how-short-form-video-clippers-are-overrunning-the-internet
19. Digiday, "The case for and against clipping," May 18, 2026: https://digiday.com/marketing/the-case-for-and-against-clipping/
20. Digiday, "The clipping economy is changing as platforms crack down…," Nov 25, 2026: https://digiday.com/media/the-clipping-economy-is-changing-as-platforms-crack-down-and-creators-seek-control/
21. Tubefilter, "N3on spending millions on clippers," Apr 29, 2026 (citing Business Insider): https://www.tubefilter.com/2026/04/29/n3on-spending-millions-stream-clippers-tiktok-kick/amp/
22. Business of TV, "Clippers and view botting," Apr 15, 2026: https://businessoftv.substack.com/p/clippers-and-view-botting-big-social
23. Streams Charts, "Manufactured virality," May 21, 2026: https://streamscharts.com/news/manufactured-virality-how-paid-clipping-networks-became-streamer-marketings-hidden-engine
24. Bloomberg (Cecilia D'Anastasio) via Spokesman-Review, "Paid armies of 'clippers'…," Oct 28, 2025: https://www.spokesman.com/stories/2025/oct/28/paid-armies-of-clippers-boost-internet-stars-like-
25. TechCrunch, "X launches its own clipping feature," Nov 10, 2026: https://techcrunch.com/2026/11/10/x-launches-its-own-clipping-feature-to-spur-influencer-engagement/
26. Vyro homepage: https://vyro.com
27. ClipSpeedAI, "Get Paid to Clip" (vendor; PROMOTIONAL context): https://www.clipspeed.ai/blog/get-paid-to-clip.html
28. FindClout, "Whop Content Rewards Complaints (2026)" (competitor): https://findclout.com/blog/content-rewards-complaints
29. FindClout, "Highest Paying Clipping Platforms" (competitor): https://findclout.com/blog/highest-paying-clipping-platforms
30. FORKOFF, "How Much Do Clippers Earn in 2026" (agency): https://forkoff.xyz/blog/clipping/how-much-do-clippers-earn-2026
31. Reddit r/passive_income, "Video clipping isn't profitable…" (not fetchable; cited via S30): https://www.reddit.com/r/passive_income/comments/1qf1hjj/video_clipping_isnt_profitable_as_social_media/
32. Clipfarm, "How much do clippers make? Real numbers from 380,000 paid clips" (vendor): https://clipfarm.tv/guides/how-much-do-clippers-make
33. Distributed, "Does clipping actually make money?" (vendor): https://www.distributed.gg/answers/does-clipping-make-money
34. Trends.vc Report #0168, "Clipping Businesses": https://trends.vc/clipping-businesses-pay-per-view-distribution-clip-armies-view-verification/
35. vidIQ Research, "YouTube First 10 Videos Study," Jul 2026: https://vidiq.com/research/youtube-first-10-videos-study/
36. Buffer, "How Often Should You Post on TikTok" (11.4M posts): https://buffer.com/resources/how-often-should-you-post-on-tiktok/
37. Merca2.0 on Metricool Short Video Report 2026 (6.18M videos): https://www.merca20.com/tiktok-is-the-best-platform-for-starting-from-scratch-small-accounts-get-nearly-2500-views-per-video/
38. Tubefilter, "Impressions fell 48% on TikTok in 2026," Dec 2, 2026: https://tubefilter.com/2026/12/02/impressions-fell-48-on-tiktok-in-2026-it-still-beat-out-every-other-platform/
39. Instagram Creators blog, "Rewarding original creators on Instagram," Apr 30, 2026: https://creators.instagram.com/blog/rewarding-original-creators-on-instagram
40. PPC Land, "Re-uploaded Shorts lose reach as YouTube favours original clips" (TeamYouTube post, Oct 1, 2026): https://ppc.land/re-uploaded-shorts-lose-reach-as-youtube-favours-original-clips/
41. TikTok Community Guidelines, Integrity and Authenticity: https://www.tiktok.com/community-guidelines/en/integrity-authenticity/
42. YouTube Spam, deceptive practices and scams policies: https://support.google.com/youtube/answer/2801973
43. Google blog, "New opportunities to earn and changes to the YouTube Partner Program," Aug 11, 2026: https://blog.google/intl/en-mena/product-updates/connect-communicate/new-opportunities-to-earn-and-changes-to-the-youtube-partner-program/
44. AIR Media-Tech, "YouTube Shorts RPM vs long-form" (274 channels): https://air.io/en/air-data-findings/youtube-shorts-rpm-vs-long-form-how-much-do-shorts-earn-in-2026
45. TikTok Creator Rewards requirements (secondary guide; official page not fetched): https://ttcalculator.net/learn/creator-rewards-program/
46. X Help, Creator Revenue Sharing / Original Content Rewards: https://help.x.com/en/using-x/creator-revenue-sharing and https://help.x.com/en/using-x/original-content-rewards
47. Vidpros, "Podcast Clipping Agency Playbook," Nov 28, 2026 (vendor): https://vidpros.com/clipping-agency/
48. Fame Clips pricing (Futurepedia listing; search snippet): https://www.futurepedia.io/tool/fame-clips
49. Clip Craft agency, Podcast Repurposing Plan ($497 for 20 clips; search snippet): https://whop.com/joined/clip-craft-agency-5290/products/podcast-repurposing-plan/
50. Castos Short Clips service: https://castos.com/services/short-clips/
51. Upwork posting, "Video Editor for Interview Podcast + Social Clips" (search snippet): https://www.upwork.com/freelance-jobs/apply/Video-Editor-for-Interview-Podcast-Social-Clips-Ongoing_~022066105456723709633/ ; Fiverr podcast-shorts category: https://block.fiverr.com/gigs/podcast-shorts
52. Contra, monthly Instagram video edit for local businesses (search snippet): https://contra.com/s/qrsRvBBP-monthly-instagram-video-edit-for-local-businesses
53. ManyPixels, "Video editing rates in 2026" (search snippet): https://www.manypixels.co/blog/get-a-designer/video-editing-rates
54. ZipRecruiter, Podcast Editing pay (search snippet): https://www.ziprecruiter.com/Jobs/Podcast-Editing
55. Castmagic, "OpusClip Pricing 2026" (secondary): https://www.castmagic.io/blog/opus-clip-pricing
56. ClipSpeed AI clipping statistics (time per clip; vendor): https://www.clipspeed.ai/ai-clipping-statistics/
57. Social Media Today, "YouTube clarifies monetization update" (Jul 2025): https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/
58. FTC Endorsement Guides: https://ftc.gov/endorsementguides
