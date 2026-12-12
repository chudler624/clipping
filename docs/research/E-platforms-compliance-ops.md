# E - Platforms, Compliance and Ops Research (as of 2026-12-11)

Labels: VERIFIED (URL fetched/seen this session), INFERRED, ASSUMPTION, UNKNOWN. Web search summaries were produced by a small model and secondary sources are marked as such. This is research, not legal advice.

## 1. Summary

- VERIFIED: YouTube `videos.insert` now costs 1 unit from its own bucket, default 100 uploads/day and 100/min per project (down from ~1,600 units in the shared pool; change dated 2025-12-04, separate bucket from 2026-06-01). https://developers.google.com/youtube/v3/revision_history , https://developers.google.com/youtube/v3/docs/videos/insert
- VERIFIED: Since 2026-11-02, videos uploaded via `videos.insert` from UNVERIFIED projects are no longer forced to private (this reversed the 2020-07-28 rule). Many blogs still say "locked private until audit"; they are outdated. Re-check the revision history before building. https://developers.google.com/youtube/v3/revision_history
- Caveat: one fetch of the quota/audit page summarised the same thing; an audit is still required only for quota above defaults. INFERRED: YouTube is the easiest platform for direct official-API posting with no audit.
- VERIFIED: TikTok Content Posting API: unaudited clients can post only as SELF_ONLY (private), only to private accounts (error `unaudited_client_can_only_post_to_private_accounts`), about 5 users per 24h (per a guideline page summary); audit needed to lift. Per-token limit 6 requests/min. https://developers.tiktok.com/doc/content-posting-api-reference-direct-post , https://developers.tiktok.com/doc/content-sharing-guidelines
- TikTok audit expects "authentic creators posting original content, wide audience, not only test/internal use". INFERRED: a solo-developer personal clipping tool is unlikely to pass; use an audited third-party scheduler or manual/inbox-draft upload.
- VERIFIED: Instagram Reels API publishing requires a professional account; two login flavors (Instagram Login: `instagram_business_content_publish`, graph.instagram.com; Facebook Login for Business: `instagram_content_publish`). Limit 100 API-published posts per rolling 24h (docs inconsistently also say 50 for carousels; check `content_publishing_limit` endpoint). https://developers.facebook.com/docs/instagram-platform/content-publishing
- UNKNOWN: whether Meta App Review / Advanced Access is needed for publishing to accounts you do not own. ASSUMPTION: for your OWN account(s) as app admin/tester, Standard Access in dev mode works without review (common practice; verify).
- Originality: Instagram (2026-04-30) stopped recommending accounts that mainly post unoriginal content (reels included); Facebook applied the same a month earlier. Podcast clips from an authorized show are "third-party content"; meaningful edits and collab/paid-partnership tools are Meta's suggested path. https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/ (secondary), https://creators.instagram.com/blog/rewarding-original-creators-on-instagram
- Disclosure: INFERRED (high confidence) FTC Endorsement Guides apply: a clipper paid per view to promote a creator/brand is a paid endorser with a "material connection". Disclose clearly (#ad / "Paid partnership" tool, up front). Content Rewards terms put FTC compliance solely on the clipper and require disclosure at the START of video clips (sec 12.9). https://www.contentrewards.com/terms-of-service/clippers
- Content Rewards is now a separate company (Content Rewards Inc., contentrewards.com) with Whop processing payouts; older Whop-hosted campaigns remain under older Whop terms. Fee: flat 10% creator fee on CPM/pool campaigns (0% on premium per-post/retainer >= $5k); some pages claim 7% (conflict, treat 10% from current terms as authoritative). Min withdrawal $1. https://contentrewards.com/faqs.md
- Views verified via platform APIs with a validation window; accounts linked via read-only OAuth or verification code; CR does NOT post for you. Botting/view-buying = permanent ban. Editing/deleting after submit can cause rejection. VERIFIED (clipper ToS URL above).
- License: after approval you grant the Brand and CR a perpetual, worldwide, sublicensable license to your clip; if the brand supplied footage the brand owns the final clip. VERIFIED (same).
- Cheapest compliant path (INFERRED): YouTube direct via own OAuth project (free); Instagram direct via own Meta app on your own pro account (free, verify review needs) OR a scheduler; TikTok via an audited scheduler (Upload-Post / Postiz cloud / Blotato / Buffer) or manual draft upload during validation.
- Windows: set AC sleep/hibernate to Never, lid close on AC to Do nothing, display off allowed; run the pipeline as a Task Scheduler task "run whether user is logged on or not" or a user-session worker; move the project OUT of OneDrive.
- Secrets: Windows Credential Manager via `keyring`; never in repo.

## 2. Platform API matrix

| Platform | Upload API | Audit / restrictions | Analytics | Limits |
|---|---|---|---|---|
| YouTube Shorts | Data API v3 `videos.insert`, scope `youtube.upload`, resumable upload. No separate Shorts endpoint; vertical/square <= 3 min uploaded after 2025-12-08 is classified Shorts (VERIFIED https://support.google.com/youtube/answer/15424877) | Unverified-project private lock removed 2026-11-02 (VERIFIED revision history). Audit via Audit and Quota Extension Form only for more quota; timeline UNKNOWN ("as soon as possible") https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits | YouTube Analytics API (scope `yt-analytics.readonly`): views, engagedViews, averageViewDuration, averageViewPercentage, subscribersGained, audience retention (`audienceWatchRatio` via `elapsedVideoTimeRatio` dimension; may be limited for Shorts - verify) - INFERRED from API knowledge, not re-fetched | 1 unit/insert, 100 uploads/day, 100/min per project; OAuth consent screen in "Testing" mode refresh tokens expire after 7 days (ASSUMPTION from known behavior; publish app to Production / "In production" for your own use) |
| TikTok | Content Posting API: Direct Post (`video.publish`) and Upload (draft to creator inbox, `video.upload`) | Unaudited: SELF_ONLY, private accounts only, ~5 users/24h. Audit form at developers.tiktok.com/application/content-posting-api; criteria not published | Display API (`video.list`, own videos: view/like/comment/share counts) - INFERRED, not re-fetched. Research API: academic/non-profit-oriented, not for commercial clippers (INFERRED, UNKNOWN current eligibility) | 6 req/min per token; creator daily cap (~15 posts/day per creator, from a guideline summary, UNKNOWN exact); `spam_risk_too_many_posts` 403 |
| Instagram Reels | Graph API: `POST /{ig-id}/media` media_type=REELS then `/media_publish`; resumable upload only with Facebook Login for Business | Professional (business/creator) account; Page PPA may block; App Review / Advanced Access needs UNKNOWN | Insights API: views, reach, saves, shares, likes, comments, avg watch time (`ig_reels_avg_watch_time`), total watch time - INFERRED from API knowledge; names changed 2025 (plays -> views), verify | 100 API posts / rolling 24h; check `/content_publishing_limit` |
| X | v2 media upload + post; paid tiers (UNKNOWN current pricing) | Developer app needed | Limited | UNKNOWN; low priority |
| Facebook Reels | Pages API `/video_reels` (Page publishing) | App Review likely for others' Pages; own Page ok in dev mode (ASSUMPTION) | Page insights | Meta unoriginal rules apply (March 2026) |
| Snapchat Spotlight | No general public posting API for individual creators (INFERRED); use app manually or via partner tools | n/a | n/a | n/a |

Quote: "All content posted by unaudited clients will be restricted to private viewing mode." https://developers.tiktok.com/doc/content-posting-api-get-started

## 3. Content policies (originality and reuse)

- YouTube: July 2025 YPP update renamed "repetitious content" to "inauthentic content" (mass-produced/repetitive; channel-level demonetization risk); reused-content policy unchanged; commentary/compilations need significant original input or transformative value. VERIFIED (secondary: https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/). INFERRED: Many clips of the same podcast with only auto-cropping and captions is the exact risk profile; mitigate with real editorial value (hook, context, curation) and authorization evidence. Monetization only matters if you are in YPP; Shorts still can be demoted by spam policies.
- YouTube also has spam/deceptive practices, and synthetic/altered content disclosure (creator "altered or synthetic content" toggle in Studio; `status.containsSyntheticMedia` field exists in the API - INFERRED, verify) and a "includes paid promotion" checkbox (`paidProductPlacementDetails` in API - INFERRED, verify). Not re-fetched; mark UNKNOWN for exact current wording.
- TikTok: unoriginal/reposted content can be ineligible for For You feed (INFERRED from known Community Guidelines "Integrity and authenticity"; not re-fetched). Multiple accounts allowed but not for spam/evasion; automation via official API only. Content Posting guidelines forbid watermarking/branding in-app and require manual privacy choice and consent. VERIFIED https://developers.tiktok.com/doc/content-sharing-guidelines
- Meta: Instagram stops recommending accounts that primarily post unoriginal content (2026-04-30); evaluated on a rolling basis; check Account Status; meaningful edits count; use collab/remix/paid partnership label for third-party content. VERIFIED (secondary summaries of Meta post): https://creators.instagram.com/blog/rewarding-original-creators-on-instagram
- Implication (INFERRED): clipping campaigns inherently produce "third-party content" posts. Reach on Instagram/Facebook may be suppressed for non-followers on clipper accounts; expect to rely on followers or on adding substantive original edits (commentary, captions, structure). Test, measure, do not evade.

## 4. Disclosure obligations

- FTC Endorsement Guides (16 CFR 255, revised 2023) apply when there is a "material connection" (payment, free product) between an endorser and the advertiser; per-view pay is payment. INFERRED from rule text; the FTC pages reviewed do not mention clipping specifically. https://www.ftc.gov/business-guidance/resources/disclosures-101-social-media-influencers , https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking
- VERIFIED guidance: disclosures must be clear and conspicuous, placed with the endorsement; "ad", "advertisement", "sponsored" acceptable; vague "#ambassador/#partner" not; platform tool is not automatically sufficient - consider adding your own; for video, disclose in the video itself, repeat for long content.
- Content Rewards terms: clipper alone responsible; disclosure at start of video clips; non-compliant submissions can be rejected unpaid. VERIFIED https://www.contentrewards.com/terms-of-service/clippers . Older Whop terms: disclose "in close proximity to any Deliverables". VERIFIED https://whop.com/content-rewards-terms-of-service/
- Practical standard (recommended): (a) platform paid-partnership toggle where available (TikTok "Branded content" toggle - mandatory field in Direct Post UX, branded content cannot be private; Instagram paid partnership label; YouTube "includes paid promotion"), PLUS (b) on-screen text "#ad - paid promotion of <brand>" in the first seconds, PLUS (c) caption "#ad" at the start (not buried after "...more").
- Enforcement or guidance specific to clipping in 2025-2026: UNKNOWN (none found). The FTC's 2024 rule on fake reviews/testimonials is adjacent but not clipping-specific.
- Is a clip of a podcast "promoting a brand"? INFERRED: if the campaign pays you to promote the creator, disclosure is prudent even if the clip is just the creator's content.

## 5. Authorization and licensing

- Content Rewards clipper terms: you grant the Brand and CR a perpetual, worldwide, royalty-free, non-exclusive, sublicensable license (incl. paid ads) after approval; if the brand supplied footage, the brand owns the final clip. Draft approval alone gives no reuse. VERIFIED https://www.contentrewards.com/terms-of-service/clippers
- UNKNOWN: whether the campaign grants the clipper an explicit license to the SOURCE footage. ASSUMPTION: campaign brief/source link is the permission; keep a screenshot and campaign ID per source (authorization ledger in DB).
- Content ID / claims: INFERRED risk when source episodes contain third-party music/ads or when the creator's network registers Content ID; ask the creator to whitelist your channel (YouTube allows content owners to whitelist) - ASSUMPTION, verify per campaign.
- Music: use no background music by default (podcast audio only). If adding: YouTube Audio Library (for YouTube; check per-track terms), TikTok Commercial Music Library (for business/branded accounts; branded content must use CML - INFERRED), Epidemic Sound/Artlist: personal-plan terms generally exclude paid/commercial clients and require channel linking (INFERRED, UNKNOWN current terms; check before use). Not verified this session.
- Stock B-roll: Pexels and Pixabay licenses allow commercial use without attribution but forbid redistribution as standalone content and (Pexels) implying endorsement (INFERRED; verify at pexels.com/license and pixabay.com/service/license-summary).
- Fonts: SIL OFL 1.1 permits commercial use and embedding in video; do not sell the font itself (INFERRED, well known).
- Third-party sources of clips in the video (guest B-roll, news footage) need their own clearance; AI-generated B-roll needs synthetic-content disclosure where applicable.

## 6. Whop / Content Rewards clipper rules

| Topic | Finding | Source |
|---|---|---|
| Operator | Content Rewards Inc. (contentrewards.com); Whop handles payouts; legacy Whop-hosted campaigns keep prior terms | https://contentrewards.com/faqs.md |
| Tracking | Platform OAuth (read-only) or verification code; views via platform APIs; validation window before crediting; revoking token may stop tracking | clipper ToS secs 14, 4.1 |
| Submission | Link submission of published posts; human approval; bot score is an input only | FAQ, ToS sec 9 |
| Anti-fraud | Bots/view-buying: permanent ban; reused content, edit/delete after submit can cause rejection | FAQ, ToS sec 13.2 |
| Fees | 10% flat on CPM/pool; per-post/retainer 10% under $5k budget, 0% >= $5k; other pages claim 7% (conflict) | ToS sec 5; contentrewards.com/faq |
| Payout | Wallet -> withdrawal through Whop to bank; min $1; speed depends on method; per-post can settle in minutes for verified orgs | FAQ; ToS sec 4, 7.3 |
| KYC | Handled by Whop under Whop terms (not detailed) | ToS sec 3.1 |
| Taxes | Participant responsible for taxes; no withholding. 1099/W-9 handling UNKNOWN (US persons should assume 1099-NEC/K possible; ASSUMPTION; consult CPA) | whop.com/content-rewards-terms-of-service |
| Deleting posts | For CPM/pool, deleting does not by itself cancel earnings on recorded views; still subject to rules | ToS sec 7.9 |
| Rates | Reported ~$0.50-$1.50 per 1K views (secondary, opus.pro) | https://www.opus.pro/blog/vyro-vs-whop |

Implication: Account must be linked, so posting from the owned channel is required (CR does not post for you). Third-party scheduler posting is compatible because tracking reads the platform, not the publisher.

## 7. Third-party schedulers (official-API, audited apps)

Prices from search summaries (vendor-heavy, unverified; re-check live pages).

| Tool | Platforms | Analytics | Price (reported) | Notes |
|---|---|---|---|---|
| Buffer | IG, TikTok, YouTube, FB, X, etc. | Basic | Free 3 channels (10 queued posts/ch); paid ~$6/channel/mo | Audited apps; no API for free for new devs (UNKNOWN) |
| Later | IG, TikTok, YouTube, FB | Deep on paid | ~$25+/mo, no permanent free plan | Strong IG/TikTok |
| Metricool | IG, TikTok, YouTube, FB, X | Good | Free 1 brand ~20-50 posts/mo; paid ~$20/mo | Good analytics incl. Reels/Shorts |
| Publer | IG, TikTok, YouTube, FB | Gated to higher tiers | Free 3 accounts; ~$5/account/mo | Cheap |
| Postiz | 20-30+ networks | Yes | Self-host free (AGPL-3.0, github.com/gitroomhq/postiz-app); cloud from ~$29/mo | Self-host still needs YOUR OWN app credentials for each platform, so does NOT solve the TikTok audit; Postiz Cloud uses their approved apps |
| Ayrshare | Many | Yes | per profile, ~$149/mo+ (conflicting) | Expensive for 1-3 accounts |
| Upload-Post | TikTok, IG, YouTube, etc. | Some | Free 10 uploads/mo (no TikTok); paid from ~$16-24/mo | Daily caps listed (15 TikTok, 10 YouTube) |
| Blotato | IG, FB, TikTok, YT, X, LinkedIn | Some | $29/mo starter, 7-day trial | Agent/API oriented |

Solves unaudited-app problem? Only managed/cloud services using THEIR audited apps (Buffer, Later, Metricool, Publer, Upload-Post, Blotato, Ayrshare, Postiz Cloud) do. Self-hosted Postiz does not. ToS for automation: UNKNOWN per vendor; check that API/automation use is permitted on your plan.

Recommendation (INFERRED): YouTube direct (free). TikTok: Upload-Post or Postiz Cloud / Publer / Buffer (cheapest audited path) or manual inbox upload during validation. Instagram: direct via own Meta app if setup is smooth, else the same scheduler. Single scheduler covering all three (Upload-Post ~$16-24/mo or Publer) is likely cheapest; confirm TikTok support on the chosen plan. Always keep approval in your own pipeline before calling any publish API.

## 8. Account strategy

- Platforms generally allow multiple accounts per person if not used for spam/evasion/ban circumvention (INFERRED; verified text not fetched). Meta limits and may require separate pro accounts linked via Accounts Center; TikTok has an account-switch UI for multiple accounts.
- Risks: duplicate content across accounts is treated as spam / unoriginal by all three platforms; "inauthentic content" at channel level on YouTube; Meta's recommendation exclusion. Campaign rules typically bar submitting the same clip from multiple accounts or to multiple campaigns (ASSUMPTION; check each brief).
- Policy: one account per platform per campaign niche; unique clip per account per source; ledger table (source_id, clip_hash, account_id, campaign_id) to block duplicates; do not create accounts programmatically; never evade bans or limits.

## 9. Windows unattended ops recommendations

- Modern Standby (S0): lid close can still enter standby even when settings look right; settings may be hidden. Run `powercfg /a` and `powercfg /sleepstudy`. (VERIFIED secondary: community guides, NinjaOne).
- Commands (admin): `powercfg /x standby-timeout-ac 0`, `powercfg /x hibernate-timeout-ac 0`, `powercfg /x monitor-timeout-ac 10`, `powercfg -setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0`, `powercfg -setactive SCHEME_CURRENT`. Verify with `powercfg /query`. Disabling Modern Standby via registry is hardware-dependent; avoid.
- Prefer keeping the machine awake only while jobs run: Python worker calls `SetThreadExecutionState(ES_CONTINUOUS|ES_SYSTEM_REQUIRED)` during jobs (INFERRED best practice), plus AC power sleep = Never on a dedicated plan.
- Task Scheduler: "Run whether user is logged on or not" cannot access interactive desktop and can fail with GPU/NVENC session quirks (INFERRED; test); "Run only when user is logged on" works reliably for GPU jobs. Wake timers on Modern Standby are unreliable; do not rely on waking from S0 sleep (INFERRED). Recommendation: a long-running Python worker (APScheduler or simple loop) launched at logon via Task Scheduler, with restart-on-failure, rather than a Windows service for GPU work (services run in session 0; GPU compute works with CUDA, but NVENC/driver and user-profile paths are fragile - INFERRED).
- Services: NSSM/WinSW/Servy fine for CPU-only components (API/dashboard); not first choice for GPU jobs.
- Windows Update: set active hours, "Pause updates" up to 5 weeks, and optionally `Notify to schedule restart`; group policy not available on Home (this machine is Windows 11 Home): use Settings > Windows Update > Advanced options. Make the queue resumable so a forced reboot loses at most one job.
- Thermals: Balanced/"Best performance" with AC; Acer PredatorSense Balanced/Quiet fan profile, raise fans for long encodes, raised stand; no undervolting (user choice; avoid instability). Cap GPU power limit via `nvidia-smi -pl` optional (admin). Monitor temps in the worker and pause above threshold (INFERRED).
- OneDrive: move project to `C:\dev\clipping-biz` (or similar), outside OneDrive. OneDrive syncing large media and `.git` causes file locks, churn, and bandwidth; if staying, exclude media/work/cache dirs ("Free up space"/ folder backup exclusions) and keep `.git` off sync. Strong recommendation: move; keep only small docs backed up.
- Queue options (SQLite): hand-rolled state table (jobs, state, attempts, next_run_at, idempotency_key) is simplest and most inspectable; huey with SqliteHuey, persist-queue, litequeue are viable; procrastinate needs Postgres (overkill). Use WAL mode, idempotent steps, resume per stage.
- Failure notifications: ntfy.sh (free, simple HTTP; topic is public unless self-hosted/auth, so use unguessable topic and no sensitive data), Pushover (paid one-time), Telegram bot (free), email via SMTP app password. Send on failed job, stalled queue (heartbeat), expired token, quota/limit error.

## 10. Security

- Use Windows Credential Manager through Python `keyring` (DPAPI-backed, per-user); alternatively DPAPI via `win32crypt.CryptProtectData`. Store refresh tokens there, not in .env in repo.
- `.gitignore` for `.env`, `client_secret*.json`, `token*.json`; commit `.env.example` only; consider `gitleaks` pre-commit (do not install now). Never log tokens.
- Least privilege scopes: YouTube `youtube.upload` + `yt-analytics.readonly` (avoid full `youtube`); TikTok `video.upload`/`video.publish`/`video.list`; IG `instagram_business_basic` + `instagram_business_content_publish` (+ insights scope). Separate OAuth credentials per account; revoke on rotation. Keep OAuth consent screen in Production for YouTube so tokens don't expire in 7 days (ASSUMPTION, verify).
- Whop/CR link is read-only OAuth; revoke if not needed.

## 11. Recommended compliant publishing workflow for validation phase

1. Pipeline renders clip to a local `review/` folder and records source_id, campaign_id, authorization evidence, music/B-roll licenses in SQLite.
2. Human approval (you) in a UI/CLI; approval marks job `approved` with timestamp. No publish call without this state.
3. Disclosure check: caption begins with "#ad"; on-screen disclosure in first seconds; platform paid-partnership toggle set.
4. Publish: YouTube via own project (visibility `private` first, then set public after review) ; TikTok via audited scheduler or manual upload to inbox (draft) ; Instagram via own app or scheduler. Respect all caps; on 429 or spam errors, stop and alert; no retry loops.
5. Submit the live post URL to Content Rewards (accounts linked by read-only OAuth). Never edit/delete after submission.
6. Pull analytics (YouTube Analytics API, IG Insights, TikTok Display API/scheduler analytics) into SQLite daily; compare with CR-reported views.
7. Weekly review of originality signals (IG Account Status, YouTube Studio notices) and duplicate ledger.

## 12. Unknowns

- Current exact TikTok audit criteria/timeline; whether a solo personal clipping app can pass.
- Meta App Review requirement for self-owned accounts; Reels insight metric names in 2026.
- Per-creator TikTok daily cap exact number; Display API fields.
- YouTube audit timeline; Analytics retention availability for Shorts; current Studio disclosure wording.
- Content Rewards: KYC/tax form details (1099 handling), explicit source-footage license, per-campaign duplicate rules, 7% vs 10% fee discrepancy.
- FTC clipping-specific enforcement 2025-2026 (none found).
- Scheduler pricing and ToS (vendor-sourced only); Task Scheduler vs GPU behavior on this laptop (test it).

## 13. Sources

- https://developers.google.com/youtube/v3/revision_history
- https://developers.google.com/youtube/v3/docs/videos/insert
- https://developers.google.com/youtube/v3/determine_quota_cost
- https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- https://support.google.com/youtube/answer/15424877
- https://developers.tiktok.com/doc/content-posting-api-get-started
- https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
- https://developers.tiktok.com/doc/content-sharing-guidelines
- https://developers.facebook.com/docs/instagram-platform/content-publishing
- https://creators.instagram.com/blog/rewarding-original-creators-on-instagram
- https://techcrunch.com/2026/04/30/instagram-restricts-reach-of-content-aggregators-in-new-crackdown/
- https://www.socialmediatoday.com/news/youtube-clarifies-monetization-update-inauthentic-repeated-content/752892/
- https://www.ftc.gov/business-guidance/resources/disclosures-101-social-media-influencers
- https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking
- https://www.contentrewards.com/terms-of-service/clippers
- https://contentrewards.com/faqs.md
- https://whop.com/content-rewards-terms-of-service/
- https://github.com/gitroomhq/postiz-app ; https://www.upload-post.com/pricing.md ; https://www.blotato.com/blog/postiz-pricing (vendor)
- https://www.ninjaone.com/blog/how-to-keep-a-windows-11-laptop-awake-on-ac/

---

## Stage F verification note (added by the main session, 2026-12-11)
An independent re-fetch of https://developers.google.com/youtube/v3/revision_history:
- **CONFIRMED verbatim (2026-11-02):** "Videos uploaded through the videos.insert method from unverified API projects are no longer restricted to private viewing mode."
- **CONFIRMED (2026-06-01):** videos.insert and search.list moved to their own quota buckets.
- **CONFLICT:** the revision history's 2025-12-04 entry describes upload cost changing "from approximately 1600 units to approximately 100 units". The "1 unit" figure above came from the videos.insert method page and was not re-read in Stage F. Treat per-upload cost as UNRESOLVED (1 vs ~100 units of the upload bucket). This is immaterial at ≤ 10 uploads/day.
