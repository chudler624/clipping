# 03 · Integration feasibility: marketplaces, social platforms, AI

Web research done 2026-12-14 from official pages wherever possible. Labels:

- **VERIFIED:** an official page was read.
- **INFERRED:** reasoning from official pages.
- **UNKNOWN:** could not be established.
- **PROMOTIONAL:** a vendor's own claim.

Nothing was signed up for, connected or paid for. Re-verify before building any integration: these policies change often (two
YouTube rules changed in the last 6 weeks).

## 1. Clipping marketplaces

| Marketplace | Public API | Listings | Submission / verification | Realistic integration |
|---|---|---|---|---|
| **Content Rewards** | None found (UNKNOWN; no API in FAQ/terms) | Public `/c/discover` shows title, $/1k, spent vs budget, participants (VERIFIED page) | Post on the platform, **submit the link within 30 min** (Terms §7.12). Accounts are linked by OAuth or a profile code. There is a bot-likelihood score per submission. The brand approves by hand within 7 days. Paid in rounds (~10 days); **10% creator fee** on CPM/pool (§5.1). **One account per creator** (§13.3). Disclosure "at the beginning of the video" (§12.9) (all VERIFIED, terms dated 2026-11-17) | **Manual import** (URL, pasted brief, screenshots) + manual submission. Do not scrape `/discover`: not explicitly banned, not sanctioned |
| **Whop** | REST API with *Bounties* (fixed $ per accepted submission, not CPM). Submissions need a user credential; no Content Rewards endpoints (VERIFIED) | n/a | Whop docs still describe Content Rewards as a Whop app. Content Rewards says it is independent since Aug 2026 (PROMOTIONAL) | Not useful for CPM campaigns today; revisit if Whop adds endpoints |
| **Vyro** | None mentioned (UNKNOWN) | Sign-up gated (UNKNOWN) | Creators connect accounts and Vyro reads platform metrics (VERIFIED homepage). Creator fees and minimums UNKNOWN | Manual import, if the owner joins |
| **ClipAffiliates** | None found | UNKNOWN | Claims API-read views, 72 h review, $0.50–3 CPM (PROMOTIONAL) | Manual |
| Clipping.io / Clipify / ClipFarm | Not verified | — | Clipify reportedly Discord-run. ClipFarm is an agency brand (e.g. the Higgsfield campaign) on Content Rewards | Not assessed |

**Product consequence:**

- **"Discovery" means an excellent importer:** paste a URL or brief, AI extraction with provenance, owner confirmation, versioned rules.
- **Coverage is labelled honestly** in the UI ("imports only; not every live campaign").
- **Staleness is tracked:** `last_verified_at`, with a "stale after 7 days" badge on budget and status.

Campaign data available today (VERIFIED from repo manifests):

| Campaign | Marketplace · owner | Rate | Cap / clip | Engagement | Paid platforms | Budget left (observed) |
|---|---|---|---|---|---|---|
| The Inside Deal × Ryan Serhant | Content Rewards · ClipUp Official | $1.25/1k, min 2,000 views | $400 | 0.8% | TikTok, Instagram, YouTube | $3,867 of $5,000 on 2026-12-12 |
| Higgsfield AI × 20VC | Content Rewards · Clip Farm | $1.00/1k | $350 | 0.2% | Instagram, YouTube | $2,040.51 of $4,000 on 2026-12-12 |

## 2. Social platforms

| | Instagram Reels | TikTok | YouTube Shorts | Facebook Reels |
|---|---|---|---|---|
| **API** | IG Login (`instagram_business_content_publish`) or FB Login | Content Posting API: Direct Post (`video.publish`) / inbox upload (`video.upload`) | Data API v3 `videos.insert` (`youtube.upload`) | Page `video_reels` (`pages_manage_posts` …) |
| **Account** | Professional (Business/Creator) only | Any, **but unaudited clients post SELF_ONLY (private)** | Any channel | Pages only |
| **Private single-owner app** | **Yes:** Standard Access, no App Review for accounts you own (VERIFIED) | **No for public posts:** audit required, and "internal/own-team tools" are not acceptable for it (VERIFIED). Inbox upload for personal use UNKNOWN | **Yes:** OAuth *Personal mode* (no verification, no 7-day token expiry); since 2026-11-02 unverified projects' uploads are no longer forced private (VERIFIED) | **Yes** for your own Page (INFERRED from Standard Access) |
| **Limits** | 50 or 100 API posts / 24 h (docs conflict; query `content_publishing_limit`) | ~15 posts/creator/day across apps; 6 req/min | `videos.insert` own bucket, default 100 uploads/day (VERIFIED, replaces the old 1,600-unit cost) | 30 posts / 24 h per Page |
| **Native scheduling** | No (the app must schedule) | Not documented | Yes (`status.publishAt`, private until then) | Yes (10 min–29 days) |
| **Analytics** | Views, avg watch time, skip rate (some "in development") | Views, likes, comments, shares; **no retention** | `viewCount` (definition changed 2026-08/11); retention needs the Analytics API | Reels play count, avg watch time; some metrics deprecated 2026 (impact UNKNOWN) |
| **Tokens** | Long-lived 60 days, refreshable | Access 2 h, refresh 180 days | Personal mode: no 7-day expiry | Page token no fixed expiry |
| **Paid-promotion flag via API** | `is_paid_partnership` (FB Login only) | `brand_content_toggle` (**cannot be private**, so unusable unaudited) | `paidProductPlacementDetails.hasPaidProductPlacement` | No branded-content field found |

