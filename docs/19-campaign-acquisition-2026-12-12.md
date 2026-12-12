# Campaign assets, compliance assessment and Gate A reassessment — 2026-12-12

> Continues from the frozen methodology (commit f3f22a6, tag `pilot-methodology-frozen`). Nothing was joined, submitted,
> posted, bought or contacted; spend is still $0. Source footage, watermarks, examples, briefs and the isolated reference
> file live under `campaigns/` (git-ignored; only `campaigns/README.md` is tracked). Evidence labels as before.
> **Important gap:** the Higgsfield brief text (and its 23 suggested moments) was **not** in the message or on disk; only
> the owner's summary of it was. Everything below about Higgsfield rules is "as relayed by the owner".

## 1. Serhant watermarks (VERIFIED by download + visual inspection)
| Platform | File (original, untouched) | Shows | Size / alpha |
|---|---|---|---|
| YouTube | `7aad8524-…280.webp` | YouTube logo + `@InsideDealPodcast` | 1322×208 WebP, alpha |
| Instagram | `f3350f37-…b1.webp` | Instagram logo + `@insidedealpodcast` | 1304×208 WebP, alpha |
| TikTok | `c79af910-…139477ef2124.webp` | TikTok logo + `@InsideDealHQ` | 1068×208 WebP, alpha |

Mapping came from looking at the images, not the URL order (which happened to match). All three are valid WebP with an alpha
channel (dark rounded pill with white text, so legible on any background). PNG copies (RGBA, same size) are in
`watermarks/converted/` with previews and a contact sheet; originals plus SHA-256 are recorded in `manifest/campaign.json`.

## 2. Higgsfield watermarks
Found in `C:\Users\chudl\Downloads` (two files; nothing else relevant there, other files untouched and unopened):
`20vc podcast higgsfield black.png` (1993×615 RGBA: lime pill "HIGGSFIELD AI" above a black pill "20VC PODCAST") and
`… white.png` (1993×549 RGBA: lime pill above white italic text on transparent, so it needs a dark background). Copied to
`campaigns/higgsfield-20vc/watermarks/original/`; SHA-256 **identical** to the same-named files in the official Drive
watermark folder, so they are the official assets. The Drive folder contains only these two.

## 3–4. Authorized source footage (VERIFIED)
WeTransfer link was live (`state: downloadable`, no expiry, uploaded 2026-09-29), one file, 1,172,342,182 bytes, fetched
through the transfer page's own download endpoint (no login, no workaround). Disk free beforehand: 764 GB.
| Item | Value |
|---|---|
| File | `campaigns/higgsfield-20vc/source/higgsfield-mashrabov-4k.mp4` ("The Untold Story of Higgsfield - Alex Mashrabov - 4K [jszn8rFtxm4].mp4") |
| SHA-256 | `84ca83a0f041c53ae23887aa3df5211c7134aa28e013e443f0494904a2f0eb10` |
| Duration | 4,542.3 s (**75.7 min**); YouTube page reports 4,542–4,543 s, so the supplied file and the timestamp reference align |
| Video / audio | AV1 3840×2160 24 fps; AAC stereo 44.1 kHz; decodes with the local FFmpeg |
| Authorization evidence | owner's statement that the campaign requires clips cut from the supplied files; saved transfer page; the brief screenshot that states it was **not** supplied |

**Episodes available:** Higgsfield: **1** (75.7 min, two-person studio interview). Serhant: **0 confirmed** (see §8).

## 5. Manifests
`campaigns/*/manifest/campaign.json` (requirements, pay, watermark mapping, rejection triggers, unresolved list),
`campaigns/higgsfield-20vc/source/acquisition.json`, and `tracker/manifests/hf20vc-mashrabov.json` (validated with
`python -m clipcore.manifest`). The validator's verdict: **1 of 3 episodes; `scope_allows_internal_evaluation` unconfirmed
(owner must confirm the brief/permission allows internal evaluation copies that raters watch, nothing posted); no
positive-control moments (arm F would be skipped).** No Serhant episode manifest can exist without a source.

