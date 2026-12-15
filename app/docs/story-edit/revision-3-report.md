# Revision 3: intake, disclosure, editorial defaults, audio (2026-12-15)

Branch `app-story-edit`, local commits only. Proven in the normal app on `:8765` (owner instance) and, for posting packages, on a rehearsal copy of the owner data (`:8771`).
Evidence labels: VERIFIED = command, test or screenshot reviewed; INFERRED = derived; UNKNOWN = not checked.

## What Casey needs to decide (only these)

1. **A TJR source.** The app cannot get TJR footage itself, by design: YouTube offers no supported unauthenticated way to list a channel or download a video, the campaign's "Reference materials (4 files)" are visible only after joining, and the finished clips on the campaign page are other clippers' work. Give the app **one exact video URL** from a listed TJR channel (it checks the channel publicly through YouTube's oEmbed, then asks for the file), or the path of a file you are allowed to use (for example a reference file downloaded with the campaign's own button). Nothing was authorised on your behalf.
2. **A no-watermark export for TJR.** The TJR brief bans logos of any kind. The renderer's finish step always burns a platform watermark, so production for TJR is blocked with that exact reason. Lifting it means changing the frozen engine's finish step. I did not.
3. **TJR disclosure wording, partner (if the wording needs one) and whether each of your accounts offers the platform's paid-partnership setting.** The brief states none of them, so the app shows a blocker and will not render or mark Ready to Post until you choose from the wordings Content Rewards accepts (Campaign page, "Paid-promotion disclosure").
4. **Optional:** re-render approved Serhant clean versions with the safe disclosure layout (see Disclosure). Their approvals are untouched.

## 1. Campaign intake — VERIFIED

- Casey's "no source footage" error was reproduced on a fresh instance with the old app: the campaign was named from a page's search-engine title ("Reach Clipping Campaign: $0.50/1K Views Before Fees"), the budget total was read as the amount spent, reachclipping.com was rejected, and the only message was "No source footage is registered".
- Now two pasted links (campaign page, requirements page) save the campaign and show the imported rules and the channels the brief names as **places to look, not footage**. Link kinds are kept apart: campaign page, requirements page, channel, specific video, direct downloadable asset, shared file. A video is checked publicly against the listed channels (oEmbed); a video on someone else's channel is flagged, never accepted. A channel is never treated as production-ready. A direct asset is fetched only after an explicit confirmation, over https, to a public address, size-capped, and registered **unauthorised**.
- On the owner instance the existing TJR campaign (made by the old import with the search-engine name) was renamed to "TJR $100,000 Clipping Campaign" (audited, `campaign.renamed`; a name you typed is never replaced), rules were imported tagged "read from the page, not confirmed", and the readiness card says exactly why production cannot start (no footage, channel is not footage, logos not allowed, wording not chosen).
- Live rules read for TJR: logos not allowed, AI-generated content not allowed, `#TJR` required, content may come from any video/stream/clip featuring TJR, must feature TJR, 5,000 minimum views, TikTok/Instagram/YouTube, audience rule, thumbnail rule.
- Tests: `test_sourcing.py` 43; browser flow `e2e/intake-flow.cjs` 8/8 on an isolated instance (two real pages, a real oEmbed check, a nonexistent requirements page, a real direct-asset fetch of a CC0 file) and R1–R3 in `e2e/owner-r3-flow.cjs` on `:8765`.
- Not done: a fresh TJR Story Edit. No permitted source is available (decision 1), so no TJR proof was fabricated.

## 2. Disclosure — VERIFIED (code, tests, screenshots); UNKNOWN for what the platforms' menus look like today

Source: https://contentrewards.com/ftc-compliance (guide last updated 2026-11-13, read 2026-12-15) + campaign brief + platform. Five things are kept apart in the plan and in the Publish card: on-screen overlay (required), written disclosure at the top of the caption (required, before the hashtags), the platform's native setting (required where offered; **you set it by hand, the app never taps it, and it does not replace the other two**), spoken disclosure (conditional: if you appear or speak), thumbnail (conditional, YouTube).

- Wording is a per-campaign choice among the guide's accepted forms (`#ad`, "Paid partnership with [partner]", "Sponsored by [partner]", "Advertisement", "I was paid to post this"). `#collab`, `#sp`/`#spon`, "thanks to", vague "partnership" and brand tags alone are refused. A wording that names a partner is refused until the partner is given. Serhant keeps its earlier default, labelled "not a campaign rule".
- Unknown wording, partner, or platform not allowed by the campaign: Ready to Post is blocked (`disclosure.wording`, `disclosure.platform_allowed`). A caption that does not start with the wording is blocked. Production is blocked until a wording is chosen, because the overlay is burned into the opening.
- The overlay check now reads the render's own subtitle record (text, start, duration, position) and the effective headline position. It says so: read from that record, not measured from pixels.
- **Defect found on the real export:** the preset's disclosure box overlapped the headline box on P03 (disclosure ends about 286 px from the top, headline starts about 268 px of 1920). Fix: derived presets (never edits the shared file) and story renders on named profiles move the disclosure up two steps and one size larger (`disclosure_y -2`, `disclosure_size +1`; bounded so it can only move up and grow). Existing approved clean versions still carry the overlap; the package check shows it as "needs attention" with the numbers, not as a blocker.
- Menu instructions for Instagram, TikTok and YouTube follow the guide's descriptions; the card says the menu names change between app versions and must be confirmed in your app.
- Tests: `test_disclosure.py` 26.

## 3. Editorial defaults — VERIFIED

