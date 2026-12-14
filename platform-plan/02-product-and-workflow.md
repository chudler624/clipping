# 02 · Product requirements, workflow and information architecture

## 1. Product statement

This is a local-first workspace where one owner runs a clipping business. AI proposes, prepares and checks; the owner decides. The
product's centre of gravity is the **review-and-revise loop**: the owner should spend their active hours watching clips and
directing changes, and almost no time on files, commands or bookkeeping.

The 90/10 split is a **target to measure**, not a claim. The app records active human time per clip (review time, revision
rounds, publishing steps) so the ratio can be reported from data (see §8).

### Who it is for, now and later
- **Now:** one owner, one Windows laptop with an 8 GB GPU, campaign clipping on Content Rewards.
- **Designed-for, not built:** brands, client workspaces, other pipelines (podcast clients, faceless channels), more
  editors, remote access. Concretely, that means a `workspace_id` on every row, a `pipeline` field on production jobs, and
  role-checked actions. It does **not** mean multi-tenant infrastructure.

### Goals
1. Every consequential action is an explicit, recorded human decision: join, authorize production, spend, approve a
   version, publish, submit.
2. A revision request in plain words comes back as a new rendered version, usually within minutes, with a change report.
3. Traceability from source footage to received payment, for every published clip.
4. Survive sleep, restarts and crashes without losing state or duplicating side effects.

### Non-goals (first releases)
- Autonomous publishing or submission, ever without approval.
- Scraping marketplaces or platforms, or automating their web UIs.
- Arbitrary free-form video editing. Revisions are a closed set of operations.
- Cloud GPU, multi-user collaboration, billing, commercialization.

### Anti-goals (failure even if it "works")
- The app becomes the project, while **no clip gets published**. Revenue is still $0 and nothing has been posted.
- An AI recommendation that looks like an authorization.
- Estimated earnings shown in a way that reads as money earned.
- A rewrite of the engine that loses the v35 quality fixes.

## 2. Disagreements with the brief (reasoned)

1. **Start publishing before the app exists.**
   - Ten clips are rendered and checked (v35), and the campaign is live, with a budget that was being spent ($3,867 of $5,000 left on 12 Dec).
   - The business question, realized profit per active hour, is unanswered, and no app feature answers it.
   - **Recommend** the owner reviews v35 and posts approved clips *by hand now*, recording post URLs in the tracker. The app work runs in parallel.
2. **Campaign discovery is not Phase 3 "marketplace integration".**
   - No clipping marketplace offers a public campaign or submission API (see [03](03-integrations-and-ai.md)).
   - "Comprehensive visibility" cannot be established, and scraping is not sanctioned.
   - The real feature is **fast import**: paste a brief or URL, get AI extraction with provenance, and confirm it.
   - It is small, so it moves into the MVP. Aggregation is dropped.
3. **Merge Campaign Explorer and Campaign Manager, and fold Production Studio into the campaign.**
   - Launching production without campaign context is never right.
   - Jobs are not a place you go. They are ambient: a status bar plus a drawer.
4. **Direct social publishing is far less valuable than it looks for this business.**
   - TikTok cannot publish publicly from a private, unaudited app, and TikTok's audit rejects internal-only tools.
   - Content Rewards requires the post URL to be submitted **within 30 minutes of posting**.
   - So the critical feature is a *publish-then-submit* checklist with a timer, not API posting.
   - Instagram, YouTube and Facebook APIs are feasible later.
5. **Architecture: one language on the backend.**
   - ASP.NET Core would match the owner's skills, but it adds a second backend language and a process boundary to a Python engine.
   - It would also duplicate the domain model.
   - See [04](04-architecture.md); this is the owner's call (decision P2).
6. **The 90/10 framing should be instrumented, not designed in as an assumption.**
   - The app measures it. The first real numbers will come from v35-style batches.

## 3. End-to-end workflow

Owner steps are marked **[you]**, AI steps **[AI]**, and deterministic checks **[check]**. The 29 steps of the brief map onto eight stages.

