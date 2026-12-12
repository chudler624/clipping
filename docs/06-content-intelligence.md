# 06 — Content Intelligence

> Synthesis of [research/B-content-intelligence.md](research/B-content-intelligence.md). Bracketed numbers [n]
> refer to that file's source list.

## The central finding

**An LLM can likely screen out bad clips (INFERRED from comprehension evidence; to be measured in E1). Nothing tested
to date, LLM or commercial tool, can reliably pick which clips will go viral.**

- *Content predicts views weakly.* In the 2025 SMP Challenge winner, removing the video content embedding barely
  changed error (MAPE 0.175 → 0.182), while removing account features nearly doubled it (→ 0.301) [44]. A 2026
  study of ~10K TikTok videos with 77 LLM-coded content variables found only "modest" gains over account-size
  and age baselines [51]. Earlier work found models explain under half the variance even with user and history data [42].
- *Prompted LLMs are near chance at picking winners.* On Upworthy headline A/B tests GPT-4 picked the winner 37.9%
  of the time against 33.0% for random. Models trained on outcomes reached ~46–47% [53].
- *LLMs are good at comprehension.* Spotify used Gemini with one structured prompt to choose podcast preview
  segments: blind raters judged its picks better or equal 81% of the time, and an online A/B test raised
  listening-evaluation time by 4.6% [54].
- *Commercial "virality scores" are unvalidated.* OpusClip's score has four factors (Hook, Flow, Value, Trend)
  with no published weights or validation. No independent study links any vendor score to real views [36].

**Design consequence.** Use LLMs for **comprehension and gating**: is this self-contained, does it have a
payoff, is the hook truthful, is it on-brief. **Learn ranking from our own outcomes**, with deliberate
exploration. Show scores only as *editorial ranking signals*, never as probabilities. This is how the system makes
up for the owner's lack of creative experience. It does not rely on anyone's taste, the model's included; it
relies on gates that remove obvious failures plus measured results.

## What data we can get, compliantly

| Data | Source | Access | Restrictions | Use here |
|---|---|---|---|---|
| Our own clip outcomes (views, retention, likes, shares, saves) | YouTube Analytics API, IG Insights, TikTok Display API / scheduler | Free, own accounts | None beyond scopes | **Primary learning signal** |
| Campaign payout states, approvals | Content Rewards dashboard | Manual (logged in by owner) | Login-gated; no API known | Ground truth for money |
| Public campaign listings | contentrewards.com discover and campaign pages (`.md` endpoints readable without login) | Public | ToS on automated reading **not yet checked** | Campaign intake (manual in PoC) |
| Creator's own published Shorts + view counts | YouTube Data API v3 (default quota 10,000 units/day; `videos.list` 1 unit; `videos.batchGetStats` 50 videos per call in its own bucket) | Free API key | **≤ 30-day storage; no combining data across channel owners; no custom ratio scores or cross-channel rankings without Derived Metrics approval** [3][5]. **Stats only: the API gives no audio/captions for videos we don't own**, so a transcript-based backtest needs creator-provided files or consent | Ranking backtest **deferred** until a compliant transcript source exists (e.g., a retainer client) |
| Creator's audience-retention curves | YouTube Analytics API on the creator's channel | Needs the creator's OAuth consent | Authorized only | Best moment-level signal, if a creator agrees (Phase 4 / retainer clients) |
| Competitor TikTok/IG data | Research API (academic only), scraping, vendors (Apify ~$1.5–10 per 1k results) | — | ToS risk | **Not used** |
| IG Business Discovery | Graph API | Professional account | Other professional accounts' public counts | Optional later |

**Implication:** a broad cross-platform "trend research engine" is not compliantly available to a solo operator.
The research strategy is deliberately narrow (below).

## Selection pipeline (what the PoC uses, and what it grows into)

