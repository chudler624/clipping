# Optional watermarks, Samsung production, Promising Campaigns and live deployment: completion report (2026-12-15)

Branch `app-content-ops` (local only; nothing pushed). Incremental spend: **$0**. Nothing was published, submitted, joined, approved or posted; no account was connected; no marketplace was contacted except by reading public pages.
Evidence labels used below: **VERIFIED-LIVE-8765** (run against the owner's normal app), **VERIFIED-ISOLATED-BROWSER** (Playwright on a separate instance), **VERIFIED-LIVE-RETRIEVAL** (real request to a marketplace's public page), **VERIFIED-MEDIA** (ffprobe/ffmpeg/frames on the actual file), **VERIFIED-UNIT/INTEGRATION** (pytest; marketplace pages are saved fixtures), **IMPLEMENTED-NOT-VERIFIED**, **BLOCKED** (external limit), **NOT IMPLEMENTED**.

## 1. Repository and implementation

Commits since `7eb1409`: `55d11e2` (watermark/disclosure model), `bcecc9f` (manual-range drafts, loader fix, discovery, migration 0012, API), `b283792`, `1cc4ce6` (UI), `fe6036c` (deploy tools, hook placement), `a930956` (health reports the build, acceptance J), `01668b6` (browser proofs). The fork `C:\dev\clipsmith` is **unmodified**.