| Stage | Steps (brief §5) | What happens | Gate (cannot pass without) |
|---|---|---|---|
| A. Import | 1–5 | [you] paste URL / brief / screenshots → [AI] extract normalized rules with field-level provenance (confirmed · owner preference · AI reading · unknown · stale) → [you] confirm or correct | A **rule-set version** confirmed by the owner |
| B. Decide | 6–7 | [AI] fit assessment, no revenue forecast → [you] mark joined (done on the marketplace by hand), authorize production with a cost ceiling | `CampaignAuthorization` record |
| C. Source | 8 | [you] add the authorized file (or the file the campaign links) → [check] probe, sha256, duration, authorization evidence | Source authorized + probe passes |
| D. Produce | 9–13 | [you] start production (target count, length range, platforms, preset, direction) → [AI] transcribe, discover, plan, review → [check] render, gates | Job completes; each clip version has mandatory checks |
| E. Review | 14–21 | Queue notifies → [you] watch, comment at times or ranges → [AI] interprets into operations → [check] validates → render new version → [you] compare, approve / revise / reject / defer | **Approval of a specific version** (file sha256) |
| F. Package | 22–23 | [AI] per-platform export: watermark per platform, caption, hashtags, disclosure, thumbnail → [check] export gates → [you] choose account and time | Approved version + export for an **eligible** platform |
| G. Publish + submit | 24, 27 | [you] post by hand (MVP) or authorize an API post (later) → record URL → **submission checklist with a 30-minute timer** → [you] submit on the marketplace | Explicit publish authorization; no duplicate (export × account) |
| H. Measure | 25–26, 28–29 | Analytics snapshots (manual entry first, API later) → eligibility estimate (views, engagement %, geography) → marketplace approval → **received** payment recorded | Only received money counts as realized |

**Distinct states, never merged** (brief §11):

- Technically valid
- Editorially recommended (AI, advisory)
- Campaign-compliant against rule-set vN
- Human-approved (version)
- Ready for destination X
- Published
- Eligible-by-analytics (estimate)
- Approved by marketplace
- Paid (received)

## 4. Information architecture

Six workspaces, plus Settings and an ambient jobs layer:

| Workspace | Contains | Replaces in the brief |
|---|---|---|
| **Today** | Decisions waiting on you, running jobs, money (received / approved / estimated, kept separate), stale campaign info | Command Center |
| **Campaigns** | List of all imported campaigns (AI shortlist is a filter, never the default) → campaign page: Brief (original) · Rules (versioned) · Sources · Production (launch + history) · Clips · Posts · Money · Issues | Campaign Explorer + Campaign Manager + Production Studio |
| **Review** | Queue with filters (to review, flagged, revising, revised, approved, rejected, blocked) → player, timeline, comments, transcript, checks, versions, campaign rules | Review Studio |
| **Library** | Sources, clips, versions, exports, transcripts, audio, watermarks; search by campaign, source, topic, status, platform | Content Library |
| **Publish** | Approved-and-ready packages, calendar, accounts, post records, submission checklist | Publishing |
| **Money** | Submissions, marketplace decisions, payouts received, costs, active time, revenue per active hour | Analytics and Revenue |
| Settings | Connections, AI providers and spend caps, presets, storage, security | Connections and Settings |
| *Jobs (ambient)* | Status bar + drawer: queue, stages, retries, "needs you" | Production monitoring |

Navigation rule: a workspace is something you go to in order to decide something. Monitoring surfaces come to you.

## 5. Review workspace requirements (the priority surface)

- **The player dominates.** A 9:16 video at the largest height the window allows. No widget column is wider than the player at 1440 px.
- **Keyboard-first:**
  - <kbd>Space</kbd> play/pause, <kbd>J/K/L</kbd> shuttle, <kbd>←/→</kbd> one frame (1/30 s)
  - <kbd>↑/↓</kbd> or <kbd>J/K</kbd> next or previous clip (direction-specific)
  - <kbd>C</kbd> comment at the playhead, <kbd>I/O</kbd> mark a range
  - <kbd>A</kbd> approve, <kbd>R</kbd> send revisions, <kbd>X</kbd> reject, <kbd>D</kbd> defer
  - Speed 0.5–2×