```
Authorized episode
 ├─ Stage 0  Ingest: word-timestamped transcript; audio energy / laughter peaks
 ├─ Stage 1  Candidates (high recall, ~30–60 per hour): LLM sweep over 5–8-min chunks + signal heuristics
 ├─ Stage 2  Hard gates: deterministic first, then LLM yes/no
 ├─ Stage 3  Rubric pass: one structured prompt, evidence quotes before scores, sampled ×3 → top 12–15
 ├─ Stage 4  Pairwise tournament: both orders; flips = ties; Bradley–Terry ranking
 ├─ Stage 5  Cold-viewer critic: sees ONLY the clip transcript; checks context, payoff, hook truthfulness, risk
 ├─ Stage 6  Portfolio: K clips with topic/pattern diversity, no overlapping footage (+20% exploration slots in Phase 4)
 └─ Stage 7  Human gate: 5–10 min per episode; humor and visual moments always reviewed
```

*(Revision 2.)* In the PoC, selection runs through `clipcore.selection` over Clipsmith's candidate pool, with the
`clip-selection` skill pack:
- The 7 hard gates.
- A **12-dimension rubric**: hook strength, immediate comprehension, standalone coherence, curiosity, emotional
  relevance, audience relevance, specificity, setup and payoff, truthfulness, context preservation, shareability,
  editorial-transformation potential. Each dimension is scored 1–5 with an evidence quote, as editorial signals,
  not virality predictions.
- Attributed adaptations of clipping-agency-skill, reverse-niche-skill and Clipsmith's ai-clipping rules.

The benchmark tests whether this pack improves gpt-oss over a basic prompt and whether Sonnet adds value
([09](09-benchmarking-strategy.md)). Every run saves a verdict and reason for **every** pool candidate, the rubric
for picks, and all model settings. Together with the tracker's editing and outcome fields, this preserves enough
for later analysis without new infrastructure. Clipsmith's own multi-stage judge (C §4.1) remains available for a
later comparison. Logging every candidate, **exploration slots**, the **two-model jury** and Bradley–Terry
aggregation are **Phase 4**: with ~150 posts in validation, exploration slots (~30) cannot detect effects smaller
than ~2× (B §9), so they would cost earnings without producing evidence. Validation uses a **positive-control
arm** instead (below and [09](09-benchmarking-strategy.md)).

### Hard gates (adopted from `clipping-agency-skill`, MIT; read in full by research agent B)

1. The first sentence works with **no context** (no dangling "that / he / like I said").
2. One complete idea, or a deliberate cliffhanger.
3. Length 15–90 s (default 20–60 s; campaign rules override).
4. No intro, outro, ads, sponsor reads or housekeeping.
5. Nothing time-bound presented as current.
6. Does not misrepresent the speaker; not on the creator's no-go list.
7. Campaign rules: required mentions, banned topics, platform, duration.

### Rubric v0 (weights are priors, not evidence)

| Criterion (scored separately, evidence quote first) | Prior weight |
|---|---|
| Hook: first 3 s open a question, are specific, or have stakes | 25 |
| Standalone clarity | 20 |
| Payoff / turn | 20 |
| Emotional energy | 15 |
| Specificity (numbers, names, stakes) | 10 |
| Ending quality | 10 |
| *Recorded, not weighted:* "sendability" (who would you send this to?) | — |

Weights are re-fitted from our outcomes only once n ≥ ~150 clips ([09](09-benchmarking-strategy.md)).

### Why not "hook specialist / storyteller / creative director" agents

The evidence favors one structured rubric prompt, sampled several times, judged by a small mixed-model jury [59].
Personas showed no reliable gain across 162 roles [61]. Multi-agent debate did not beat ensembling [60]. The one
specialized role worth keeping is the **cold-viewer critic**, because it changes what the model *sees*, not
its persona. So: no persona agents, no debate loops.

### Known blind spots (where the human gate matters)

- **Humor** (models trail humans at picking funny lines [63]).
- **Visual moments** (reactions, demos; invisible to a transcript).
- **Delivery and timing** (prosody, the exact cut beat).
- **Trend fit after a model's cutoff.**
- **Reputational risk.**

The review page flags humor and visual candidates so the owner looks at those specifically.

## Narrow research strategy (instead of a broad trend engine)