| Area | What changed |
|---|---|
| Watermark rule model | `backend/watermark.py`: Required / Optional / Prohibited / Unknown (+ explicit conflict), per platform, stored as a `watermark_rule` field of the existing `RequirementVersion` (no parallel rules system) with provenance (state, scope, excerpt, source, method, observed date, extracted vs owner-confirmed). Extracted "optional" is never enough (reads as Unknown). An existing image is not evidence of a requirement; a missing image is not "prohibited". |
| Genuine no-watermark export | The engine adapter omits the compositing operation (it patches `apply_watermark` away for a `none` treatment; the video stream is copied `-c:v copy`; hash proof: md5 of the final picture equals md5 of the engine's own picture). No transparent dummy PNG, no zero-opacity overlay. Required + image still renders the mark through the original path. |
| Readiness | `production.readiness()` returns `missing` (real blockers only: no/unauthorised/missing source, invalid config, renderer prerequisites) and `warnings` (publication-readiness: "Watermark needed", "Check watermark rules", "Disclosure confirmation needed"). Start Production no longer demands a watermark PNG. |
| Ready to Post | `packages._technical` has a rule-aware `watermark.present` check; a clean file can be packaged for any platform; required+missing, unknown/conflicting rule, prohibited-but-present, wrong-platform mark and unresolved disclosure block; optional/prohibited-clean do not. Reuses package revalidation; no second approval system. |
| Revisions | add / remove / replace / correct a watermark, or apply a chosen disclosure, queues a **new immutable version**; no approval is inherited; approved files are never touched. |
| Scoring | Rubric `editorial-v2` (watermark aspect removed; framing 9 pts; still 100). `editorial-v1` is kept as a historical rubric; stored assessments are not recomputed. |
| Manual-range drafts | `backend/visual_draft.py` (+ worker job `visual_draft`, `POST /api/campaigns/{id}/manual-drafts`): for footage with no speech. Labelled "chosen by hand", never "automatic". Verifies format, final-file gate, duration, hook window, loudness and, by per-frame PSNR against the source, that nothing but the hook was drawn. |
| Loader fix | A fresh source failed with `KeyError … (its inputs are missing)` before prepare because the profile loader demanded `prepared/transcript.json`; `engine_adapter/profiles.py` now requires it only for stages after prepare. |
| Promising Campaigns | `backend/discovery.py`, migration `0012` (`opportunity`, `marketplace_status`), API `/api/promising*`, UI on Today. |
| UI | Today: Promising Campaigns. Campaigns workspace: Watermark and disclosure card (rule, platform rows, image availability, quoted source with provenance, conflicts, controls to set/confirm/correct the rule and register an image), Production blockers vs warnings, manual-range control. Review → Campaign tab: this exact file's watermark treatment, rule, destination, measurement, disclosure state, whether it blocks Ready to Post, and buttons that queue new versions. |
| Deploy tooling | `app/deploy/safe_backup.py` (WAL-aware online backup + manifest + migration rehearsal), `media_manifest.py` (hash every version/approval before/after). `/api/health` now reports commit, front-end assets and DB revision. |

## 2. Watermark and disclosure: acceptance matrix

All rows are pytest (real ffmpeg for the media rows) unless stated. **VERIFIED-UNIT/INTEGRATION**; the rule UI is also **VERIFIED-ISOLATED-BROWSER** (8/8, `e2e/watermark-ui-flow.cjs`).

| | Scenario | Result |
|---|---|---|
| A | required + image | mark rendered, measured present; Ready to Post allowed |
| B | required, no image | clean draft, "Watermark needed", not a render failure, blocks Ready to Post |
| C | optional | clean render, no failure, no score deduction, Ready to Post allowed |
| D | prohibited | no mark; a marked file is blocked; source-embedded branding is a separate matter |
| E | unknown | clean draft, "Check watermark rules", not campaign-ready |
| F | conflicting statements | conflict surfaced; owner must resolve |
| G | wrong-platform mark | local review fine; blocks only that destination |
| H | unresolved disclosure | independent of the watermark; draft allowed with a visible warning; not Ready to Post; wording is never invented |
| I | watermark revision | new version identity and job; approved file untouched |
| J | genuine production blocker | unauthorised / missing source file / invalid config still stop production (`test_J_*`) |

**Serhant regression** (VERIFIED-LIVE-8765 for the live data; VERIFIED-ISOLATED for the render): rule still *required*, owner-confirmed, three platform images on file; the 30 pre-existing versions and 7 approvals are byte- and row-identical before and after deployment (media manifest); P05 and an approved clip download with the recorded sha256. A **new isolated Serhant render** (revision of P07 on a copy, `ver_6d912a7efa`) carried the required watermark: measured 66/66 sampled frames, `expected_present`. The approved Serhant MP4s were not modified.

**Migration safeguards**: no confirmed requirement is inferred from the old renderer default; historical versions without a `watermark` block are read as "rendered by the original path (mark added)".

## 3. Samsung production (campaign `491167cf`, `cmp_491167cfd`)

| | |
|---|---|
| Source | `weareforeal.mp4`, `src_67eb1e6e10` (already registered and authorised; not re-registered). `C:\Users\chudl\Downloads\weareforeal.mp4`, sha256 `68feeecb2cf696609c76c72e67eb983fed2e322a97a6f714a2dadc14cb0627a8`, 1080×1920, 33.0 s, h264 30 fps + aac 48 kHz stereo |
| Footage fact (VERIFIED-MEDIA) | A CGI Galaxy Z Fold8 film: the phone slices an apple. **No speech, and no people or hands anywhere.** The owner-reported "hands visible through the demonstration" cannot be met by this source; it is recorded, not faked. Source-embedded text is burned in. |
| Automatic discovery | **Attempted and failed, honestly** (VERIFIED-LIVE-8765): production run `run_fe419452c7`, stage *prepare* failed after ~16 s: "No stretch of speech between 20 and 90 seconds was found" (whisper heard one word). The earlier run `run_5f1befcc92` exposed the loader bug fixed above. Nothing is presented as automatic. |
| Range | **Manual**, 0.0–33.0 s (the whole film; it is shorter than the 90 s the automatic pipeline needs). Hook "Watch this phone slice an apple", visible 0–2.6 s, placed below the phone's lower edge. The hook wording is mine and is for you to accept or change. |
| Output (VERIFIED-LIVE-8765, VERIFIED-MEDIA) | clip **G01** `clp_853c64fa5a`, version **`ver_f2a88a5f5e`** (v1). `C:\dev\clipping-biz\app\data\versions\ver_f2a88a5f5e\clip.mp4`, **sha256 `475f7396b89ba13ec5c82d5e98041b01c1c6472266cdcb396b323cfac7c89a0f`**, 54,467,518 bytes, 1080×1920 h264 30 fps + aac stereo 48 kHz, 33.000 s, full decode clean, −13.9 LUFS / −1.1 dBTP (source audio, not remixed) |
| Frames inspected | 0.1 s, 1.0 s, 2.4 s (hook on screen, fading out by 2.6 s), 6 s (slicing), 12 s, 18 s (reveal), 25 s, 32.9 s (final) |
| Watermark | **None added** (genuine: only the caption filter was used). Every frame after the hook matches the source at ≥ 45.3 dB PSNR; the hook frames differ only where the hook is drawn (min 25.6 dB). |
| Disclosure | No wording is chosen for this campaign and the brief text the app can read does not state one, so **none was drawn** and the draft says "Disclosure confirmation needed". |
| Review | Registered, state *needs review*, **not approved**, plays at 8765 (14/14 browser steps, real Chrome: loads, plays, advances, 1080×1920, hook frame, version panel, hash match). |
| Verified vs unresolved | Verified: file integrity, format, duration, hook inside 2 s, no added watermark, product reveal preserved and not covered, audio untouched. **Unresolved (visible in the app):** the campaign's watermark rule (your "no unnecessary watermark" is a preference, not a confirmed rule, so the rule stays *Unknown*), disclosure wording, the owner-reported brief is recorded as owner-confirmed with the note "not verified against the campaign's own brief text", and the hook is a manual choice. **Not claimed campaign-ready.** |
| How to open | `http://127.0.0.1:8765` → **Review** → clip **G01** ("Watch this phone slice an apple") → Campaign tab for the watermark/disclosure panel. Or **Campaigns** → the Samsung campaign → Production. |

## 4. Promising Campaigns

Researched 2026-12-15 (dates are stored with each marketplace and shown in the app under "Show marketplace sources").

| Marketplace | Method / status | Evidence |
|---|---|---|
| **Content Rewards** | **Automatic: permitted public listing retrieval.** One GET of `https://contentrewards.com/c/discover` (server-rendered cards + JSON-LD), then the campaign's own public page for ≤ 8 shortlisted campaigns, 1.5 s apart, no retries, list not re-requested within 10 min. No API (robots.txt disallows `/api/`, never touched). No Playwright needed. | robots.txt allows `/` except `/api/` and account paths; Creator Terms (updated 2026-11-17) contain no prohibition on reading public pages. |
| **Whop** | Not retrieved. Whop's clipping marketplace is Content Rewards (payouts withdrawn through Whop), so nothing is listed twice; Whop's own API needs a key. | No public campaign directory found. |
| **Vyro** | **Not retrieved: terms forbid it** ("data mining, scraping, AI/LLM-training or other unauthorized data collection"). Manual link `https://vyro.com/campaigns`. | Terms and Creator Terms read 2026-12-15. |
| **Clipster** | Not retrieved: its Discover page ships without campaigns and loads the list from `/api`, which robots.txt disallows; no public feed. Manual link `https://www.clipster.com/discover`. | |
| **Clipping Culture** | No separate feed (a managed agency; its open campaigns appear on Content Rewards under its brand and are read there). | |
| **Mainstage** | **Not identified** (only a third-party project page; `mainstage.com` is an unrelated company). Nothing retrieved. | |
| **Stride** | **Not identified** (`stride.co` parked; `getstride.com` is DNA testing). Nothing retrieved. | |

**Live retrieval record, port 8765 (VERIFIED-LIVE-RETRIEVAL, VERIFIED-LIVE-8765):** Content Rewards, method above, 2026-12-15 21:08:32–21:08:47 UTC: **59 campaign links on the page; 56 listed and saved; 8 confirmed open on their own pages; 56 shown (top 12 on Today, the rest on request); 3 excluded** (their cards could not be read: layout not recognised; reason shown); **0 failures**; 0 closed or exhausted at that moment. Unknowns stay unknown: minimum views, source material and editing workload are never read, platforms/payout limits only for the 8 whose page was read. The other six marketplaces: **no listings** (manual / restricted / unsupported, stated as such, never as "none open"). Top live recommendations at that moment: Spyro A Realm Beyond (Clipping Culture, $2.00/1K, $34,908 of $41,000 left), Freecash Christmas Road Trip, Mumford & Sons live performance, Sad Baby X Nook Nooks, TROLLHEIM, Eneba, Kim Constable fan page; the Samsung campaign was listed (not yet re-verified in that refresh) at rank 12.

Ranking (explainable, no invented earnings): interest fit (30; business/entrepreneurship, technology/AI, podcast/interview, informational, matched on word starts), rate (25), budget left (20), freshness (10), requirement clarity (15, only once its page is read). Components that cannot be assessed are listed as unknown and **not scored**. Confirmed-open campaigns are shown before merely-listed ones. Candidly: with only the card (no page read) the subject fit is mostly unknown, so many top results are ranked on rate/budget more than on your interests; this improves as more pages are verified (8 per refresh, never repeated within 6 h).

UI actions, all VERIFIED-LIVE-8765 (`e2e/promising-flow.cjs`, 15/15 incl. after restart): Open original listing (`target=_blank`, `rel="noopener noreferrer"`, direct canonical URL; the popup opened the exact listing and its title matched), Inspect, Import into Campaigns (the existing intake; reads that one public page; never joins), Refresh (a second click inside 10 min is declined), Dismiss/Restore (persistent, also across a restart: verified), marketplace source status with dated research. Today does not wait on any marketplace (the list is read from the saved copy; it loaded in ~200 ms). Background refresh only when the saved data is > 6 h old.

**Side effect to know about:** the 15-step proof imported one real campaign into your live Campaigns, **"Clipping Culture Clipping Campaign: Up to $2.00/1K Views Before Fees"** (`cmp_c984f91ab`, the Spyro campaign; named from the page title by the existing intake). It was not joined. There is no delete-campaign control, so it remains; ignore it or tell me to handle it.

## 5. Regression testing (actual numbers)

| Suite / proof | Result | Evidence type |
|---|---|---|
| App suite (`app/tests`) | **887 passed, 0 failed, 0 skipped, 1 warning** (a third-party `httpx` deprecation). Baseline at the start of this assignment 804; this work adds 83 | unit/integration (marketplace pages are saved fixtures) |
| Project suite (`tests`) | **459 passed** (baseline 459) | unit |
| Fork `C:\dev\clipsmith` | unmodified, suite not run | n/a |
| Ready-to-Post browser proof (isolated 8777) | 23/23 + 6/6 after restart; original MP4 hash unchanged | isolated browser |
| Intake browser proof (isolated 8777, local fixture page) | 13/13 + 4/4 after restart | isolated browser |
| Watermark rule UI (isolated 8778) | 8/8 | isolated browser |
| Samsung acceptance (isolated, then **8765**) | 14/14 and 14/14 | isolated and port-8765 browser |
| Promising Campaigns (isolated, then **8765**, real links) | 15/15, 15/15, and 2/2 after restart | isolated and port-8765 browser, live retrieval |
| Live smoke (8765) | 9/9 | port-8765 browser |
| Migration `0012` | up, re-run over finished work, downgrade, re-up (pytest); rehearsal on a copy of the real backup | integration |

Discovery unit tests cover: parser against a saved real page (57 cards, ranges, pools, overlay-only cards), hostile text stays data, money parsing, ranking components and unknowns, rate limiting, shortlist limit, no retries, failed list vs "no open", closed/exhausted exclusion, conflicts, dedupe, persistent dismissal, import without joining, 404s. Known weakness: no front-end unit tests (the browser proofs are the front-end tests).

## 6. Deployment to port 8765

**Diagnosis before change (VERIFIED):** the normal app was `…\app\.venv\Scripts\python -m backend.run --no-browser` (pid 57852, listener 56940), started 15:07, working directory inferred as `C:\dev\clipping-biz\app` (a process's cwd and environment cannot be read here), data `app\data\clipops.sqlite3` (default; no env overrides), front-end `app\frontend\dist` (content-ops build `index-DXUEuElC.js`), worker child 36708, **no active jobs** (65 succeeded). **A stray, older worker (53480, started 12:05, orphaned from an earlier restart) was also polling the same database with stale code.** It was stopped with the app (it would otherwise have run old code against the migrated database); I stopped it because it belongs to the same data directory, not because I started it. The demo instance is on 8777/8778 with separate data; the normal app was never pointed at it.

**Backup (VERIFIED):** SQLite online backup (WAL-aware) of the live database, new unique folders (earlier backups untouched): `app\data\deploy-promising-20261215-160029\` and `app\data\deploy-promising-20261215-160538\` (taken immediately before the stop). Integrity `ok`, 0 foreign-key violations, revision 0011, sha256 `b8d171921a8370b34bdf8287724c460a498ec108d99b0550285b11298bc2c600` (`SHA256.txt`, recomputed and equal), 1,572,864 bytes. Counts: 4 campaigns, 10 clips, 30 versions, 7 approvals, 2 sources, 5 requirement versions, 31 assessments, 439 check results, 65 jobs. A manifest of all 30 version files (each matches its recorded hash) and 7 approvals is stored beside it, with the previous `dist` (`previous-frontend`).
**Restoration and migration rehearsal (VERIFIED, isolated copy `app\data-rehearsal-*`):** the backup was restored to a separate folder, migrated 0011 → 0012 with the real migration code and opened with the app's models: integrity ok, no existing table changed in row count, new tables `opportunity` and `marketplace_status`.
**Deploy:** front-end built to `dist-deploy`, old `dist` kept as `dist-old-20261215-160538`, backend and front-end started from the same working tree with the same command; migration `0012` applied at start. Launch logs: `deployed.out.log`/`.err.log` in the backup folder (the `.err.log` holds only two harmless Windows asyncio "connection forcibly closed" lines from a test browser closing sockets; no application error; the two restart logs are empty).
**Verification (VERIFIED-LIVE-8765):** `/api/health` → commit `a930956`, assets `index-DsHIU0mg.css`/`index-eB5LSmPe.js` (the files `index.html` references), DB revision 0012. Counts after: campaigns 4 (+1 later import), clips 10 (+G01), approvals 7. Existing rows identical in `approval`, `clip`, `assessment`, Serhant `requirement_version`/`source`/`asset`; the 30 pre-existing version files and all approvals identical (manifest diff), new files: `ver_f2a88a5f5e` only. Test finance excluded: money view shows 0 realized, 0 costs, 0 publications. Restart persistence: the app was stopped and restarted twice (no computer reboot); the saved recommendations, the import and a dismissal all survived; the owner's browser sign-in token file is unchanged.
**Rollback plan (not needed):** stop the new app; restore `dist-old-*` as `dist`; `alembic downgrade 0011` (the downgrade drops only the two new tables; tested) or restore the backup database if anything else is suspected; start the previous commit `7eb1409` from a `git worktree`. Rollback was not triggered.

**Not done / honest limits:** the unexplained earlier auto-migration of the live database to 0011 (found at the start) and the owner's ongoing activity in the live DB (25 → 28 → 30 versions) were observed, not changed.

## 7. What is not done

- Only **Content Rewards** can be read automatically; Whop is covered through it; Vyro (terms), Clipster (no permitted feed) are manual links; Mainstage and Stride could not be identified. **The criterion "real discovery from every listed marketplace" is unmet for those, for external reasons.**
- 3 of 59 Content Rewards cards could not be parsed and are excluded with a reason.
- Samsung: hands-visible requirement cannot be met by this footage; rule and disclosure wording are unresolved; manual range and hook are my choices for you to review.
- Disclosure "prohibited-but-present" and "wrong-platform" are verified at package level (unit); there is no browser proof with a deliberately mis-marked file.
- Ready to Post on the live Samsung draft stops first at "only an approved version can be prepared" because it is (correctly) not approved; the rule/disclosure blocks themselves are shown on the draft (`blocks_ready_to_post: true`) and proven at package level, not by approving a draft.
- Interest ranking is weak until a campaign's own page is read; a better source of campaign category/description would need a permitted API.

## 8. Decisions for you

1. Samsung: confirm the watermark rule from the campaign brief (or tell me it is optional/prohibited) in Campaigns → watermark card.
2. Samsung: choose the disclosure wording (the app will not invent one) and approve or change the hook.
3. Do you want the imported Clipping Culture campaign kept?
4. Try Vyro/Clipster by hand? Provide a Whop API key only if you want official-API coverage.
5. TJR source file, and the older open items in `docs/content-ops/REPORT.md`.