**Recommendations:**

1. **MVP:** manual publishing packages for all four platforms.
2. **Later, in order:**
   - YouTube via Personal mode: the simplest, with native scheduling.
   - Instagram via Standard Access, with Facebook Login, so the paid-partnership label can be set.
   - The Facebook Page.
3. **TikTok stays manual.** "Upload to inbox" is worth one experiment only if `video.upload` can be granted.

**Third-party publishers:** each needs a subscription, and owner approval before adding cost.

| Service | What it offers |
|---|---|
| Buffer | Free API tier; Reels/Shorts support UNKNOWN |
| Ayrshare | From $149/month |
| Metricool | API only on Advanced plans |

They would also move posting off the laptop. **Not recommended for MVP.**

Campaign eligibility overrides distribution, as the example Serhant rules show:

- **Facebook is a valid destination but not paid**, so the app labels it "distribution only".
- The Serhant brief's Instagram rule needs ≥ 40% Tier-1 views, so analytics must capture geography where available.

## 3. AI integration strategy

### 3.1 What is allowed (VERIFIED, Anthropic docs 2026)

- **Allowed:**
  - An app calling the Claude Messages API with the owner's **Console API key**, billed per token.
  - Max/Ultra subscribers get $100–$200/month of API credit by linking a Console organization. Pro gets none.
- **Not allowed:**
  - Extracting Claude Code's OAuth/session token for the app.
  - Offering claude.ai login inside the app.
  - The Consumer Terms forbid automated access except via an API key.
- **Grey, avoid:**
  - `claude -p` / Agent SDK under the subscription login for an *unattended background service*.
  - It is tolerated for ordinary individual use, and `--bare` (no subscription auth) is becoming the default for `-p`.
  - Interactive Claude Code remains the *development* tool, not a runtime dependency.

### 3.2 Recommended approach

- **Local-first default:** Ollama via the existing `clipcore/llm.py`.

  | Model | Used for |
  |---|---|
  | gpt-oss:20b | Planner and revision interpreter |
  | qwen3.5:9b | Reviewer and vision checks |

  - Structured outputs via `format` with a JSON Schema (VERIFIED supported; past thinking-model bugs fixed by 0.31.2, local 0.40.21).
  - Always validate with schemas, retry once, record failures.
- **Optional premium:** Sonnet 5.5 through the API key, behind the existing `Budget` guard with a monthly cap set in Settings.
  - Uses `output_config.format = json_schema` (GA).
  - Constraints: no `oneOf` / `not`, `additionalProperties: false`, and numeric bounds not enforced, so validate locally.
  - Forced `tool_choice` returns a 400 on Sonnet/Opus 5.5.
- **Cost per revision interpretation:** about 6k tokens in and 800 out.

  | Model | Cost per call |
  |---|---|
  | Sonnet 5.5 | ≈ $0.02–0.035 |
  | Haiku 5.5 | ≈ $0.001 |

  - Prompt caching of the system prompt roughly halves Sonnet's cost.
- **Choosing a model is measured, not assumed.** The project's standing rule is that local models are used only where parity is measured.
  - Build a gold set of ~40 real owner comments → expected operations.
  - Score the local models, then Haiku 5.5 and Sonnet 5.5, before picking a default.

### 3.3 What the AI is allowed to do

| Task | Input | Output | Tools |
|---|---|---|---|
| Brief extraction | Pasted brief / page text (untrusted) | `RuleSetDraft` JSON with a source quote per field | None |
| Campaign fit | Confirmed rules + engine facts | Labelled reasoning, unknowns, no revenue forecast | None |
| Revision interpretation | Comments + clip spec + transcript window + rules | `EditOps` JSON (closed enum) + plain-language summary + refusals | None |
| Headline proposals | Transcript window | 3 candidates, each grounding-checked | None |
| Advisory review | Transcript + plan | Flags (never mandatory) | None |

**No shell, no file system, no network for any model call.** The deterministic validator and the engine adapter are the only
things that touch files.

### 3.4 Prompt and model versioning

- **Prompts** live in versioned skill packs, as today.
- **Every AI output is stored with:**
  - provider
  - model
  - prompt pack version
  - input hash
  - token usage
  - cost
- **Re-interpretation is a new record**, never an overwrite.