| Signal | How | When |
|---|---|---|
| 1. **The creator's own Shorts** (what already worked for this show) | Owner browses the creator's Shorts tab (sorted by popular) and notes the first spoken line of the top ones; we locate those moments in the *authorized* episode transcript. **No downloading of others' Shorts** (YouTube ToS; ADR-013). Data API stats only if needed, transient | E3 positive-control arm; optional manual Test A |
| 2. **Campaign context** | Brief rules, niche, CPM, minimum, remaining budget, age | Every campaign |
| 3. **Our own outcomes** | Ledger metrics at 24h / 72h / 7d / settlement | Continuously; the learning loop |
| 4. **Creator retention curves** | Creator-authorized YouTube Analytics | Only with consent (retainer clients) |
| 5. **Licensed outlier tools** (e.g., 1of10 Pro has MCP/API) | Paid, if justified | Phase 4+, owner decision |

### Outlier formula (for signal 1; and for competitor research only after Derived Metrics approval)

**RWLZ: robust within-channel log-z** (B §3.2):
1. Separate Shorts (≤ 180 s) from long-form; never mix.
2. Only "settled" videos: ≥ 7 days for Shorts, ≥ 28 days for long-form.
3. Baseline = up to 30 nearest same-format uploads from the same channel, excluding the video itself. If fewer
   than 10, report "insufficient".
4. `z = (ln(1+views) − median_ln) / (1.4826·MAD)`, with MAD shrunk toward a pooled value. Also report "× median".
5. Labels: **OUTLIER** if z ≥ 2 and ≥ 3× median; **FLOP** if z ≤ −1 and ≤ 0.5× median.
6. Anti-survivorship: pair every outlier with a flop and a typical video from the same channel, and report hit
   rates per pattern, not counts of winners.
7. Keep baselines within one view-counting regime (Shorts view counting changed in 2025–2026).

**Policy note:** YouTube's 2026 Derived Metrics policy restricts custom ratio scores over channels we don't own.
Until approval, the PoC uses creator data only **transiently** (deleted within 30 days) and **for internal
evaluation of our scorer**: no stored scores, no cross-channel ranking. Applying for approval is an open decision
([13](13-risks-and-open-questions.md)).

## Pattern library

The library is the evolving record of which content patterns perform, in our niches and accounts. It is a table,
not a document: every *candidate* that passed the gates is logged with its features, so underperformers and
non-selected candidates exist in the data.

- **`pattern_type`** (one per clip; deliberately ≤ 8 for statistical power): `story`, `contrarian`,
  `surprising_fact`, `advice`, `emotional`, `conflict`, `humor`, `authority_namedrop`.
- **`hook_type`** (first 3 s): question, bold claim, number, in-medias-res, identity call-out, reveal tease, quote.
- **Other fields:** topic tags, emotion valence/arousal, first spoken line, on-screen hook text, edit features
  (caption style, punch-ins, music, reframe mode), selection data (rubric scores and SD, BT score, jury agreement,
  critic flags, exploration flag, selection probability, human override and reason, model versions, prompt hash),
  post data (platform, account, account age and followers at post), outcomes by horizon.
- **Derived outcome:** `y = ln(1+views_7d) − rolling median ln(views)` of the posting account (excluding this clip),
  so account growth doesn't look like a pattern effect. `hit = y ≥ ln 2` (beat 2× the account median).

Full schema: B §8.

## Learning loop

| Element | Choice | Why |
|---|---|---|
| Outcome | `y` (above); secondary: hit, engaged/viewed ratio, IG skip rate | Heavy-tailed views need log scale and an account baseline |
| Model | Bayesian hierarchical: `y ~ pattern + hook_type + platform + length_bucket + (1\|account) + (1\|creator/episode) + (1\|week)` | Partial pooling shrinks small-sample categories toward zero |
| Allocation (Phase 4, once n ≥ 150) | **80% Thompson sampling, 20% uniform exploration** among gated candidates; log selection probabilities | Exploration calibrates the LLM score and allows off-policy evaluation |
| Reporting | Posterior probability that A beats B by ≥ 1.25×; never p-value hunting | Honest at small N |
| Weight refit | Regress `y` on rubric sub-scores once n ≥ 150 | Turn priors into evidence |