## 6. Official editing examples (VERIFIED by inspection; inspiration only, kept local, never reposted)
Four 1080×1920, 24 fps clips, 33–74 s (example 03 at 74 s is itself **over** the campaign's 30–60 s limit). Observed:
single speaker framed tight and vertical, cutting between guest and host; 1–3 word captions in white bold italic, centred
around the lower-middle, with key words/numbers in yellow or red; a red rounded hook box with white text for roughly the
first 3–4 s (placed mid-frame in two examples); stock b-roll and small icon/graphic inserts while the speaker keeps
talking; a dark gradient at the bottom. **No Higgsfield watermark appears in the sampled frames of any example**, so
watermark size and placement cannot be learned from them. Clipsmith covers the captions, highlights and hook box; b-roll
and graphic inserts are beyond it and are not required by the relayed brief.

## 7. Suggested-moment reference file
`campaigns/higgsfield-20vc/reference-isolated/suggested_moments.json` exists with the schema and status
**NOT_PROVIDED**: zero of the 23 moments could be extracted because the text was not supplied. Nothing was fabricated. It is
isolated from the selection code path (arms read only `prepared/candidates.json`), and the pilot runs with no brief text.
After selections are final the overlap with these moments is an exploratory diagnostic only, and does not replace arm F.

## 8. Unresolved authorization questions
- **Serhant source: not established.** The page, brief box and Google Doc (screenshots viewed) say "use real campaign
  footage" and name the conversation with host Sam Schneider, but give **no episode, link or file**. Public YouTube
  availability is not authorization. **Owner action.**
- Higgsfield: the rule "clips must be cut from supplied files" is owner-relayed; brief screenshot pending; permission for
  internal-evaluation copies unconfirmed.
- Both: new-account/follower/age rules, cross-posting of one clip to several platforms, deadlines, AI-assisted editing of
  real footage (only AI-*generated* footage is banned in Serhant; AI-assisted captioning/selection is not mentioned), platform
  paid-promotion disclosure, approval procedure. **Silence is not permission**; none inferred.
- **Disclosure conflict check:** nothing relayed forbids or hides paid-promotion disclosure, so neither is rejected on that
  rule. Neither brief mentions disclosure either, so our standard stays and is flagged for the owner to confirm in the brief.

## 9. Whop versus Content Rewards (public sources; nothing submitted)
Content Rewards' own pages (Dec 4 article, `llms.txt`) say it ran on Whop until it launched its own app in **August
2026**, that creators now sign in at contentrewards.com, "post your clip … submit the link in the app", and that **Whop only
processes withdrawals**. The Higgsfield campaign launched Sep 29, 2026, after that move, and a Dec 3 article describes it with
"no application step". Most likely the brief text was reused from the earlier Whop-hosted version (INFERRED); Content Rewards is
the submission mechanism, and no separate Whop membership is indicated. **Not proven for this specific campaign**: the owner
should confirm the campaign page shows a "Submit clip" button (as Serhant does). If it does, ignore the Whop wording; I did not
contact support.

## 10–11. New-account eligibility and cross-posting
Neither relayed brief states a follower, account-age or application requirement; Higgsfield says page type "any". The owner
joined Serhant without an application; the public Dec 3 article says no application step was listed for Higgsfield. Content
Rewards' platform-wide rule: no follower minimum (earlier survey). **UNVERIFIED** that a brand-new social account will be
treated the same by the platforms or the brands. Cross-posting: Serhant lists three platforms with separate platform
watermarks (so one clip is posted three times with three renders); Higgsfield lists Instagram and YouTube. Whether the same
clip may be posted on several of one's own accounts, and to both campaigns' brands, is **not stated**.

## 12. Compliance matrix and minimum pipeline changes (not implemented; development freeze stands)
| Requirement | Today | Enforceable before render? |
|---|---|---|
| Platform-specific watermark (Serhant ×3, Higgsfield ×2) | **Missing**: Clipsmith has no overlay for it | Yes (file choice + presence check) |
| Continuous watermark, size, safe placement, away from corners | **Missing** | Yes |
| Caption/watermark collision | Captions at `position_y` 0.70; no reserved watermark band | Yes (geometry in config) |
| Accurate English captions; highlighted words/numbers | Supported (Whisper captions, karaoke highlight, `keyword_color` for numbers) | Mostly; accuracy needs a human spot-check |
| 30–60 s clips (Higgsfield) | Supported by pool length config (`min_s/max_s`) | Yes |
| Truthful on-screen hook, strong first 2 s | Headline box supported; text is model-written | Truthfulness needs human check (quote check exists) |
| Required tags/hashtags, original caption | **Missing** (manual) | Yes (template per campaign × platform) |
| Paid-promotion disclosure (overlay + caption + platform toggle) | Overlay supported (local patch); caption/toggle manual | Overlay yes; toggle only at posting |
| Disclosure vs hook/watermark layout | Disclosure top-left 0.115; headline must move lower | Yes (config) |
| Source authorization | Manifest + validator | Yes |
| Engagement ≥ 0.8% / 0.2%; audience geography ≥ 40%; ≥ 1,000/2,000 views; 30-day retention; likes visible; demographics; organic only | Not controllable | **No: post-publication analytics** |
| Submission (post link in app), payout rounds | Manual by owner | No |

**Smallest changes, for approval (estimates are my engineering judgment, not measured):**
1. **Watermark overlay patch in the Clipsmith fork**: a `watermark:` config block (file per run, width %, x/y %, opacity) adding one
   input and one `overlay` at the end of the render filter graph, with tests that read back frames. About **2–3 h**.
2. **Reserved layout bands and a check script** (disclosure top, hook, captions at 0.70, watermark band clear of faces/UI) as
   config presets plus a frame-based check for watermark presence and caption overlap. About **1–1.5 h**.
3. **Per-campaign caption/tag generator** from the campaign manifest (`#ad` first, required tags, original text slot). About **1 h**.
4. Pool length: config only, **0 h**.
Total about **4–5.5 h**, only for production renders. The uniform benchmark render stays as it is (no watermark, no hook, no
disclosure, same treatment for every arm); production renders are a separate path.

## 13–15. Gate A reassessment
- **Gate A: NOT YET PASSED.** Confirmed authorized episodes: **1 of 3** (Higgsfield×20VC, source in hand). Serhant would add **1**
  if its source is identified; it is a single conversation, not a library. Multiple clips from one podcast are not counted as
  several episodes. So even with both, the total is **2**, one short of the frozen three.
- **A third campaign is needed regardless.** Recommended from the existing shortlist: **Gurudev Podcast Clipping** (Clip Farm,
  public page today: accepting, $9,447.76 left of $9,600, $1.25/1K, Instagram/YouTube/X, max $250, launched Dec 9; same brand as
  Higgsfield so likely the same brief-and-source style). Caveat: its topic must pass the claims filter. I did not read its brief.
- I will not reduce the pilot to two episodes without approval.

## Commercial data points gained (measured twice, operator figures)
Higgsfield: 1,196 approved clips from 355 creators, ~1.5M views (≈ 1,250 views per clip) from the same interview, about
$1,680 used on Dec 3 and $1,959 used ($2,040.51 left) on Dec 12: **very crowded, slow drain (≈ $30/day)**. Serhant: $1,133 used in
9 days (≈ $125/day, ≈ 30 days left at that pace), 71 creators, 980.5K views. Gate B stays provisional.
