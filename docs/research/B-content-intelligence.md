# B — Content Intelligence: Selecting Engaging Short-Form Moments from Long-Form Podcasts

Research date: 2026-12-11. Scope: evidence-grounded clip selection for a solo-developer, mostly-automated clipping pipeline (authorized long-form → YouTube Shorts / TikTok / Instagram Reels, paid per 1K views). Research only; nothing was installed or run except a self-written power-calculation script (Python stdlib) in the scratchpad.

Labels: **VERIFIED** (checked against the cited page in this session), **INFERRED** (reasoned from verified facts or from secondary sources), **ASSUMPTION** (judgment call, must be validated), **UNKNOWN** (could not establish). Source numbers in [brackets] refer to the Sources list at the end.

---

## 1. Summary (≤15 bullets)

1. **Content alone predicts popularity weakly.** In the SMP Challenge 2025 video-track winner, removing the video embedding barely moved error (MAPE 0.1754 → 0.1818) while removing user-profile features nearly doubled it (→ 0.3010) [44]. Martin et al. found that even with user, content and past-performance data, models explain under half the variance in cascade size [42]. A 2026 study of ~10K TikTok videos, with 77 LLM-coded content variables, found only "modest but consistent gains over account-size and video-age baselines", and most variables had no association with success [51]. VERIFIED.
2. **Prompted LLMs are barely better than chance at picking winners.** On Upworthy headline A/B tests, GPT-4 picked the top-CTR headline 37.85% of the time against 33.02% for random, rising to 39.96% with in-context examples. Fine-tuned or embedding models reached about 46–47% [53]. VERIFIED. Treat any LLM "virality score" as a weak ranking prior, never as a prediction.
3. **LLMs are good at the comprehension part of clip selection.** Spotify had Gemini 1.5 Pro pick podcast preview segments with one structured prompt. In blind pairwise evaluation the LLM previews were better or equal 81.09% of the time and strictly better 54.2%, and an online A/B test raised per-user evaluation time by 4.6% [54]. VERIFIED. LLMs reliably screen out clips that need context, lack a payoff or ramble. They do not reliably pick the hit.
4. **The platforms instrument the opening seconds, which is the evidence base for hooks.** YouTube Studio shows "viewed vs. swiped away" for Shorts [11]. Instagram's API exposes `reels_skip_rate`, the share of initial views that skipped within the first 3 seconds [22]. Mosseri named watch time, likes and sends as the top 3 signals: likes matter slightly more for followers, sends slightly more for non-followers [24]. VERIFIED.
5. **Originality policies cap reach for clip accounts regardless of selection quality.** Since 2026-04-30 Instagram has not recommended accounts that mostly share content they did not create or "meaningfully transform" to non-followers [25]. TikTok makes unoriginal content with no new creative changes ineligible for the For You feed [20]. YouTube's reused-content rule requires a "meaningful difference" from the source [14]. VERIFIED (TikTok's current text may have been condensed in 2025, INFERRED).
6. **YouTube Data API quotas changed in 2026.** The default is still 10,000 units/day. Since 2026-06-01, `search.list` and `videos.insert` each have their own bucket (search: 100/day by default). `videos.list`, `channels.list` and `playlistItems.list` cost 1 unit each. A new `videos.batchGetStats` takes 50 IDs per call in its own bucket of 10,000 calls/day [1][2][3]. VERIFIED. Tracking 300 channels costs about 600 units/day.
7. **YouTube's policies restrict competitor analytics.** Non-authorized data, including statistics, may be stored for at most 30 days [4]. Data from different content owners must not be aggregated [4]. The compliance guide lists "calculate and assign custom 'scores' to channels based on … averages or ratios" and ranking views across channels as not allowed unless you are approved under the 2026 Derived Metrics policy, which then permits custom scores and 36-month storage [5][6]. VERIFIED. An outlier score on competitor channels is therefore policy-gray without that approval.
8. **No compliant route to competitor TikTok data.** The Research API is limited to academic and non-profit researchers [15]. The Display API covers the authorizing user's own videos [16][17]. Competitor TikTok data needs scraping or a vendor (Apify about $1.5–10 per 1K results [28]), which means ToS risk. Instagram Business Discovery does return like, comment and view counts for other professional accounts [21]. VERIFIED.
9. **How outlier tools compute scores.** vidIQ divides a video's views by the "channel's average views within a similar timeframe" [30]. ViewStats compares against the "channel average at that point in time" [31]. Vamos uses the channel median with at least 10 posts [34]. 1of10, OutlierKit and Nexlev publish no formula (UNKNOWN). The recommended formula (section 3) is a robust within-channel log z-score with an explicit flop class and matched controls.
10. **Commercial "virality scores" are unvalidated.** OpusClip's score has four factors (hook, flow, value, trend) scored 0–99 with no published weights or validation [36]. Its blog claims training on "hundreds of thousands of (clip, performance) pairs" and gives a "70+ ≈ 75% above-median" example, presented as an example, not a result [37]. No independent study links any vendor score to real views (UNKNOWN / none found).
11. **LLM-judge design evidence:**
    - Pairwise comparison matches humans better than absolute scores [58].
    - Swapping candidate order can flip verdicts; Vicuna "beat" ChatGPT on 66 of 80 queries through ordering alone [57].
    - A panel of three diverse smaller models beats a single GPT-4 judge at under one-seventh the cost [59].
    - Multi-agent debate does not reliably beat self-consistency [60].
    - Persona prompts give no gain or small losses on objective tasks [61].
    - LLMs lag humans on humor [63] and correlate near zero with experts on creative quality [64].

    VERIFIED.
12. **Recommended pipeline:** high-recall candidate generation → deterministic and LLM hard gates → one structured rubric pass (sampled several times) → a pairwise Swiss tournament with both orders and a 2-model jury → a "cold viewer" critic that sees only the clip → a diversity-constrained portfolio with a 20% exploration slice → a short human gate.
13. **Statistics at 150–300 clips (ASSUMPTION: log-normal views, σ = 1.0–1.5):**
    - Two arms of 75 each detect about a 1.6–2.0× difference in median views.
    - Six pattern types at 300 clips detect about 1.5–1.9× (one type vs the rest) and about 1.75–2.3× (type vs type).
    - A Spearman correlation between LLM score and views is detectable only if r ≥ about 0.20 at n = 200.
    - Fine-grained hook taxonomies are untestable at this n.
14. **Gold set for testing before publishing:** the creator's own already-posted Shorts. They are public through the API and carry outcomes. Use them for a within-channel pairwise backtest of the scorer, a recall test against the creator's chosen moments, and blind owner A/B ratings against random gated candidates and a commercial tool's picks.
15. **Honest bottom line:** an LLM pipeline can reliably find watchable, self-contained candidates. It cannot reliably rank the hits. Humor, visual moments, timing and audio energy are systematic blind spots in transcript-first pipelines. A human is unavoidable for permissions and campaign rules, a 5–10 minute per-episode review of the opening seconds, and interpreting the learning loop.

---

## 2. Data availability matrix

