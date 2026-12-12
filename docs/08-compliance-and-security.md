# 08 — Compliance, Publishing, Security & Operations

> Synthesis of [research/E-platforms-compliance-ops.md](research/E-platforms-compliance-ops.md) and
> [research/A-business-economics.md](research/A-business-economics.md) §5.
> **Not legal advice.** Where a conclusion is INFERRED, it is labeled. Several platform and scheduler details come
> from secondary sources (E §13); they are re-checked before any implementation that depends on them.

## 1. Non-negotiable rules (enforced in code and in the review step)

1. **Authorized footage only.** A source can be processed only if it is linked to a joined campaign (or a written
   agreement) with stored evidence (brief snapshot + SHA-256, URL, date). Public availability is not permission.
   **Track B pitch samples:** made only *after* a podcaster agrees to receive samples (ask first), never
   published.
2. **Human approval before every publish and every submission** during validation. Code refuses to record a post
   for a clip without an `approve` review.
3. **Disclosure on every paid clip** (see §3).
4. **No evasion.** No CAPTCHA solving, rate-limit circumvention, anti-bot evasion, programmatic account creation,
   view buying, engagement groups or ban circumvention. On HTTP 429 or a spam/limit error: stop, alert, no retry
   loop.
5. **No duplicates within a platform or across campaigns.** An edit may go to TikTok, Shorts and Reels for the same
   campaign **only where that brief allows it** (Content Rewards terms 7.11: "A post can be submitted to one Campaign
   only"; the FAQ says to post "to the platform the campaign asks for"; cross-platform reuse of one edit isn't
   addressed, so it's brief-dependent, verified Stage F). Per-platform variants (different hook text/caption) are
   preferred anyway ([07](07-video-production.md#transformation)). Duplicates are checked in the review checklist during
   validation and by a duplicate ledger in Phase 3.
6. **Never edit or delete a post after submitting it.** Edits and deletions are rejection grounds (A §5).
7. **No misrepresentation.** The cold-viewer critic flags clips whose cut or hook text changes a speaker's meaning.
   The owner rejects them.
8. **Licensed assets only.** No music, B-roll or third-party graphics in the PoC. Later, only with a recorded
   license (track/source ID, license URL, date).

## 2. Authorization and campaign-compliance layer

| Function | Mechanism | Phase |
|---|---|---|
| Approved-source allowlist | `source` rows with `authorization_evidence`; processing refuses unknown sources | PoC |
| Preserve campaign requirements and their origin | `campaign.brief_snapshot_path` + `brief_sha256`; rules YAML extracted by LLM and **confirmed by the owner** | PoC |
| Validate each clip against campaign rules | Compliance check: platform eligible, duration, required hashtags/mentions/handle, disclosure overlay + caption `#ad` first, banned topics, brief-specific hook rules | PoC |
| Ambiguous requirements | Extraction marks fields `ambiguous`; the clip cannot be approved until the owner resolves them | PoC |
| Expired / ineligible campaigns | `campaign.status` and `expires_at` checked at approval and again just before submission (budgets drain in days) | PoC (manual refresh) |
| Duplicate tracking | Duplicate ledger (above) | PoC |
| Cross-posting control | Per-campaign allowed platforms; one post per (clip, platform, account) | PoC |
| Licensed assets | `asset_license` table | When music/B-roll is introduced |

**Verified Stage F:** Content Rewards' clipper terms contain no scraping/automation ban, and robots.txt allows
`/c/` (campaign pages) and `/articles` for all agents including ClaudeBot. Low-frequency reading of public campaign
pages is therefore acceptable. **OpusClip's terms** allow commercial use only for paid plans and list "get rich quick
schemes" among prohibited submissions. So the market test uses **OpusClip Starter**, not the free tier.

**Open question (UNKNOWN, E §5):** campaign terms don't explicitly license the *source footage* to the clipper. The
brief and source link are treated as the permission, with the evidence kept per source. The clipper grants the
brand a perpetual, sublicensable license to the final clip after approval (VERIFIED, Content Rewards clipper terms).

## 3. Disclosure

**INFERRED:** the FTC Endorsement Guides apply. A clipper paid per view has a material connection to the creator
or brand.

**VERIFIED:** Content Rewards' clipper terms put FTC compliance entirely on the clipper and require disclosure at
the **start** of video clips. Missing disclosure is valid grounds for rejection regardless of the brief.

**Standard for every paid clip** (ADR-011):
1. On-screen text `#ad · paid promotion` (or the brief's wording) in the first seconds, inside the safe zone.
2. The caption **starts with** `#ad` (not hidden after "…more").
3. The platform's paid-promotion toggle **where available and compatible with the brief**, checked in-app before
   the first post on each platform:
   - YouTube: "includes paid promotion".
   - TikTok: "branded content". TikTok's Branded Content Policy (effective 2026-10-30, verified Stage F)
     **prohibits** some financial offers (get-rich-quick, MLM, payday loans) and **restricts** financial services
     (loans, credit cards, insurance, investment services) to invited brands. So **avoid finance/investing
     campaigns on TikTok**.
   - Instagram: "paid partnership". The label tags a partner account; whether that needs partner approval, and
     whether it conflicts with Content Rewards' ban on unpermitted co-posting (terms 12.6), is **UNVERIFIED**. Use
     only if the brief permits.

Items 1–2 are fully in our control and satisfy Content Rewards' "disclosure at the start" requirement on their own.
**Revision 2 (D9):** check the final implementation against each actual brief and each platform's live settings at
the first post. Campaign authorization does not by itself satisfy platform originality, copyright or
promotional-content policies.

## 4. Platform publishing (validation phase vs later)

| Platform | Official API reality (E §2) | Validation phase | Phase 3 (if GO) |
|---|---|---|---|
| YouTube Shorts | `videos.insert` has its **own quota bucket since 2026-06-01**. The per-upload cost **conflicts between Google pages**: E read "1 unit, 100 uploads/day" on the method page; the revision history says it dropped "from ~1600 to ~100 units" (Dec 2025). Either way it far exceeds our ≤ 10 uploads/day. **Uploads from unverified projects are no longer restricted to private (revision history 2026-11-02; re-verified verbatim in Stage F).** Shorts = vertical/square ≤ 3 min | **Manual upload in YouTube Studio** | Own Google Cloud project, OAuth (`youtube.upload`, `yt-analytics.readonly`), upload private → owner flips to public; consent screen in Production so refresh tokens don't expire after 7 days (verify) |
| TikTok | Unaudited clients: **private (SELF_ONLY) only**, ~5 users/24h; audit unlikely for a personal tool; branded content cannot be private | **Manual upload in the app** | Audited third-party scheduler (Buffer free / Publer / Upload-Post / Postiz Cloud; prices unverified), or manual |
| Instagram Reels | Graph API publishing needs a professional account; 100 API posts per rolling 24h (verify via `/content_publishing_limit`); App Review needs UNKNOWN | **Manual upload in the app** | Own Meta app if setup is smooth; otherwise the same scheduler |
| X / Facebook Reels / Snapchat | Low priority; Snapchat has no general creator posting API | Not used | Re-evaluate only if campaigns pay well there |

**Preparation vs publishing (D10, Revision 2):** publishing and submission stay manual. *Preparation* is automated
where a measured bottleneck justifies it (ADR-020): finished files, per-platform titles/descriptions, hashtags,
disclosure text, campaign IDs, submission instructions, authorization records, organized queues. No browser
automation.

**Why manual in validation:** 6–9 posts/day by hand costs ~2–4 minutes each and avoids OAuth apps, audits and
scheduler fees. It also keeps the owner close to the platform experience during the period when learning matters
most. Publishing automation is only worth building after GO, and then only if human posting minutes are a
significant share of total minutes.

**Submission** to Content Rewards stays manual: submit the live post URL **within 30 minutes of posting**.
Accounts are linked via read-only OAuth or a bio code; Content Rewards never posts for you.

## 5. Platform content policies that affect the design

| Platform | Policy (VERIFIED unless marked) | Design response |
|---|---|---|
| YouTube | Oct 1 2026: channels mainly reposting others' content get less Shorts distribution; minor/template edits don't count. "Inauthentic content" (mass-produced/repetitive) under YPP; spam policy lists the same content across channels | Meaningful edits (hook framing, context, structure); varied templates by rule; one channel per niche; no duplicates |
| Instagram | Apr 30 2026: accounts that mostly post unoriginal content are not recommended; subtitles/credits alone aren't original; recovery after 30 days of original posts | Same; plus monitor Account Status weekly |
| TikTok | Unoriginal / reused content ineligible for For You; automation via official API only; branded content toggle | Same; manual posting in validation |
| All | Whether *authorized* campaign clips are exempt is **UNKNOWN** | Measured in validation: account-health flags are a no-go criterion |

## 6. Account strategy

- **One new account per platform** (TikTok, YouTube, Instagram Professional), all in **one niche**, linked to one
  Content Rewards account (its terms allow one CR account per person with several linked socials).
- Accounts are created by hand, never programmatically.
- **No cross-account duplicates.** Posting the same edit to TikTok, Shorts and Reels from these three accounts for
  the same campaign is assumed allowed (caps are per platform) but **must be checked per brief** (A §12).
- More accounts or niches only after GO, and only within each platform's rules.

## 7. Security

| Asset | Control |
|---|---|
| API keys and OAuth refresh tokens | Windows Credential Manager via Python `keyring` (DPAPI-backed); never in the repo; `.env.example` only (`.gitignore` already blocks `.env`, `client_secret*.json`, `token*.json`) |
| Anthropic API key | Dedicated key with a **monthly spend limit** set in the Console (PoC: $25) |
| OAuth scopes | Least privilege: YouTube `youtube.upload` + `yt-analytics.readonly`; TikTok `video.upload`/`video.list`; IG `instagram_business_basic` + `instagram_business_content_publish` (+ insights) |
| Third-party code | Pin the fork commit; read changed code before pulling upstream; install `uv` from a reviewed source rather than `irm … \| iex`; review model download URLs and licenses; never pass browser cookies to yt-dlp |
| Untrusted text (campaign briefs, transcripts, web pages) | Treated as data in prompts; never executed; LLM output only as validated JSON; FFmpeg arguments built from validated fields, passed as lists (no shell strings); filenames sanitized |
| Notifications | ntfy with an unguessable topic and no sensitive content, or a Telegram bot |
| Supply chain | Avoid LiteLLM (2026 PyPI compromise); lock dependencies (`uv` lockfile); optional `gitleaks` pre-commit later |

## 8. Windows unattended operation (Phase 3; not needed for the PoC)

| Issue (verified on this laptop) | Recommendation |
|---|---|
| Project and `.git` inside OneDrive | **Move to `C:\dev\clipping-biz`** before implementation (media churn, file locks, `.git` corruption risk) |
| Sleeps after 3 h idle on AC; Modern Standby only | `powercfg /x standby-timeout-ac 0`, `/x hibernate-timeout-ac 0`, lid action on AC = do nothing; display may turn off; the worker holds `SetThreadExecutionState(ES_CONTINUOUS \| ES_SYSTEM_REQUIRED)` while jobs run; verify with `powercfg /requests` and `/sleepstudy` |
| Windows Update restarts allowed 00:00–09:00 (active hours 09–24) | Set active hours to cover overnight runs (Home edition allows up to 18 h), or pause updates during validation; jobs resumable per stage |
| Scheduling | Task Scheduler "at logon, run only when user is logged on" starts one Python worker with restart-on-failure. No Windows service for GPU work. Don't rely on wake timers under Modern Standby |
| Thermals | AC power, PredatorSense balanced/performance fan profile, raised stand; the worker pauses above a GPU temperature threshold (`nvidia-smi`); no undervolting |
| GPU contention | Strictly sequential stages; `keep_alive: 0` before transcription and rendering |
| Failure handling | SQLite job table (state, attempts, next_run_at, idempotency key); max 3 attempts with backoff; notify on failure, stall (heartbeat), expired token, quota error |
| Logging | Structured JSON logs per job; costs (API tokens × price) written to the `cost` table per call |