**What 150–300 clips can and cannot show** (power calculation, B §9; σ = 1.0–1.5 assumed):
- Two equal arms of 75: detects only ~1.6–2.0× differences in median views. 300 clips: ~1.4–1.6×.
- LLM score vs views: detectable only if correlation ≥ 0.20 at n = 200.
- Even if content explained 25% of view variance, only ~32% of the truly best clips would land in the observed
  top 10%. **Single viral clips are mostly noise.**
- **Do not conclude:** rankings among more than ~4 patterns; any effect < ~1.5×; posting-time effects; platform
  differences; generalization to other creators; anything from weeks 1–2 of a new account.

Until n ≥ 150, the weekly report is *descriptive only*: approvals, minimums cleared, payouts, minutes per clip,
and a clearly labeled "not enough evidence yet" section.

## Pre-publication evaluation (answers PoC question 1 before any audience data)

| Test | What it measures | Bar (ASSUMPTION, judgment) | When |
|---|---|---|---|
| **C. Blind A/B**: pipeline top picks vs random gated candidates from the same episodes, rated by the owner **plus 1–2 people from the target audience** | Basic watchability (no rater is an expert) | **Must:** win share = wins ÷ (wins + losses) with 95% CI lower bound > 50%, over ≥ 30 decided pairs; 10% of pairs repeated to measure rater consistency | PoC (E1) |
| **C2. Pipeline vs commercial tool** on the same episodes | Whether switching E3 production from OpusClip to the pipeline loses quality | Switch if the pipeline's win share CI includes or exceeds 50% | PoC (E1) |
| **D. Automated regression** | Gate pass rate on seeded bad candidates, no mid-word cuts, hook-text truthfulness | 100% on hard rules; 0 misleading hooks among approved clips | PoC |
| **A. Recall of creator-chosen moments** (manual): owner notes first lines of the creator's official clips while watching; we locate them in the authorized transcript | Agreement with an expert editor | Recall@5 clearly above random | Optional in PoC |
| **B. Ranking backtest** on the creator's Shorts | Whether our scorer ranks better performers higher | Pairwise accuracy ≥ 0.58, CI excluding 0.5 | **Deferred**: needs a compliant transcript source (creator files or consent) |

**If test C fails** after one prompt/gate fix, the LLM stays a gatekeeper only and E3 keeps using the commercial
tool's picks. Either way, the business case rests on distribution, which [02](02-market-research.md) already says is
the binding constraint.

### Positive control (validation)

About 15% of edits in E3 are **re-cuts of moments the creator already proved** (their top Shorts, identified
manually as above), cut from the campaign's authorized source. If these proven moments also stall below ~500 views
on our accounts, the bottleneck is **distribution** (new accounts / originality suppression), not selection.
Without this arm, a bad E3 result can't be attributed.

## Skills used for content intelligence

| Skill / source | Verdict | How used |
|---|---|---|
| `social-media-skills/clipping-agency-skill` (MIT) | **Adopt content** (gates, edge snapping, diversity rules); weights as priors only; skip its WoopSocial posting funnel | Text adapted into our `clip-selection` skill pack with attribution; not installed |
| `jutsuhq/reverse-niche-skill` (MIT) | **Adopt method**, replace its yt-dlp scraping with Data API v3 | Phase 4 competitor research, only after Derived Metrics approval |
| `scrollmark/social-skills` (MIT) | Glossary only; uncited, some claims outdated ("Shorts under 60 s") | Hook taxonomy vocabulary |
| `social-media-skills/video-to-shorts-skill` (MIT) | Selection rubric duplicates the above; naive learning loop | Reference only |
| `kirbah/mcp-youtube` (MIT) | Plausible official-API MCP; check its MongoDB caching against the 30-day rule | Optional Phase 4 |
| `wynandw87/claude-code-youtube-mcp` | **Reject**: no license; scrapes "most replayed" | — |
| `ZubeidHendricks/youtube-mcp-server` | **Reject** for selection: heuristic hooks; uses `ytdl-core` | — |

## Honest limits (what still needs the human)

The owner's daily role here: confirm campaign rules, approve or reject finalists, give extra attention to the
first and last 3 seconds of humor and visual clips, reject anything that misrepresents a speaker, and read
the weekly report without over-reading it. Expected time: 5–10 minutes per episode for review.