| Platform | Data | Access method | Cost | ToS / compliance risk | Status |
|---|---|---|---|---|---|
| YouTube | Public video stats: `viewCount`, `likeCount`, `commentCount`; `contentDetails.duration`; `snippet.publishedAt` | Data API v3 `videos.list` (1 unit per call, up to 50 IDs) or `videos.batchGetStats` (1 unit in its own bucket; 10,000 calls/day and 600/min default; 50 IDs; API key works for public videos; `viewCount` includes TV co-views) [1][3] | Free | Low for collection. Non-authorized data must be refreshed or deleted within 30 days (III.E.4.d) [4] | VERIFIED |
| YouTube | Channel stats: `subscriberCount` (rounded down to 3 significant figures above 1K; can be hidden), `videoCount`, `viewCount`; uploads playlist ID | `channels.list` (1 unit) [1] | Free | Low | VERIFIED (rounding INFERRED from a third-party help page) |
| YouTube | List a channel's uploads | `playlistItems.list` on `contentDetails.relatedPlaylists.uploads` (1 unit per 50 items) [1] | Free | Low | VERIFIED |
| YouTube | Keyword discovery | `search.list`. Since 2026-06-01 it has its own quota bucket, default 100/day [1][2] | Free | Low. Use sparingly | VERIFIED (older pages still say 100 units per call in the shared bucket; the current page says its own bucket) |
| YouTube | Is it a Short? | No official flag. Shorts are vertical or square uploads of 3 minutes or less since 2024-10-15 [8]. Heuristics: duration ≤ 180 s; membership in the undocumented `UUSH…` playlist (channel ID with `UC` replaced by `UUSH`; `UULF` for long-form); or checking whether `youtube.com/shorts/{id}` redirects (a non-API page request, so ToS-gray) | Free | `UUSH` is unofficial and may break; the redirect check is automated page access | INFERRED (community sources) |
| YouTube | Shorts "viewed vs swiped away", engaged views, retention curve (`audienceWatchRatio`, `relativeRetentionPerformance` by `elapsedVideoTimeRatio`; one video per query) | YouTube Analytics API with channel-owner OAuth [7]. Available for **your own clip channels** and, with consent, for **the creator's channel** | Free | Low (authorized data). Statistics can be kept beyond 30 days if authorization is re-checked every 30 days (III.E.4.b) [4] | VERIFIED (whether the Shorts swipe metric is exposed in the API: UNKNOWN; it is visible in Studio [11]) |
| YouTube | Derived competitor metrics (outlier scores, rankings across channels), long-term storage | Only after approval under the Derived Metrics policy (Analytics & Reporting use case via the quota-extension/audit form). Approval allows custom scores and leaderboards, with statistics and derived metrics stored up to 36 months [6] | Free, but needs an audit | **Medium–High without approval.** The guide says not to "calculate and assign custom 'scores'…" or "gamify … ranking or tracking views between different channels" [5]. III.E.2 bans aggregating across content owners [4] | VERIFIED |
| YouTube | "Most replayed" heatmap; scraping with yt-dlp | Scraping (e.g., `wynandw87/claude-code-youtube-mcp`, `reverse-niche` via yt-dlp) | Free | YouTube ToS bans access by "automated means (such as robots, botnets or scrapers)" without permission [13]. Practical risk: IP or account blocks; legal risk at small scale INFERRED low–medium | VERIFIED (ToS text) |
| TikTok | Organic public data on other accounts | Research API: academic institutions (US/EEA/UK/CH/CA) and some non-profits only; must be "independent of commercial interests"; not-for-profit, public-interest research [15] | — | **Not eligible** for a commercial clipper | VERIFIED |
| TikTok | Your own videos: `view_count`, `like_count`, `comment_count`, `share_count`, `duration`, `create_time` | Display API v2 (`video.list` scope, user OAuth) [16][17] | Free | Low | VERIFIED (field list); "own videos only" INFERRED from the OAuth flow |
| TikTok | Ads / commercial content | Commercial Content API (ad transparency; application reviewed) [18] | Free | Not organic data, so not useful for clip selection | INFERRED |
| TikTok | Competitor organic stats | Vendors/scrapers: Apify actors about $1.50–$10 per 1K results depending on actor and plan [28]; EnsembleData about $100–$1,400/month for 1.5K–50K units/day per third-party listings [29] | $ | Scraping still violates platform terms, the vendor just carries it for you; account-level risk to you is low, data reliability medium | Prices INFERRED (third-party/store snippets) |
| Instagram | Other professional accounts' media: `like_count`, `comments_count`, `view_count` (organic and paid; since 2026-04 includes crossposted Facebook views); `followers_count`, `media_count` | Graph API Business Discovery via your own IG professional account and a Meta app [21][23] | Free | Low–Medium. Age-gated accounts excluded; like counts omitted when hidden; returned media cannot be read directly | VERIFIED. App-review needs for production: UNKNOWN |
| Instagram | Your own Reels insights: `views`, `reach`, `likes`, `comments`, `shares`, `saved`, `ig_reels_avg_watch_time`, `ig_reels_video_view_total_time`, `reels_skip_rate` (first-3-second skip share; marked "in development") | Instagram Insights API (`instagram_business_manage_insights` or equivalent) [22] | Free | Low. Up to 48 h delay; stored up to 2 years | VERIFIED |
| Cross-platform | Outlier lists from commercial tools | 1of10 (Pro about $69/mo billed yearly or $89 monthly, with "MCP and API access" [32]); vidIQ Outliers including a Shorts tab [30]; ViewStats Pro about $49.99/mo (third-party figure) | $ | Their compliance is their problem; you only consume insights. Avoid bulk-exporting their data against their ToS | VERIFIED (1of10 page; pricing text partly garbled) |
| Legal background | Logged-out scraping of public data | *Meta v. Bright Data* (N.D. Cal., Jan 2024): Meta's terms did not cover logged-out scraping of public data; Meta later dropped the suit [26][27] | — | A single district-court ruling; logged-in scraping, copyright and privacy remain risks. Not legal advice | VERIFIED (news) |

**Conclusion: what you can realistically and compliantly get**
- **Fully compliant:**
  - Your own outcomes on all three platforms: YouTube Analytics, TikTok Display API, IG Insights.
  - The source creator's public YouTube stats and, with consent, the creator's retention curves.
  - Public competitor YouTube stats, collected and kept for 30 days or less.
  - Instagram Business Discovery stats on other professional accounts.
- **Gray:** computing and storing outlier scores on competitor YouTube channels without Derived Metrics approval. Mitigations:
  - (a) apply for the Analytics & Reporting amendment [6];
  - (b) keep computations ephemeral (30 days or less) and internal, accepting residual policy risk (ASSUMPTION: enforcement against a private script is unlikely, but the policy text applies to any API client);
  - (c) consume outlier lists from licensed tools (1of10/vidIQ) instead of recomputing them.
- **Not compliant without a vendor or scraping:** competitor TikTok organic data, and YouTube "most replayed" heatmaps.

---

## 3. Outlier methodology

### 3.1 How existing tools do it