- **Comments:** point, range or whole clip. Draft several, then send them as one revision request. Each comment shows its AI interpretation (operations + plain-language effect + what it cannot do) **before** the render. The owner can strike an interpretation.
- **Transcript** synchronized with playback. Click to seek. Optional markup mode: strike to cut, bracket to start/end, correct a word (Direction C's signature, recommended as a tab in any direction).
- **Versions:**
  - Every render is vN; side-by-side compare with synced playback.
  - Restore makes the old version current without deleting anything.
  - The approval badge names the version.
- **Checks panel:** mandatory failures (block approval), advisory flags (never block), campaign rules applied (rule-set version), source timestamps.
- **Approval copy:** "Approve v2" records the decision on that exact file hash. It says plainly that it does not publish.
- **Recurring-feedback notice:** when the same correction appears on 3+ clips in a batch (e.g. "headline over face"), the app proposes a production change for owner approval. It never applies one silently.

## 6. Production launch (inside a campaign)

- **Defaults from the campaign:**
  - platforms = paid platforms only
  - length = campaign range, else owner preference (≥ 30 s, labelled as a preference)
  - preset = last approved preset for this campaign
- **Owner sets:**
  - target clip count
  - creative direction (free text; becomes part of the planner prompt, stored with the job)
  - themes to favour or avoid
  - priority
  - **cost ceiling** ($0 = local models only)
- **Advanced (collapsed):** model choice, reviewer strictness, audio treatment (off unless the campaign's music rule is confirmed), preset fields.
- **Estimate shown before launch:** expected wall time from measured stage times (e.g. "≈ 1.5–4 h, GPU busy, laptop must stay awake") and spend ($0 local).

## 7. MVP scope and acceptance criteria

**MVP-0 (operational core, recommended first).** It is built on the engine adapter and covers:

- the database
- jobs
- Review
- revisions
- approval
- the publishing package

It imports the **existing v35 outputs** as version 1 of each clip, so review starts on real work on day one.

**MVP-1** adds:

- campaign import with AI extraction
- source registration
- production launch of a fresh episode

**Acceptance** (each item demonstrated in a real browser with Playwright against real state; mocked jobs never count):

1. Import the Serhant campaign (paste the owner's brief) → rules shown with provenance; unknowns (music, duration) are visible.
2. Rule set confirmed as r1; production authorization recorded with a $0 ceiling.
3. The authorized Serhant source is registered and sha256-verified.
4. A production job is configured and launched from the app (MVP-1: fresh run on a new segment; MVP-0: import v35 as a completed job).
5. Job stages progress from real worker events; a browser refresh and an app restart mid-job lose nothing.
6. Real clips appear in the queue with real check results.
7. A clip plays; frame stepping and speed work.
8. Two timestamped comments ("start at 'I'd rather regret'", "shorter headline") are drafted and sent as one revision.
9. The AI interpretation is shown as operations; an unsupported request (music with unknown rights) is refused with a reason.
10. The revision renders as v2 through the engine adapter; mandatory checks run on v2 only.
11. v1 and v2 play side by side, synced; the change report lists what changed and what was kept.
12. v2 is approved; the approval references v2's sha256; v1 shows "not approved".
13. A publishing package for Instagram is generated: MP4 with the Instagram watermark, caption with required tags, disclosure, thumbnail, steps, and fields to record the post URL.
14. A post URL is recorded; a second attempt to record the same export on the same account is refused.
15. Restart the app: every record above is intact; the v35 baseline files are byte-identical (hash check).

## 8. Metrics the app must produce (to judge the business, not the app)

- **Active human minutes per published clip:** review, revisions and publishing, timed from focused-window intervals in Review and Publish.
- **Revision rounds per approved clip;** share of revision requests fully executed by supported operations.
- **Approval rate per batch;** advisory flags vs owner decisions (reviewer calibration).
- **Money by stage:** received, approved by marketplace, estimated.
- **Revenue per active hour:** received money only.