- The floating figure badge (`stat_chip`) and the blurred full-frame reframe (`wide_view`) are flagged `owner_retired` in the technique catalog (history and evidence kept). The planner never offers them, the validator and the revise operation `use_figure_instead` refuse them, and the planner prompt now says so. Proven on the live app: both old plans come back "rejected by the owner and is not used".
- No replacement badge was added. For the number in P03: a subtle push-in on the spoken payoff only (default zoom lowered 1.09 to 1.06; catalog 1.5.1).
- **One P03 correction** (not a batch): `ver_6a8ffa8d26` = P03 v7, plan `stp_31cafb5ec6`, made from the clean v1 `ver_p03_v35`; push-in 2.70–4.58 s at 1.06, no badge, no wide view, no music, no effects. The clean version and all earlier versions and approvals are untouched.
- Frame review (frames viewed: `docs/story-edit/r3/p03-compare.png`, `p03-fix-top-pair.png`): badge gone; disclosure and headline no longer touch (gap about 20 px at 0.3 s); the push-in is slight and the speaker stays centred; captions sit below the chin at chest level; the account chip is clear of the captions.
- Face-box measurements (`p03-checklist.json`, INFERRED from face boxes): eye line 0.43–0.48 of the whole canvas (about 0.29 of the picture under the reserved headline band), so "upper third" holds for the picture area, not the full canvas; head top stays below the headline (estimate 16 px at 2.9 s while the push-in begins, by eye about 24 px; the headline leaves at 3.0 s); chin 0.58–0.64, captions below. Not changed: the renderer preset.
- Real cutaway: none shown. The only library footage was other moments of the same host, and no helpful cleared asset exists for this beat, so the app skips it (contextual B-roll rules unchanged).

## 4. Audio — VERIFIED (files, library, rights, browser playback); UNKNOWN (taste: **I cannot hear**)

- All 21 earlier library items (7 music, 11 effects, 3 footage shots) are archived from default browsing and from the planner's recommendations (migration 0010: `archived_at`, `archive_reason`). Nothing was deleted: files, hashes, rights records and every version that used them are kept. "Show archived too" and "Restore" exist; new edits cannot pick an archived asset.
- New audition set, generated by `scripts/make_audio_beds_v2.py` (numpy, deterministic, $0, no samples, loops or third-party audio, not an imitation of any recording): five 40 s beds with a groove, a chord progression and a motif each, plus four effects. Provenance is the script plus `config/audio/rights/audio_beds_v2.json`. They are marked **local preview only** (not confirmed by you, no campaign clearance) and the app refuses them for posting (publication check returns 409).

| Bed | Feel | Tempo / key | Mean level |
|---|---|---|---|
| Pocket Funk | upbeat funk, syncopated bass, chord stabs, lead motif | 100 bpm, E minor | -14.3 LUFS |
| Soft Hop | swung lo-fi hip-hop, electric-piano chords, bell answers | 84 bpm, D minor | -14.2 |
| Night Drive | four-on-the-floor house, pumping pad, arpeggio | 120 bpm, A minor | -11.8 |
| Pluck Stroll | acoustic-pop strum, rim click, whistle-like tune | 108 bpm, G major | -13.1 |
| Dark Trap | 808 riff, rolling hats, bell line | 140 bpm half-time, F# minor | -9.7 |

  Effects: Soft Whoosh 0.9 s, Sub Drop 1.2 s, Short Riser 1.6 s, Double Pop 0.35 s.
- Measured only: all five decode and play in the app's player at 40.0 s; no clipping; they differ in spectral shape (pairwise distance 0.23–0.93, the closest pair being Pocket Funk and Night Drive). The first versions put 66–81% of their energy under 120 Hz (a hum risk); I rebalanced until the mid range carried 32–64%. Whether they sound good, catchy or different enough is **your ear's call**. If none is right, tell me which is closest and what to change.
- The dialogue-first mix you liked is unchanged (music under the voice, ducking). The corrected P03 uses no music.
- Recognisable sounds (Momentrix short, Voice Tap): saved as **creative references only** (Assets, Trend references), not renderable, not downloadable. The workable route: attach the reference to a clip as "suggest I add it in the app"; the exported file stays dialogue-only and you pick the sound inside the platform's own editor when posting, where the platform has licensed it. Commercial and campaign use of any such sound is **UNKNOWN** until you verify it on the platform; the app marks it in the audio handoff.

## 5. Real-flow proof and safety

- Before touching the owner database: online backup `app/data/backup-2026-12-15/clipops.sqlite3` (integrity ok, sha256 86b982f9…d1d739, snapshot taken), rehearsal on a copy, then migrations 0009 and 0010 on the live file. Snapshot compare: 7 approvals identical, 21 version records and file hashes identical, counts unchanged. Alembic is now at 0010.
- Browser flow `e2e/owner-r3-flow.cjs`: 8/8 passed (paste TJR links; blockers; disclosure card on each platform; Serhant default label; archived and new audio incl. real playback; rights; package disclosure on the rehearsal copy; no console errors). Screenshots in `app/e2e/shots-r3/`.
- Side effects on the owner data, all additive: the TJR campaign now exists with imported rules (renamed as above), 21 assets archived and 9 added, two trend references added, one P03 version (v7) and its plan, and two empty "refusal check" plans from the proof of the retired techniques. No approval, post, upload, join or submission.
- Tests: app 693 passed; fork 523 passed / 1 skipped; project suite 459 passed (all three suites run on the final code).

## Next step

Send me: (1) one exact TJR video URL or file path you may use, (2) your decision on the no-watermark export, (3) the TJR disclosure wording (and partner, and whether your accounts offer the native setting), (4) which of the five beds is closest to the feel you want, or what is wrong with all of them.