| Tool | Documented method | Source | Status |
|---|---|---|---|
| vidIQ | "Compares the video's view count to the channel's average views within a similar timeframe." 10,000 views on a 1,000-average channel scores 10×. Bands: <2 / 2–5 / 5–10 / >10. Mean vs median, window and minimum sample not stated | [30] | VERIFIED |
| ViewStats | "how many more views this video got compared to the channel average at that point in time" (age-matched; implies they store view-history snapshots). Third parties say the previous 9 or 10 uploads | [31] | VERIFIED (official); window INFERRED |
| Vamos | Channel's own median; score shown only once the creator has at least 10 posts | [34] | VERIFIED |
| 1of10 | "videos that perform 10x to 100x better than a channel's average"; no formula | [32] | UNKNOWN |
| OutlierKit | "average performance over recent uploads"; N, mean vs median and age handling not stated | [33] | UNKNOWN details |
| Nexlev | "normalizes view counts against channel averages" (competitor's description only) | [35] | UNKNOWN |
| `reverse-niche` skill (read in full) | `x_med = views ÷ channel median`; excludes videos under 7 days and sponsored videos from the baseline; OUTLIER ≥ 3×, FLOP ≤ 0.3×; needs ≥ 10 settled videos; flags "mean ≥ 5× median"; fatigue check (newest-10 median vs channel median) | GitHub `jutsuhq/reverse-niche-skill` | VERIFIED (read SKILL.md and grepped the script) |
| `kirbah/mcp-youtube` | views vs **subscribers** (STRONG if views > 3× subscribers); stores data in MongoDB | README | VERIFIED (README only) |

**Common weaknesses:**
- Mean baselines are inflated by single hits.
- No age normalization without history snapshots.
- No variance normalization: a 3× on a volatile channel is not a 3× on a stable one.
- Shorts and long-form are mixed.
- Flops are ignored (survivorship bias).
- Subscriber-based ratios work poorly for Shorts, whose views are largely non-subscriber.

### 3.2 Proposed formula: Robust Within-Channel Log-Z (RWLZ), YouTube Data API only

**Inputs per tracked channel `c` (daily, about 2 units/channel/day):**
- `channels.list` → uploads playlist ID.
- `playlistItems.list` (latest 50).
- `videos.list` or `batchGetStats` for `statistics`, `contentDetails.duration`, `snippet.publishedAt` and `liveStreamingDetails`.

**Steps:**

1. **Format `f`.**
   - SHORT if duration ≤ 60 s.
   - If 61–180 s, SHORT only if the video appears in the channel's `UUSH` playlist (undocumented); otherwise mark AMBIGUOUS and exclude.
   - LONG if longer than 180 s.
   - Exclude live and premieres. Never pool formats.
2. **View-count regime.** Shorts views changed definition on 2025-03-31 (starts and replays) [10]. All formats count from the first frame from 2026-08-24 [9]. Co-views are included from 2026-11-16 [2]. Restrict Shorts baselines to videos published on or after 2025-03-31, and record the regime as a covariate. Whether historical counts were restated: UNKNOWN.
3. **Settled filter.** Score only videos with age `a ≥ A_min(f)`: Shorts 7 days, long-form 28 days (ASSUMPTION; calibrate from your own clips' snapshot curves). Younger videos get the early-velocity score in step 9.
4. **Baseline set `B(v)`.**
   - Up to N = 30 same-format, settled, non-live uploads of the same channel, nearest in publish date to `v` (before and after).
   - Exclude `v` itself, videos older than 365 days, and anything flagged as sponsored or collab.
   - Requires `n = |B| ≥ 10`, otherwise output `INSUFFICIENT`.
5. **Robust location and scale on log views.**
   - `y = ln(1 + views)`, `m = median(y_B)`, `s = 1.4826 · MAD(y_B)`.
   - Shrink the scale toward a pooled prior: `s̃ = sqrt((n·s² + k·s0²)/(n + k))`, with `k = 5` and `s0` = the median `s` across all tracked channels of format `f`. Floor `s̃ ≥ 0.3`.
6. **Optional age adjustment** (only if you have estimated it): `Δage = b_f · (ln a_v − median(ln a_B))`.
   - `b_f` is the pooled elasticity of log views on log age between day 7 and day 60, fitted by Theil–Sen on your own 30-day snapshot panel.
   - Default `b_f = 0`.
7. **Scores.**
   - `z_v = (y_v − m − Δage) / s̃`, the comparable-across-channels score.
   - `x_v = exp(y_v − m − Δage)`, the human-readable "× median" multiplier.
   - Small-sample shrinkage for cross-channel ranking: `z*_v = z_v · n/(n + 5)`.
8. **Labels.**
   - `OUTLIER` if z ≥ 2 and x ≥ 3.
   - `STRONG` if z ≥ 3.
   - `FLOP` if z ≤ −1 and x ≤ 0.5.
   - Otherwise `TYPICAL`.
   - Report `n`, `m` and `s̃` alongside every score.
9. **Early-velocity variant** for videos younger than `A_min`. Poll every tracked video daily and keep at most 30 days of snapshots (policy). Compare `ln(views at age t)` against the channel's same-format videos observed at the same age `t`, using the same robust z. Rationale: early and later log popularity are strongly correlated (Szabo & Huberman report log-linear early-to-late relationships [66]; INFERRED for Shorts).

**Survivorship controls (mandatory):**
- **Matched triplets.** Every studied OUTLIER is paired with one FLOP and one TYPICAL from the same channel, the same format and the nearest publish date. Pattern analysis compares the three, never only winners.
- **Hit rates, not counts.** Report `P(OUTLIER | pattern)` against the base rate, not "N outliers had pattern X".
- **Rule-based channel sampling.** Choose channels by a fixed rule (e.g., every channel surfaced by N niche queries with ≥ 10 Shorts in the last 90 days), not "famous clip channels". This keeps failures in the sample.
- **Recipe vs luck.** A pattern counts as a lead only if it reaches ≥ 3× at least twice, on one channel or across two (borrowed from `reverse-niche`).

**Diagnostic.** For log-normal views, mean/median = exp(σ²/2): 1.65 at σ = 1, 3.1 at σ = 1.5, 7.4 at σ = 2. Computing mean/median per channel estimates σ, which feeds the power calculations in section 9.

**Compliance note.** Steps 5–8 produce a "custom score" from ratios of API data. That is permitted only under Derived Metrics approval [5][6]. Keep the scores internal, keep raw statistics for 30 days or less, or apply for approval (section 2).

---

## 4. Evidence on short-form performance drivers

### 4.1 Official platform statements

**YouTube**
- Shorts views count every start or replay with no minimum watch time since 2025-03-31. The old definition survives as "engaged views" [10].
- Since 2026-08-24, views count from the first frame across all formats. The post says there is "no change to recommendations", and most analytics (CTR, AVD, retention) stay anchored on engaged views [9]. VERIFIED.
- Studio shows "Viewed vs. swiped away" for Shorts [11]. VERIFIED.
- Todd Sherman (Shorts product lead, 2023) [12]. VERIFIED (2023, may be dated):
  - Shorts recommendation favors variety because viewers swipe without choosing.
  - The system looks for a "seed audience".
  - Time of day is not worth optimizing except for news.
  - Deleting and reposting can be seen as spam.
  - "Quality over quantity."
- Shorts can be up to 3 minutes since 2024-10-15 [8]. VERIFIED.
- YPP reused content is allowed only with a "meaningful difference"; the 2025 "inauthentic content" rename targets mass-produced and repetitive uploads [14]. VERIFIED.

**TikTok**
- Recommendations weigh user interactions (likes, shares, comments, follows), video information (captions, sounds, hashtags) and device/account settings, "weighted based on their value to a user" [19]. VERIFIED (2020 post).
- "Whether a user finishes watching" as a strong signal comes from press reports of TikTok's statements: INFERRED.
- Unoriginal or reproduced content without new creative changes is FYF-ineligible [20]. VERIFIED (page dated 2024).

**Instagram**
- Mosseri (Jan 2025): "The top three signals that matter most for ranking are watch time, likes and sends." Likes are slightly more important for connected reach, sends for unconnected reach. Track average watch time, likes per reach and sends per reach [24]. VERIFIED.
- Aggregator accounts lose non-follower recommendations, evaluated over a month of posting, extended app-wide on 2026-04-30 [25]. VERIFIED (news).
- The API's `reels_skip_rate` covers the first 3 seconds [22]. VERIFIED.

**What this supports (INFERRED):**
1. The first ~3 seconds are explicitly measured by YouTube and Instagram, so "start on the strongest line" is grounded, not folklore.
2. Watch-through and share/send behavior are the outcome levers, which favors short, complete, quotable or "send-to-a-friend" moments.
3. Transformation (captions, hook text, framing, edits) is a reach precondition for clip accounts on Instagram and TikTok.

**Not supported by official sources:** specific test-batch sizes (e.g., "TikTok tests each video on 200–500 viewers"), exact thresholds, and fixed signal weights. Treat these as folklore.

### 4.2 Academic evidence on predictability

| Study | Setting | Result | What it implies |
|---|---|---|---|
| Salganik, Dodds & Watts 2006 (MusicLab) [43] | 14,341 participants, parallel "worlds" | Social influence increases inequality **and unpredictability**; unpredictability "cannot be eliminated simply by knowing more about the songs" | A structural ceiling on prediction |
| Martin, Hofman, Sharma, Anderson, Watts 2016 [42] | Twitter cascades | Best models with user, content and past-performance features explain **< 50%** of variance; theoretical bounds are well below determinism | Even rich data leaves most variance unexplained |
| SMP Challenge 2025 video winner (MVP) [44] | 6,000 posts, 4,500 users | MAPE 0.1754. Without video embedding 0.1818; without text embedding 0.1810; **without user profile 0.3010**. Top features are account-level | Account and context dominate content |
| M3TR (MM 2026) [46] | MicroLens-100k and INFORMS 2024 | Best SRC 0.559 (MicroLens) and 0.433 (INFORMS); baselines 0.35–0.50. Uses temporal and user-feedback signals, not content only | Ranking correlation around 0.4–0.56 even with rich signals |
| LLMs as video popularity predictors (ACL Findings 2025) [49] | 13,639 "popular" (trending) videos; VLM frame descriptions, titles and captions into an LLM | 82% accuracy zero-shot vs 80% supervised; 85.5% combined. Task is defined among already-popular videos | Not a test of picking hits from ordinary candidates |
| "Understanding Virality" rubric/VLM (Dec 2025) [50] | 11K manually curated edutainment Shorts | Gemini descriptors + XGBoost: Spearman 0.71, pairwise 76.3%. Out-of-domain (400 Reels): pairwise 64%. **Target is a normalized likes/views engagement measure, defined inconsistently in the paper.** The VLM-as-judge score was **not validated** | Engagement *rate* is more content-driven than reach. Supervised models still need labeled data |
| Paekivi & Karjus 2026 [51] | ~10K Estonian brand TikToks; 77 LLM-coded narrative/rhetoric variables | "Modest but consistent gains over account-size and video-age baselines"; most variables **not** associated with success | Rich LLM content coding adds a little |
| LOLA (Marketing Science 2025) [53] | 17K Upworthy headline A/B tests | Picking the top-CTR headline: random 33.02%, GPT-4 zero-shot 37.85%, GPT-4 in-context 39.96%, embeddings + linear regression 46.28%, LoRA Llama-3-8B 46.86% | Prompted LLMs are near chance; training on outcomes helps |
| OpusClip "13.5M clips" (vendor, 2026) [38] | Vendor data plus 1,449 scraped TikToks | Viral-tier median length 41 s vs 50 s overall; burned captions on 80% of viral-tier clips; "#fyp" tag correlated with 2.2× median views (author: "correlation, not causation"); no account-size controls | Shows how confounded "what works" stats are. Do not use as causal evidence |

**Implication for an LLM "virality score" (INFERRED):**
- Expect, at best, a weak positive correlation with log views for clips from the same account (ASSUMPTION: r ≈ 0.1–0.3). Larger effects come from account state, platform distribution randomness and source/guest popularity.
- An LLM score is useful to (a) filter out bad candidates and (b) order candidates within an episode.
- It is not useful as a probability of virality or for comparing across sources.
- It must be calibrated on your own outcomes, and a fine-tuned or embedding model on your outcomes will eventually beat prompting (LOLA [53]), but only after hundreds of labeled clips.

---

## 5. Commercial tool methods

| Tool | Documented method | Independent validation |
|---|---|---|
| OpusClip (ClipAnything, Virality Score) | Score 0–99 from four questions: **Hook** (does the intro grab attention and relate to the topic), **Flow** (logical progression with a satisfying conclusion), **Value** (useful or emotionally resonant), **Trend** (fits current trends). ClipAnything also checks relevance to the user's prompt. Pro/Starter only; "a prediction … not a guarantee" [36]. Blog: trained on "hundreds of thousands of (clip, performance) pairs" (elsewhere "millions of data points"), "calibrated to predict above-median performance"; "70+ predicts above-median ~75% of the time on talking-head content", introduced with "e.g." [37] | **None found.** One single-creator review (21 clips) found the ranking sensible but called view prediction "unproven" (search snippet, not fetched) [40]. VERIFIED that no formula, weights or test data are published |
| Vizard | "identifies … the most engaging segments based on sentiment, pacing, and storytelling"; v2 shows "reasoning" across dimensions [39] | None found |
| Klap / Munch / Submagic | Marketing only ("trend-aware", "finds your best moments"). Munch explains why each clip was chosen (competitor's page) [41] | None found. UNKNOWN methods |
| WayinVideo (aside) | Score described as "a recommendation signal, not a promise" | None |

**Takeaway.** Vendors converge on the same rubric dimensions the open-source skills use: hook, standalone flow, payoff/value, trend fit. That convergence is not evidence the dimensions predict views. The vendors' one advantage is outcome data from many clips; even so, OpusClip itself advises using the score to sort, not to pick winners. ASSUMPTION: commercial picks are a useful **comparison arm** in pre-publication tests (section 10), not ground truth.

---

## 6. LLM-as-judge evidence and recommended selection pipeline

### 6.1 Evidence

| Issue | Evidence | Design consequence |
|---|---|---|
| Agreement with humans | GPT-4 judges reach >80% agreement with human preferences on chat answers, the same as human–human agreement [56] | Fine for "is this clip coherent, standalone, on-point" |
| Position bias | Swapping order changed verdicts; Vicuna could "beat" ChatGPT on 66/80 queries. Fixes: produce evidence before the verdict, and average over both orders [57]. Systematic study of position bias [62]. A 2026 report says it is negligible in current models (search snippet only, INFERRED) | Run every pairwise comparison in both orders; call disagreements ties. It is cheap insurance |
| Verbosity / self-enhancement bias | Documented in [56] | Normalize candidates to comparable lengths before pairing. Do not let the generating model be the only judge |
| Pointwise vs pairwise | Score-based evaluators diverge from human score distributions and calibration does not fix it; pairwise ranking (PairS) aligns better [58] | Use absolute rubric scores only for coarse filtering. Rank finalists pairwise |
| Score heaping and spread | The mean of the judgment distribution beats the mode (+6.5% vs +1.4% on RewardBench) [65] | Sample n = 3–5 at T > 0 and average, or use token-probability-weighted scores where available (Ollama logprobs: UNKNOWN) |
| Juries vs one judge | A panel of 3 small diverse models beat a single GPT-4 judge, with less intra-model bias, at over 7× lower cost [59] | Combine a local model and Claude |
| Multi-agent debate | Not reliably better than self-consistency or ensembling [60] | No debate loops |
| Role personas | Personas give no gain or small negative effects across 162 roles; per-question best persona cannot be predicted [61] | No "hook specialist / storyteller" personas for flavor |
| Humor | Models trail humans on all New Yorker caption tasks, including picking winners; worse from pixels [63] | Flag humor clips for human review |
| Creativity judgment | LLM judges correlate near zero with experts on creative-writing tests [64] | Don't trust "creativity" or "entertainment value" scores |
| Real outcomes | LLM headline-winner prediction near chance [53]. LLM podcast previews beat a feature baseline in blind tests and online [54] | Use the LLM for comprehension and gating, and learn ranking from outcomes |

### 6.2 Recommended pipeline

```
Episode (authorized) ─► Stage 0 Ingest: faster-whisper word timestamps + diarization
                        + audio energy/laughter peaks + (if creator consents) YouTube Analytics retention curve
                     ─► Stage 1 Candidate generation (high recall, ~30–60 windows/hour)
                     ─► Stage 2 Hard gates (deterministic + LLM yes/no)
                     ─► Stage 3 Rubric pass (pointwise, sampled, local model) → top 12–15
                     ─► Stage 4 Pairwise Swiss tournament (both orders, 2-model jury) → ranking
                     ─► Stage 5 Cold-viewer critic (sees ONLY the clip) + hook-text truth check
                     ─► Stage 6 Portfolio: diversity constraints + 20% exploration slots
                     ─► Stage 7 Human gate (5–10 min/episode) ─► render/publish ─► log everything
```

**Stage 1, candidate generation.**
- Union of three sources:
  - (a) an LLM sweep over 5–8-minute transcript chunks that proposes self-contained windows with start/end word indices;
  - (b) signal heuristics: loudness and laughter peaks (as in `clipping-agency-skill`'s `peaks.txt`), question→answer pairs, numbers and named entities, story markers;
  - (c) retention peaks from the creator's YouTube Analytics `audienceWatchRatio`/`relativeRetentionPerformance` (authorized, compliant [7]). This is the only behavioral moment-level signal available compliantly.
- Snap boundaries to sentence and word edges.
- Run the local model here: gpt-oss:20b or qwen3-coder:30b with JSON output. ASSUMPTION: on 8 GB VRAM these will partially offload to CPU, so throughput needs measuring.

**Stage 2, hard gates.** Adopted from `clipping-agency-skill` (VERIFIED by reading `references/clip-rubric.md`):
1. The first sentence works with no context (no dangling "that/he/like I said").
2. One complete idea, or a deliberate cliffhanger.
3. Length 15–90 s (default 20–60 s).
4. No intro, outro, ads or housekeeping.
5. Nothing time-bound presented as current ("gate 7").
6. Nothing on the no-go list; no misrepresenting the speaker.
7. Campaign rules (required mentions, banned topics).

Deterministic checks first (length, pronoun-at-start regex, sponsor segments). LLM yes/no checks second.

**Stage 3, rubric pass.**
- One structured prompt with anchored, observable criteria scored as separate fields:
  - hook strength of the first 3 s (opens a question / specific / high-stakes);
  - standalone clarity;
  - payoff or turn;
  - emotional energy;
  - specificity (numbers, names, stakes);
  - ending quality;
  - "sendability" (would a viewer send this to a specific person, and who).
- Each criterion needs evidence quotes before its score.
- Sample 3× and average. Keep the top 12–15.
- Weights start from the open-source rubric (25/20/20/15/10/10). These are priors, not evidence, and get re-fit later (section 9).

**Stage 4, pairwise tournament.**
- Swiss system with 4–5 rounds over the 12–15 finalists, about 30–40 pairs, each judged in both orders.
- Judges: Claude Sonnet plus one local model, a jury of 2 different families [59]. Use a different family from the Stage-1 generator to limit self-preference [56].
- The judge sees both transcripts, length-normalized, plus the hook line.
- Question: "Which would more viewers watch to the end and send to someone? Quote the decisive line."
- Order flips and model disagreements count as ties.
- Aggregate with Bradley–Terry; the output is a ranking with uncertainty.

**Stage 5, "cold viewer" critic.**
- This is the one specialized role that is justified, because it changes the *information* the model sees, not its persona.
- A fresh call receives only the clip transcript (and keyframes for qwen3.5:9b vision if cheap) and must answer: what is this about; what is unresolved; is the payoff clear; does the hook text overpromise or misquote; any reputational or policy risk.
- A failure removes the candidate or sends it to human review.

**Stage 6, portfolio.**
- Choose K clips per episode, maximizing Bradley–Terry score under diversity constraints: different sub-topics, different pattern types, no overlapping footage, spread across the runtime (rules from the open-source rubrics).
- Reserve 20% of slots for exploration: sample uniformly from gated candidates, including the "55–69 spare" band, and log the selection probability.

**Stage 7, human gate** (see section 11).

**Role-specialized passes vs one structured prompt.** Evidence favors **one structured rubric prompt, sampled several times and judged by a small multi-family jury**, plus **information-asymmetric checks** (cold viewer). It does not favor persona-specialized agents or debate [59][60][61]. Decomposing criteria into separate fields or calls is reasonable to reduce halo effects (INFERRED), and that is decomposition, not personas.

---

## 7. Skill repo verdicts

All three requested repos exist and are MIT-licensed. Metadata came from `gh api`; for each repo marked "read", the SKILL.md and reference content itself was read.

| Repo / skill | Metadata (VERIFIED) | Content checked | Classification | Verdict |
|---|---|---|---|---|
| **scrollmark/social-skills**: `hook-anatomy`, `content-autopsy`, `platform-fluency`, `trend-radar`, `repurpose-engine` (+ `read-the-room`, `voice-matching`) | MIT, 19★, created 2026-03-18, last commit 2026-12-09 (bot sync), active | Read the 5 SKILL.md files listed plus `references/platforms/{youtube,tiktok,instagram}.md` (`last_updated: 2026-03-17`) and `reference-mining.md` | Portable prompt (understanding skills). Editor skills are MCP-dependent (Scrollmark editor). Production skills are script-dependent (`video-studio-engine` pip package, Remotion), some paid-service-dependent (media generators) | **Generic but sensible vocabulary; no evidence.** Uncited throughout. Hook taxonomy (curiosity gap, pattern interrupt, identity call-out, contrarian, transformation tease, story drop) is a usable seed list. `content-autopsy` correctly warns that single posts are noisy. **Errors or unsupported claims:** "Shorts … under 60 seconds" (outdated since 2024-10-15 [8]); "TikTok tests every video on ~200–500 views" (no official source); fixed signal rankings with no citations. Use as a glossary, not a knowledge base |
| **social-media-skills/clipping-agency-skill** | MIT, 1★, created 2026-11-17, a single commit "v1.0.0" 2026-11-16 | Read `references/clip-rubric.md` in full; grepped SKILL.md selection, report and WoopSocial sections | Structured workflow + script-dependent (Python: `transcribe.py`, `make_clips.py`, `check_clips.py`, `report.py`) + paid/freemium-service-dependent (WoopSocial MCP for posting and analytics; UTM signup links make it a vendor funnel) | **Best concrete selection content reviewed.** Hard gates (context-free first sentence, complete idea, time-bound "gate 7", no-go list, guest releases), a 0–100 weighted rubric, length rules, edge snapping, a client-facing "why" sentence, loudness-peak candidates, diversity rules. **Weights are unvalidated opinion.** Monthly reporting is good hygiene ("real numbers only"). Adopt the gates, edge rules and diversity rules; treat weights as priors |
| **social-media-skills/video-to-shorts-skill** | MIT, 5★, created 2026-10-29, last commit 2026-11-11 | Read `references/clip-rubric.md`; grepped SKILL.md steps 2 and 5 | Structured workflow + script-dependent (`make_shorts.py`, `transcribe.py`) + WoopSocial-dependent for posting and reading results | Same rubric family (8–12 candidates; 85+ can run to 90 s; music limit 60 s for Content ID). **The learning loop is naive**: "clips that beat the account's usual numbers: clip more from the same part" has no statistics and no control for noise. Selection parts are reusable |
| **jutsuhq/reverse-niche-skill** (found in search) | MIT, 5★, created 2026-11-21, last commit 2026-11-21 | Read SKILL.md; grepped `scan_channel.py` | Structured workflow + script-dependent (yt-dlp via `uvx`, whisper) | **Strongest methodology among skills** for competitor analysis: median baseline, excludes too-new and sponsored videos, includes flops, ≥ 10-video minimum, "recipe vs luck", mean/median dominance check, fatigue check, "never state retention for a competitor". **Data source is scraping** (YouTube ToS "automated means" [13]). Verdict: copy the method, replace the data layer with Data API v3 |
| **wynandw87/claude-code-youtube-mcp** | **No license**, 23★, last commit 2026-12-08 | README only | MCP-dependent; scraping for transcripts and "most replayed" | The "most replayed" heatmap is a good moment-level signal concept, but it is scraped and the code is unlicensed (no reuse rights). Prefer creator-authorized Analytics retention |
| **kirbah/mcp-youtube** | MIT, 39★, last commit 2026-12-01 | README only (code not reviewed) | MCP-dependent; official Data API; optional MongoDB cache | Reasonable compliant API wrapper with token-optimized output. Its outlier logic (views vs subscribers) is weak for Shorts, and caching plus long-term MongoDB storage may conflict with the 30-day rule |
| **ZubeidHendricks/youtube-mcp-server** | MIT, 620★, last commit 2026-08-08 | Read `src/functions/content/shorts-hooks.ts` header | MCP-dependent | The hook generator is heuristic and imports `ytdl-core` (downloading, against ToS). Not evidence-based. Skip for selection |
| Bomx/viral-agent-1of10, Forward-Future/outlier-tracker, slaavass/youtube-outlier-finder | 6–9★ | Metadata only | browser-use agent on 1of10 (paid); Chrome extension; TS CLI | Not inspected in depth. UNKNOWN quality |

**Best 3–5 for this project:**
1. `clipping-agency-skill` clip rubric (gates, edges, diversity).
2. `reverse-niche` method (port it to the official API).
3. `scrollmark` `hook-anatomy`/`content-autopsy` as a taxonomy and glossary only.
4. `kirbah/mcp-youtube` as an official-API research MCP, after checking storage behavior.
5. A licensed outlier tool (1of10 Pro has MCP/API access [32]) instead of computing competitor scores yourself.

Better skills for audience psychology or trend detection: none found with evidence or citations (UNKNOWN; GitHub search for "hook skill" and "viral clips skill" returned nothing).

---

## 8. Pattern library schema

**Design rules:**
- Log every published clip, every *candidate* that passed the gates (with its scores), and the selection reason, so underperformers and non-selected candidates exist in the data.
- Keep the taxonomy coarse (≤ 8 pattern types) for statistical power (section 9).

**Pattern taxonomy v0 (ASSUMPTION; no validated taxonomy exists). Primary `pattern_type`, one per clip:**
1. `story` (narrative with stakes or anecdote)
2. `contrarian` (hot take or myth-bust)
3. `surprising_fact` (number or counterintuitive claim)
4. `advice` (how-to or actionable takeaway)
5. `emotional` (confession, vulnerability, conviction)
6. `conflict` (disagreement or debate between speakers)
7. `humor` (banter or punchline)
8. `authority_namedrop` (celebrity, famous company, insider reveal)

**Secondary `hook_type` for the first 3 s:** question, bold claim, number, in-medias-res, identity call-out, reveal tease, quote.

```yaml
clip:
  clip_id, campaign_id, source_creator, source_video_id, episode_title, episode_publish_date
  guest_name, speakers[], start_s, end_s, length_s
  pattern_type, hook_type, topic_tags[], emotion_valence(-2..2), emotion_arousal(0..3)
  first_spoken_line, hook_text_onscreen, title, caption, hashtags[]
  edit: {caption_style, punch_ins:bool, broll:bool, music:bool, reframe_mode}
  selection:
    candidate_rank_in_episode, n_candidates_gated
    rubric_scores: {hook, standalone, payoff, energy, specificity, ending, sendability}  # mean of samples
    rubric_sd, bt_score, bt_ci, jury_agreement(0..1), critic_flags[]
    exploration_slot: bool, selection_probability (propensity)
    human_override: none|rejected|swapped|edited, override_reason
    model_versions{generator, judge_a, judge_b}, prompt_hash
post:  # one row per platform posting
  platform, account_id, account_age_days, account_followers_at_post, posted_at_utc
  campaign_approved: bool, approval_time
outcomes:  # snapshots
  t: [1h, 24h, 72h, 7d, 28d]
  views, engaged_views(YT), likes, comments, shares, saves, follows
  avg_view_duration, avg_pct_viewed, viewed_vs_swiped(YT Studio, manual), reels_skip_rate(IG)
  payable_views, payout
derived:
  y = ln(1+views_7d) − account_rolling_median_ln_views (excluding this clip)
  hit = y ≥ ln(2)      # beat 2× account median
```

---

## 9. Learning loop and experiment statistics

**Outcome.** Primary: `y = ln(1 + views_7d)` residualized against the posting account's rolling median, so account growth does not masquerade as pattern effects. Secondary: binary `hit` (≥ 2× account median), `engaged/viewed` ratio, IG `reels_skip_rate`.

**Model.** Bayesian hierarchical (partial pooling):

`y ~ pattern + hook_type + platform + length_bucket + (1|account) + (1|source_creator/episode) + (1|post_week)`

- Normal(0, τ) priors on pattern effects shrink small-sample categories toward zero.
- Report the posterior probability that A beats B by ≥ 1.25×, not p-values.
- Re-fit rubric weights later by regressing `y` on the rubric sub-scores (ridge or hierarchical), and only once n ≥ 150 or so.

**Allocation.**
- 80% of slots: Thompson sampling. Draw one sample of pattern effects from the posterior; within each episode, choose the highest-ranked gated candidates whose pattern is favored by the draw. Candidate availability per episode constrains this.
- 20% exploration: uniform random among gated candidates, including the "spare" band. Log propensities.
- The exploration slice gives (a) unbiased calibration of the LLM score (does a higher score predict higher `y`?) and (b) off-policy evaluation via inverse-propensity weighting.

**Power calculation.** ASSUMPTIONS: `ln(views)` approximately normal with residual σ = 1.0–1.5 after account adjustment; independent clips; α = 0.05 two-sided; power 0.8; minimum detectable difference in mean log views = 2.80·σ·√(1/n₁ + 1/n₂). Computed with a self-written script.

| Total clips | Comparison | σ = 1.0 | σ = 1.25 | σ = 1.5 |
|---|---|---|---|---|
| 150 | 2 arms (75 v 75) | 1.58× | 1.77× | 1.99× |
| 150 | 1 of 6 types vs rest (25 v 125) | 1.85× | 2.15× | 2.51× |
| 150 | type vs type, 6 types (25 v 25) | 2.21× | 2.69× | 3.28× |
| 200 | 2 arms | 1.49× | 1.64× | 1.81× |
| 300 | 2 arms (150 v 150) | 1.38× | 1.50× | 1.62× |
| 300 | 1 of 6 vs rest (50 v 250) | 1.54× | 1.72× | 1.92× |
| 300 | type vs type, 6 types (50 v 50) | 1.75× | 2.01× | 2.32× |
| 300 | type vs type, 8 types (38 v 38) | 1.91× | 2.25× | 2.64× |

Other results from the same script:
- **Hit-rate comparisons.** Detecting 15% → 30% needs about 120 clips per group; 10% → 20% needs about 199 per group. Hit-rate tests are weaker than log-views tests.
- **LLM score vs views.** Minimum detectable correlation is r = 0.28 at n = 100, 0.20 at n = 200 and 0.16 at n = 300. If you observe r = 0.20 at n = 150, the 95% CI is [0.04, 0.35].
- **Noise check (simulation).** Even if content quality explains 25% of log-view variance, only about 32% of the truly best 10% of clips land in the observed top 10%; at R² = 0.5, about 47%. Single "winners" are mostly noise.
- **Exploration budget.** 20% of 200 clips is 40 clips. Spread across 4 new patterns that is about 10 each: enough to spot only huge effects (above about 3×), so exploration mainly serves calibration and off-policy evaluation.

**What NOT to conclude from 150–300 clips:**
- Rankings among more than about 4 pattern types, or any effect below about 1.5×.
- Anything from a single viral clip ("do more of this").
- Posting-time or day effects (confounded and underpowered; YouTube says time of day doesn't matter except for news [12]).
- Platform differences, because view definitions differ (YouTube counts from the first frame [9]), as do account ages and campaign approval effects.
- Generalization to other creators or niches.
- That the LLM score "works" without the exploration-slice correlation and its CI.
- Causal claims from observational pattern data (the OpusClip hashtag example [38]).
- Results from the first 1–2 weeks of a new account (warm-up confounds).

---

## 10. Pre-publication evaluation protocol

Goal: estimate selection quality before audience data, and set a go/no-go bar for scaling.

1. **Gold set A, the creator's own choices (recall test).**
   - For each source podcast that already posts official Shorts or clips, align each official clip's transcript to the episode transcript by fuzzy text match. This gives a "creator-chosen moments" set.
   - Metrics: recall@K (overlap ≥ 50% of duration) and median rank of creator moments in our ranking.
   - Baselines: random gated candidates, and a trivial heuristic (loudness peaks).
   - Caveat: creators choose for brand reasons too; this measures agreement with an expert editor, not virality.
2. **Gold set B, the creator's outcome-labeled clips (ranking backtest; the most important test).**
   - Pull the creator's Shorts stats through the Data API (public; keep for 30 days or less, or obtain the creator's authorization).
   - Compute the within-channel robust z (section 3), with no cross-owner aggregation.
   - Feed each clip's transcript, blind, to the Stage 3–4 scorer.
   - Metrics:
     - Pairwise accuracy on pairs with |Δz| ≥ 1, plus Spearman, with bootstrap CIs resampled by clip.
     - n ≈ 60–100 clips gives roughly ±10 percentage points on pairwise accuracy (INFERRED).
   - Controls:
     - Restrict to clips posted after the judge model's training cutoff to avoid "it knows the famous clip" leakage.
     - Compare against trivial baselines (length, number present, loudness).
3. **Blind owner A/B (watchability).**
   - The owner, ideally with 1–2 people from the target audience, rates shuffled pairs drawn from: pipeline top picks vs random gated candidates vs a commercial tool's picks vs the creator's official clip.
   - Use the Spotify design [54]: forced choice (or tie) plus three yes/no questions: understandable without context? would you keep watching after 3 s? would you send it to someone?
   - About 40–60 pairs per session; repeat 10% of pairs to measure the rater's own consistency.
   - The owner is not a domain expert, so this measures basic watchability, not virality.
4. **Commercial comparison (optional, owner's decision).** Run 3–5 episodes through a free tier (e.g., OpusClip) and measure overlap with our top-K, then include its picks in test 3.
5. **Automated regression tests:** gate pass rates, boundary quality (no mid-word cuts; first and last word heard match plan, as in `check_clips.py`), hook-text truthfulness (critic), duplicate and overlap checks.

**Go/no-go bar (ASSUMPTION, judgment):**
- Pipeline picks win or tie ≥ 60% against random gated candidates in test 3.
- Pairwise accuracy in test 2 ≥ 0.58 with a CI excluding 0.5.
- Recall@5 in test 1 clearly above random.

If test 2 fails, keep the LLM for gating only and rely on exploration plus the learning loop for ranking.

---

## 11. Honest assessment

**What works (INFERRED from [54][56] and the open-source rubrics):** LLMs reliably handle comprehension tasks:
- finding self-contained ideas;
- spotting a missing context or payoff;
- choosing start and end lines;
- writing truthful hook text;
- rejecting housekeeping and time-bound content.

That alone removes most bad clips, which is the main failure of naive clipping.

**What does not work reliably:**
- **Ranking hits.** Outcome variance is dominated by account state, distribution randomness, guest fame and trends [42][43][44][51]. Prompted-LLM winner prediction is near chance [53].
- **Humor.** It depends on timing, delivery and shared context; models trail humans [63]. Transcripts lose prosody and pauses.
- **Visual moments.** Reactions, facial expressions, physical comedy, props and on-screen demos are invisible to a transcript-first pipeline. qwen3.5:9b vision on sampled frames helps only partially (ASSUMPTION).
- **Audio energy and timing.** The first 1–2 seconds and the exact cut point matter (swipe and skip metrics [11][22]); LLMs choose sentence boundaries, not beats.
- **Context and culture.** Trend fit after the model's cutoff, inside jokes, who the guest is, community drama.
- **Policy and reputation risk.** Misrepresenting a speaker through clipping; edgy content the model avoids or misjudges.
- **Platform-level limits.** Originality rules can throttle clip accounts whatever the selection [20][25].

**Unavoidable human involvement:**
1. Permission and campaign-rule compliance, plus the creator's no-go list.
2. A 5–10 minute per-episode review of finalists' first 3 s and last 3 s, especially humor and visual clips.
3. Rejecting clips that misrepresent a speaker.
4. Weekly review of the learning-loop dashboard. Statistics will mostly say "not enough evidence yet"; resisting over-reading it is a human discipline.
5. Account warm-up, posting and campaign approval workflows.

---

## 12. Unknowns

- 1of10, OutlierKit and Nexlev exact formulas; ViewStats window (9 or 10 videos).
- Whether the YouTube Analytics API exposes Shorts "viewed vs swiped away"; whether historical Shorts view counts were restated after the 2025 and 2026 definition changes.
- The exact current text of TikTok's FYF eligibility standards after the 2025 condensation.
- Meta app-review and Business Discovery requirements for a solo developer's production use; Business Discovery rate limits.
- Independent validation of any commercial virality score: none found.
- The real σ of log views for clips on new clipping accounts per platform. This determines all power numbers, so measure it in week 1–2 (mean/median diagnostic).
- Whether the derived-metrics approval is attainable for a solo developer's internal tool.
- Local model throughput on 8 GB VRAM for long-transcript candidate generation, and whether Ollama exposes logprobs for probability-weighted scoring.
- Whether Content Rewards campaign dashboards expose other clippers' submissions and views (a possible compliant outcome dataset).
- The LOLA paper's versions report different headline numbers. v3 uses best-of-group accuracy (cited here); another summary reports an 83.4% figure for fine-tuned Llama, likely from a different task framing.

---

## 13. Sources

1. YouTube Data API — Quota cost calculator: https://developers.google.com/youtube/v3/determine_quota_cost
2. YouTube Data API — Revision history (2025–2026 entries: granular buckets 2026-06-01, batchGetStats 2026-06-03, view-count changes): https://developers.google.com/youtube/v3/revision_history
3. YouTube Data API — videos.batchGetStats: https://developers.google.com/youtube/v3/docs/videos/batchGetStats
4. YouTube API Services — Developer Policies (III.E.2, III.E.4): https://developers.google.com/youtube/terms/developer-policies
5. Complying with YouTube's Developer Policies (guide): https://developers.google.com/youtube/terms/developer-policies-guide
6. YouTube API Services — Derived Metrics policy: https://developers.google.com/youtube/terms/derived-metrics-policy
7. YouTube Analytics API — Channel reports (Audience retention): https://developers.google.com/youtube/analytics/channel_reports
8. YouTube Help — Understand three-minute YouTube Shorts: https://support.google.com/youtube/answer/15424877
9. YouTube Blog — Engaged views explained (2026-08-19): https://blog.youtube/inside-youtube/engaged-views-youtube-explained/
10. TechCrunch — YouTube changing how Shorts views are counted (2025-03-26): https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted
11. YouTube Help — Understand your content performance (Viewed vs swiped away): https://support.google.com/youtube/answer/12220281
12. TechCrunch — YouTube demystifies the Shorts algorithm (2023-08-25): https://techcrunch.com/2023/08/25/youtube-demystifies-the-shorts-algorithm-views-and-answers-other-creator-questions/
13. YouTube Terms of Service: https://www.youtube.com/t/terms
14. YouTube Help — YPP monetization policies (reused / inauthentic content): https://support.google.com/youtube/answer/1311392
15. TikTok for Developers — Research API: https://developers.tiktok.com/products/research-api/
16. TikTok for Developers — Display API overview: https://developers.tiktok.com/doc/display-api-overview
17. TikTok for Developers — API v2 Video Object: https://developers.tiktok.com/doc/tiktok-api-v2-video-object
18. TikTok for Developers — Commercial Content API: https://developers.tiktok.com/products/commercial-content-api
19. TikTok Newsroom — How TikTok recommends videos #ForYou (2020): https://newsroom.tiktok.com/en-us/how-tiktok-recommends-videos-for-you
20. TikTok Community Guidelines — Integrity & Authenticity / FYF eligibility: https://www.tiktok.com/community-guidelines/en/integrity-authenticity/
21. Meta — Instagram Business Discovery: https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/business-discovery
22. Meta — Instagram Media Insights reference: https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights
23. Meta Developers Blog — Instagram API updates (2026-04-22): https://developers.facebook.com/blog/post/2026/04/22/instagram-api-updates-for-partnerships-metrics-collaboration-and-engagement/
24. Social Media Today — Instagram shares algorithm insights (Mosseri, 2025-01-22): https://www.socialmediatoday.com/news/instagram-shares-algorithm-2025/738034/
25. TechCrunch — Instagram restricts reach of content aggregators (2026-04-30): https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/
26. TechCrunch — Court rules for Bright Data vs Meta (2024-01-24): https://techcrunch.com/2024/01/24/court-rules-in-favor-of-a-web-scraper-bright-data-which-meta-had-used-and-then-sued
27. TechCrunch — Meta drops lawsuit against Bright Data (2024-02-26): https://techcrunch.com/2024/02/26/meta-drops-lawsuit-against-web-scraping-firm-bright-data-that-sold-millions-of-instagram-records/
28. Apify — Clockworks TikTok actors pricing: https://apify.com/clockworks/free-tiktok-scraper/pricing ; https://apify.com/clockworks/tiktok-video-scraper/pricing
29. EnsembleData pricing (third-party listings): https://www.getphyllo.com/post/social-data-api-pricing ; https://aisotools.com/pricing/ensembledata
30. vidIQ Help — Outliers: https://support.vidiq.com/en/articles/9660010-outliers
31. ViewStats Help — Chrome extension (outlier score): https://viewstats.zendesk.com/hc/en-us/articles/23013034988955
32. 1of10 homepage (FAQ, pricing): https://1of10.com/
33. OutlierKit — Outlier scores: https://outlierkit.com/resources/outlier-scores/
34. Vamos Help — The outlier score: https://intercom.help/getvamos/en/articles/16934858-the-outlier-score
35. OutlierKit — Nexlev Chrome extension (competitor description): https://outlierkit.com/resources/nexlev-chrome-extension/
36. OpusClip Help — Virality score: https://help.opus.pro/docs/article/virality-score
37. OpusClip Blog — Viral moment detection API: https://www.opus.pro/blog/viral-moment-detection-api
38. OpusClip Blog — Anatomy of a viral TikTok in 2026: https://www.opus.pro/blog/anatomy-of-a-viral-tiktok-2026
39. Vizard — AI viral clip maker; Model v2: https://vizard.ai/tools/ai-viral-clip-maker ; https://vizard.ai/blog/meet-vizard-model-v2-full-context-clips-that-the-algorithm-actually-rewards
40. Marc Andrews — The OpusClip Virality Score: what it actually measures (search snippet only): https://marcandrews.com/?p=6263
41. Submagic — Munch vs Klap (competitor page): https://www.submagic.co/vs/getmunch-vs-klap
42. Martin, Hofman, Sharma, Anderson, Watts (2016) — Exploring limits to prediction in complex social systems: https://arxiv.org/abs/1602.01013
43. Salganik, Dodds, Watts (2006) — Experimental study of inequality and unpredictability in an artificial cultural market: https://www.cs.toronto.edu/~bor/303s19/docs/salganik_dodds_watts.pdf
44. MVP: Winning Solution to SMP Challenge 2025 Video Track: https://arxiv.org/html/2507.00950v1
45. SMP Challenge overview (2024): https://arxiv.org/pdf/2405.10497
46. M3TR: Temporal Retrieval Enhanced Multi-Modal Micro-video Popularity Prediction: https://arxiv.org/html/2411.15455
47. MicroLens: A Content-Driven Micro-Video Recommendation Dataset at Scale: https://arxiv.org/abs/2309.15379
48. OmniTrend (2026): https://arxiv.org/abs/2604.26252
49. Large Language Models Are Natural Video Popularity Predictors (ACL Findings 2025): https://aclanthology.org/2025.findings-acl.597
50. Understanding Virality: A Rubric-based VLM Framework for Short-Form Edutainment Evaluation: https://arxiv.org/html/2512.21402v1
51. Paekivi & Karjus (2026) — Modeling engagement with brand TikTok videos: https://arxiv.org/abs/2606.16053
52. Engagement Prediction of Short Videos with Large Multimodal Models (EVQA-SnapUGC): https://arxiv.org/abs/2508.02516
53. LOLA: LLM-Assisted Online Learning Algorithm for Content Experiments: https://arxiv.org/html/2406.02611v3
54. Transforming Podcast Preview Generation: From Expert Models to LLM-Based Systems (Spotify, ACL 2025 Industry): https://arxiv.org/html/2505.23908v1
55. HIVE: From Long Videos to Engaging Clips: https://arxiv.org/abs/2507.02790
56. Zheng et al. (2023) — Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena: https://arxiv.org/abs/2306.05685
57. Wang et al. (2023) — Large Language Models are not Fair Evaluators: https://arxiv.org/abs/2305.17926
58. Liu et al. (2024) — Aligning with Human Judgement: pairwise preference in LLM evaluators (PairS): https://arxiv.org/abs/2403.16950
59. Verga et al. (2024) — Replacing Judges with Juries (PoLL): https://arxiv.org/abs/2404.18796
60. Smit et al. (2024) — Should we be going MAD? (ICML): https://proceedings.mlr.press/v235/smit24a.html
61. Zheng et al. (2024) — When "A Helpful Assistant" Is Not Really Helpful: personas: https://arxiv.org/abs/2311.10054
62. Shi et al. (2024) — Judging the Judges: position bias in pairwise LLM assessment: https://arxiv.org/html/2406.07791v1
63. Hessel et al. (2023) — Do Androids Laugh at Electric Sheep? (ACL): https://aclanthology.org/2023.acl-long.41
64. Chakrabarty et al. (2024) — Art or Artifice? LLMs and the false promise of creativity: https://arxiv.org/abs/2309.14556
65. Improving LLM-as-a-Judge Inference with the Judgment Distribution (2025): https://arxiv.org/html/2503.03064v1
66. Szabo & Huberman — Predicting the popularity of online content: https://arxiv.org/abs/0811.0405
67. Cheng et al. (2014) — Can cascades be predicted?: https://arxiv.org/abs/1403.4608
68. GitHub repos inspected (read-only via `gh api`): https://github.com/scrollmark/social-skills ; https://github.com/social-media-skills/clipping-agency-skill ; https://github.com/social-media-skills/video-to-shorts-skill ; https://github.com/jutsuhq/reverse-niche-skill ; https://github.com/wynandw87/claude-code-youtube-mcp ; https://github.com/kirbah/mcp-youtube ; https://github.com/ZubeidHendricks/youtube-mcp-server
69. Content Rewards — how brands pay creators per 1,000 views (search snippet; median $1.0875/1K on 707 campaigns, 2026-11-10): https://contentrewards.com/articles/how-brands-pay-creators-per-1000-views
