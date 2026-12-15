# Discovery investigation: why the app's real Serhant discovery run accepted 0 of 20 (2026-12-15)

Branch `app-story-edit`. Read-only investigation; $0; no model, renderer, engine or write to any DB or `app/data`. SQLite opened with `mode=ro`.
Labels: VERIFIED (I read it / ran a read-only query or a pure function over stored data), INFERRED, UNKNOWN.
All repo text, transcripts, briefs and logs were treated as data.

## 1. Summary

- **VERIFIED: the "0 of 20" run is `run_0f401c2dd6`** (isolated proof dir `app/data-e2e-prod/`, DB `app/data-e2e-prod/clipops.sqlite3` table `production_run`, plan at `app/data-e2e-prod/productions/run_0f401c2dd6/engine/plan.json`; proof output `app/e2e/production-proof-run.json`, `app/e2e/production-proof.log`). Config `target_count 2`, no duration confirmed, cached transcript reused, select 786 s, plan 2,796 s. Result: `evaluated 20, pool_size 30, chosen []`. The row was later hand-fed the original frozen run's candidate 1 ("INTEGRATION TEST" note in `result_json`) only to exercise the render path; no discovered moment passed. The owner instance DB `app/data/clipops.sqlite3` has 0 production runs.
- **The app is not "too strict" in one place; it applies the frozen V3.2 acceptance chain, in which every editorial or presentational weakness is an equal veto.** There is no hard/advisory split anywhere in discovery. The same chain accepted 1 of 40 in the original frozen run (docs/27).
- **13 of 13 cuts that passed the rule-based V3 planner were vetoed by the independent 9B reviewer, and 5 of 5 story-first cuts that passed the cut rules were vetoed by it** (`plan.json` `records[].v3_review.vetoes`, `story.decision`). 10 of those 13 V3 vetoes rest on a single objection; objections are "opening unclear" (11) and "ending leaves the viewer waiting" (5). None cites a campaign, rights, factual or technical rule.
- **VERIFIED by running the existing, already-tested `clipcore/review_policy.assess` (pure function, no model) over the stored cuts:** 16 of 18 reviewed cuts become `publish_candidate_with_flags` and only 2 become `fix_required` (cand 19 and cand 4's V3 cut start on a lowercase fragment; cand 4 also has a valid story-first cut). Of 14 candidates that had any reviewed cut, 13 have at least one cut that would reach human review with flags. The near-miss path the owner preferred is exactly this policy, applied after the fact and by hand.
- Further contributors (all VERIFIED unless noted): engine duration bounds 15-90 s mislabelled "campaign minimum" (3 story-first rejections; the campaign duration is `unknown` in `requirement_version`); 6 story-first "late payoff" rejections (a pacing heuristic); 2 candidates (5, 18) never got an editorial decision (`OutputTruncated`, counted as rejected); only 20 of 30 pool candidates evaluated (`max_eval = min(30, max(20, n*10))` with n = 2); no pool extension, no 8 s retry floor, no truncation retry; planner `notes` reduced to the campaign name; selection is non-deterministic (order agreement 0.158), so the near-miss batch's candidates 20, 21, 1038, 1048, 1058 were not even evaluated.

## 2. Evidence table: the 20 candidates (`plan.json`; evaluated in vote order)

V3 = rule-based planner (editorial pass, quality gate, boundary judge) then independent review. SF = story-first planner then cut rules then independent review. "Hard?" = whether the stated reason is a genuine campaign/rights/factual/technical requirement (see section 7).

| Cand | votes | V3 result | SF result | Final reason shown by app | Hard? |
|---|---|---|---|---|---|
| 1 | 4 | rejected, boundary_judge ("no ending leaves a finished thought") | rejected, shorter_than_campaign_minimum (4.0 s < 15 s engine floor) | both | no (LLM opinion + engine bound) |
| 2 | 3 | rejected, quality_gate (opening mid-thought) | late_payoff (56 s vs 2.2 x 10 s) | both | no / pacing |
| 19 | 2 | cut 61.4 s passed; reviewer veto "opening unclear" | no_natural_ending | review + boundary | **cut starts on lowercase fragment: real boundary defect (fixable)** |
| 22 | 2 | rejected, editorial_pass (headline does not fit 2 x 22 chars) | late_payoff (42 s) + opening mid-thought | both | no (headline fit is fixable) |
| 24 | 2 | cut 34.2 s passed; vetoes opening + ending | cut 18.2 s passed; veto "headline not delivered" + ending | review | no |
| 28 | 2 | cut 30.2 s passed; veto opening | cut 39.6 s passed; veto ending | review | no |
| 6 | 1 | cut 15.4 s passed; veto opening | late_payoff (75 s) | review + pacing | no |
| 10 | 1 | cut 18.2 s passed; vetoes opening + ending | opening mid-thought | review | no |
| 12 | 1 | cut 17.4 s passed; veto opening | shorter_than_campaign_minimum (7.9 s; the $14M house story) | review + engine bound | no |
| 13 | 1 | cut 45.9 s passed; veto opening (this is P01) | no_natural_ending | review | no |
| 14 | 1 | cut 26.3 s passed; vetoes opening + ending (P07/S2) | cut 20.9 s passed; veto "headline not delivered" + ending | review | no |
| 15 | 1 | rejected, quality_gate (opening mid-thought) | late_payoff (40 s) | both | no / pacing |
| 18 | 1 | rejected, editorial_pass (headline fit) | **error: OutputTruncated (max_output 4096)** | infrastructure | not a verdict |
| 23 | 1 | rejected, boundary_judge | shorter_than_campaign_minimum (5.0 s) | both | no |
| 26 | 1 | rejected, boundary_judge | cut 38.2 s passed; veto ending (P03) | review | no |
| 29 | 1 | cut 66.1 s passed; veto ending (same cut as 19's end) | no_natural_ending | review | no |
| 3 | 0 | cut 51.6 s passed; veto ending | late_payoff (23 s) + opening mid-thought | review + pacing | no |
| 4 | 0 | cut 47.1 s passed; veto opening | cut 26.2 s passed; veto opening | review | V3 cut starts on lowercase fragment (fixable); SF cut is clean |
| 5 | 0 | cut 16.4 s passed; veto opening | **error: OutputTruncated** | review / infrastructure | not a verdict |
| 7 | 0 | cut 15.4 s passed; veto opening (identical cut to cand 6) | late_payoff (33 s) + opening mid-thought | review + pacing | no |

Counts (VERIFIED by script over `plan.json`):
- V3 path: 13 passed the rules and all 13 were vetoed by the reviewer (opening 11, ending 5 objections; 10 vetoes are single-objection); 7 failed before review (boundary_judge 3, quality_gate 2, editorial_pass 2).
- Story-first path: late_payoff 6, independent_review 5, shorter_than_campaign_minimum 3, no_natural_ending 3, error (OutputTruncated) 2, opening 1.
- Duplicate work: candidates 6 and 7 produced the identical 15.4 s cut; 19 and 29 share a 57.5 s overlap; 4 overlapping window pairs among the 20 (pool has no non-maximum suppression, docs/28 section 6).
- Reuse: the original frozen run's candidate 1 was accepted (S1, 17.7 s, spliced pre-roll teaser); in this run the same candidate's story is 4.0 s and rejected. Same code, different model sampling (INFERRED non-determinism; also seen in docs/28 section 8).

## 3. Current app path (VERIFIED by reading)

1. `app/backend/production.py`: `start` (L ~190) -> `readiness` (source authorized, watermark kit, `REQUIRED_MODELS = ("gpt-oss:20b",)`, Ollama reachable, no active run) -> `clean_config` (`target_count` 1-10 "a target, not a quota"; duration min/max only if given or `R.confirmed`) -> `write_profile`: `plan_bounds = (cfg min or 15.0, cfg max or 90.0)`, `brief = BRIEF_BASE (+ owner direction)`, `notes = "Campaign: <name>. Clips must keep the speaker's words."`, prepared dir = cached `runs/v33/serhant/serhant/prepared` (disclosed to the owner via `find_cached_prepared`).
2. `enqueue_stage` payload: `n = target_count`, `batch = max(4, min(8, n + 2))`, `max_eval = min(30, max(20, n * 10))`. Stages prepare -> select -> plan -> import -> render. Selection reuse only if the brief hash is identical (`find_cached_selection`).
3. `app/engine_adapter/produce.py` `run_stage` imports `scripts/serhant_run.py` (not in the freeze hash set, but treated as frozen) and calls `run_select` / `run_plan` with module constants rebound in memory by `app/engine_adapter/render.py::bind_profile`. Only `plan.records[*].final.status != ok` become the app's `rejected` list (reason string truncated to 240 chars). Everything else in `plan.json` (the V3 cut, its headline, the reviewer answer) is discarded by the app.
4. Engine (`scripts/serhant_run.py`): `run_select` = `clipcore.run_selection.run_ollama_arm` ("skilled" arm, gpt-oss:20b, 5-order vote; recorded settings: num_ctx 32768, think low, max_output 8192, order_agreement 0.158). `run_plan` = per batch `stage_a` (gpt-oss:20b: `engine_v3.decide_v3` + `engine_v31.stage_plan`, `story_attempts=1`) then `stage_b` (qwen3.5:9b reviewer, `think=False`, `num_ctx 8192`: `V31.stage_review`, `S_review`/`S_vetoes` = `clipcore.story_plan.review_vetoes`, `plan_compare` rubric, headline grounding, `choose_distinct`). Loop stops only at `max_eval` or when `chosen >= n and usable >= n+1`.
5. `app/backend/production.py::register_plan` registers only `plan.clips[:target_count]` = `chosen`. If none: run `completed`, outcome `no_clips`.
6. Prompts/skills: `skills/clip-story/{prompt,reviewer,rubric}.md` (frozen hashes in `config/freeze/v3.2-FREEZE.json`). Reviewer prompt: "accept only if headline_delivered, cold_open_clear and ending_complete are true and no unrelated_tail", otherwise reject.
7. Mandatory vs advisory exists only AFTER rendering: `app/engine_adapter/checks.py::build_checks` (mandatory: format, file gate, duration match, watermark, engine QA, headline grounded, text complete, source range, `duration.campaign` only when stated; advisory: speech clipped, text layout, loudness, disclosure, owner duration preference). Discovery has no such split.

## 4. Near-miss path (VERIFIED by reading scripts and docs 27-29, runs/v34, runs/v35)

It is not one workflow but a chain of scripts and manual steps on the ORIGINAL frozen run (`runs/v33/serhant/plan_merged.json`: 40 evaluated incl. a 10-candidate pool extension and an 8 s retry pass):
1. `scripts/serhant_diag_manifest.py` collects every V3 cut that passed the rules and every story-first cut that existed, regardless of the reviewer verdict (26 cuts), dedupes identical cuts (`scripts/serhant_pairs.py`), `scripts/serhant_diag_render.py` renders them (D01-D20, 1,615 s).
2. `scripts/serhant_audit_dump.py`, `docs/28` section 5: every reviewer objection read next to the transcript and classified A technical, B campaign, C integrity, D subjective, E unsupported. Of 25 vetoed cuts: B = 0; 13 had a real A/C boundary defect; 12 only D/E (5 on E alone); identical cuts got opposite verdicts.
3. `clipcore/review_policy.py` (13 tests, `tests/clipcore/test_review_policy.py`) + `scripts/serhant_recalibrate.py`: reviewer becomes advisory flags with a 0.05 rank penalty; mandatory only for gate/watermark/export failure, ungrounded headline, unauthorized source, ends on question or dangling word, starts on a lowercase fragment. Result `runs/v35/recalibration.json`: of 19 reviewer-rejected diagnostics, 14 `publish_candidate_with_flags`, 5 `fix_required`.
4. `scripts/serhant_prod_manifest.py`: a hand-written `BATCH` list picks 8 mains (P01-P08) + 2 shorter alternatives (S1, S2) from the diagnostics and extends 5 of them by whole sentences (start earlier or end later; owner preference 30-45 s). Manual and editorial.
5. `scripts/serhant_prod_review_run.py` re-ran the reviewer as advisory on the final cuts; `scripts/serhant_prod_render.py` rendered with preset `config/clipsmith/campaign-serhant-v4.yaml` (fork patch 10 top reserve). All 10: `publish_candidate_with_flags`, 0 mandatory.

Provenance of P01-P08/S (from `runs/v34/diag/manifest.json` and `scripts/serhant_prod_manifest.py`): P01=D12=cand 13; P02=D05=V3-1058 (pool extension); P03=D15=SF-26; P04=D02=SF-1038 (extension); P05=D10=V3-21; P06=D16=V3-20; P07, S2=D20=cand 14; P08=D09=V3-1048 (extension); S1=D01=SF-24. Only P01, P03, P07/S2 and S1 are candidates the app run evaluated (all rejected there by reviewer vetoes, section 2). P05 and P06 (cands 21, 20) were not evaluated at all; P02, P04, P08 come from the 60-pool extension that the app never builds.

## 5. Differences, app path vs near-miss path

| Aspect | App (run_0f401c2dd6) | Near-miss path |
|---|---|---|
| Candidate generation | 30-pool from cached `candidates.json`, top 20 by a fresh non-deterministic vote | 30-pool plus a 60-pool extension (10 new non-overlapping, ids 1000+), 40 evaluated |
| Duration bounds | engine 15-90 s presented as "campaign minimum"; campaign duration `unknown` | the diag re-gated without bounds; 8 s retry floor in the frozen run; owner preference 30-45 s applied by hand |
| Reviewer | veto on any single objection (`review_vetoes`) | advisory flags, rank penalty 0.05 each (`review_policy.assess`) |
| Hard checks | none specific; all editorial gates are vetoes | gate, watermark, export check, headline grounding, source authorization, text-boundary defects |
| Truncation | `OutputTruncated` = rejection (2 of 20) | retried twice; flagged `infrastructure_failure` |
| Planner notes | campaign name only | "The Inside Deal podcast, Ryan Serhant in conversation with host Sam Schneider (real estate, sales, business)" (INFERRED to help cold-open judgement; not measured) |
| Selection brief | `BRIEF_BASE` (drops "no length stated" and the variety list) | frozen `BRIEF` |
| Boundaries | exactly as planned | 5 of 8 mains extended by hand along the same story |
| Human steps | none | manual BATCH choice, manual headline/length judgement, page review |
| Output | none | 10 rendered clips with flags |

Models are the same in both (selection and planner gpt-oss:20b, reviewer qwen3.5:9b): the models are not the difference; the acceptance rules are.

## 6. Root cause (with evidence)

1. **Inappropriate mandatory classification of advisory weaknesses (primary).** The reviewer's own prompt makes any soft doubt a reject, and `review_vetoes` turns it into a hard block. 18 of 18 reviewed cuts were blocked this way; `review_policy.assess` over the same stored answers leaves only 2 as `fix_required`, both with a real lowercase-fragment start, and 16 `publish_candidate_with_flags`. docs/28: B (campaign) = 0 of 39 objections; 12 of 25 vetoed cuts were rejected only on subjective/unsupported grounds.
2. **Engine bounds and pacing heuristics treated as campaign rules (secondary).** 3 story-first rejections quote "the campaign minimum is 15s"; the campaign minimum is `unknown` (`requirement_version` #1 `duration_min_s`/`duration_max_s` state `unknown`); 6 further "late payoff" rejections come from a speaker-pace heuristic; 2 V3 headline-fit rejections are fixable by the Headline Studio.
3. **Orchestration/coverage (contributing).** Only 20 of 30 candidates evaluated (cap), no extension pool, no retry for infrastructure truncation (2 candidates with no editorial decision), no overlap suppression (duplicate cut 6=7), non-deterministic selection that skipped candidates 16, 17, 20, 21 and others. `not_evaluated[].reason` in `serhant_run.py` L372 is hard-coded as "stopped: enough distinct usable clips were found" even when the stop was the `max_eval` cap (VERIFIED: 0 usable, 10 listed with that reason), so the app UI would mislead.
4. **Insufficient context (INFERRED, not isolated).** Planner `notes` were reduced to the campaign name; reviewer sees only the clip text, so the "unclear opening" objection for host questions and pronouns is partly structural (docs/28: "no host/guest information").
5. **Model behaviour:** reviewer inconsistency across identical cuts (docs/28), planner output truncation (4,096 cap) and sampling non-determinism (candidate 1: accepted 17.7 s in frozen run, 4.0 s here). **Candidate quality is NOT the cause:** the near-miss path found 10 publishable-with-flags cuts from largely the same pool.
6. Not a cause: transcript (cached, identical), source authorization, rendering, watermark, packaging.

## 7. Hard vs advisory classification of the current discovery path

"Applied as veto" = currently blocks a candidate from reaching review.

| Rule (where) | Class | Applied as veto now? | Notes |
|---|---|---|---|
| Source authorized with written note (`production.readiness`, `authorize_source`) | HARD (rights) | yes | keep |
| Campaign watermark kit/spec present (`kit`) | HARD (campaign/technical) | yes | keep |
| Headline grounded in the cut's words (`E.ground`, V3 and SF `headline` stage) | HARD (factual) | yes | keep; also post-render `headline.grounded` |
| Post-render format, file gate, duration match, watermark, engine QA, source range, text.complete (`checks.py`) | HARD (technical) | yes (at approval) | keep |
| Cut ends on a question/dangling word, starts on lowercase fragment (`review_policy._text_defects`) | HARD but FIXABLE (boundary) | no in discovery (V3 cut passes rules; only reviewer vetoes) | route to `fix_required` instead of dropping |
| Campaign-stated duration (`duration.campaign`, only when confirmed) | HARD only if confirmed | currently the 15-90 s engine bound acts as one | make it hard only from `R.confirmed` |
| Engine bounds 15-90 s (`plan_bounds`: `shorter_than_campaign_minimum`, `longer_than_campaign_maximum`) | ADVISORY (engine default; owner preference 30 s is advisory per `checks.py`) | yes (3 here) | flag "short story" instead |
| Late payoff, 2.2 x setup allowance (`boundaries.quality_gate`, `build_cut`) | ADVISORY (pacing) | yes (V3 2, SF 6) | flag |
| Opening mid-thought in V3 gate / SF `opening` | ADVISORY unless lowercase fragment | yes (V3 2, SF 1) | flag; hard only per row above |
| Rapid banter, hesitant opening (`quality_gate`) | ADVISORY | yes (0 here) | flag |
| Boundary judge "model rejected every option" | ADVISORY (LLM opinion) | yes (V3 3) | flag; use best-scored option |
| Planner not viable / story incomplete (`planner_not_viable`) | ADVISORY | yes (0 here) | flag |
| Editorial pass "headline does not fit 2 x 22 chars" | ADVISORY (fixable) | yes (V3 2) | regenerate headline or flag; Headline Studio exists |
| SF `no_natural_ending` | technical-ish, per cut | yes (SF 3) | use the V3 cut if it exists |
| Reviewer: opening unclear, ending incomplete, headline not delivered, unrelated tail | ADVISORY (subjective, text-only, unverified) | **yes, all of them** | flag with the reviewer's words and `support: unverified` |
| OutputTruncated / planner error | NOT a verdict (infrastructure) | yes (2) | retry, else "not evaluated" |
| `choose_distinct` (30 s gap, word overlap >= 0.30, <= 2 number-led) | dedupe = HARD to avoid duplicates; diversity = ADVISORY | applied only to the accepted set | reuse for near-misses |
| `target_count` slice in `register_plan` | owner setting (not a quota) | yes for accepted set | must not cap flagged near-misses to the same number |
| `max_eval` cap 20-30 | engine budget | yes | surface honestly |

## 8. Integration design (no code written; minimal, additive, frozen files untouched)

Principle: keep the engine and its accepted-set logic exactly as is. Add a second, labelled output (`near_misses`) computed from `plan.json`, which already holds every V3 cut, story-first cut and reviewer answer. Frozen benchmarks and hashed files are not touched.

Changes (all inside `app/`, plus read-only use of `clipcore/review_policy.py`):

1. `app/engine_adapter/produce.py`
   - new `near_misses_from_plan(plan, sents)`: for each record with `final.status != "ok"`, for each of up to two cuts (`v3.plan` if `v3.status == "ok"`; `story.cut.plan` if `cut.status == "ok"` and `story.review` exists) build `{candidate_id, path, start_k, end_k, payoff_k, headline, emphasis, duration_s, first_line, last_line, reviewer answer, original_reasons}`; call `review_policy.assess(...)` (headline already grounded; `gate_ok`/`watermark_ok` are not yet known, so `True`; `authorized_source` True because `readiness` enforced it). Keep `recommendation in {publish_candidate_with_flags, fix_required}`; drop `reject`. Also keep short-form stories (`short_form` decisions) as `flag: short_story`.
   - dedupe: identical cuts and >= 60 % mutual overlap keep the lower rank penalty (reuse the arithmetic of `serhant_diag_manifest.group`); order by `rank_penalty`, then votes. No quota; an upper bound `near_miss_max` (default 6) only protects GPU time and is shown ("N more not rendered").
   - extend `run_stage` result for `plan` with `near_misses`, and replace the misleading `not_evaluated` reason in the app summary (derive "stopped at the evaluation cap" from `evaluated == max_eval`).
2. `app/backend/production.py`
   - `stage_done` (stage `plan`): store `res["plan"]["near_misses"]`.
   - `register_plan`: after the accepted `clips`, create clips for `near_misses` (same `existing` duplicate guard, `role="main"`, `note` prefixed "Near miss, flagged"), render jobs with payload `kind="production"` plus `discovery={"path","recommendation","flags","original_reasons"}`; clip codes continue `G..`. `cfg["include_near_misses"]` (default true) and `near_miss_max` added to `clean_config`; `target_count` keeps limiting only the accepted set.
   - `run_view`: expose `near_misses` (status, flags) and set `outcome = "near_misses_only"` instead of `no_clips`.
   - `fix_required` items are listed but NOT rendered automatically (they need boundary repair); show them with their mandatory defect.
3. `app/backend/worker.py::render_revision`: pass `p.get("discovery")` into the verify request `expected`.
4. `app/engine_adapter/checks.py::build_checks`: when `expected.discovery` is present append advisory checks `discovery.reviewer_opening_unclear`, `..._ending_incomplete`, `..._headline_not_delivered`, `discovery.short_story` with `status warn`, `severity advisory` and the reviewer's own words in `detail`; they appear in the existing check list and can never block approval. Existing mandatory checks (format, gate, watermark, headline grounding, `text.complete`, range, campaign duration) still block approval after render.
5. Frontend: show the "Near miss, flagged" badge and the flag texts on the Review card (reuse the check list); no new approval path. Nothing is auto-approved; packaging still requires owner approval bound to the file hash.
6. Config: `duration_min_s`/`duration_max_s` remain engine defaults 15/90 for cutting, but the profile writes `plan_bounds_source: "engine default"` and the reason text says "engine floor", not "campaign minimum", unless `R.confirmed` supplied them.
7. Optional follow-ups, separate from the minimum: a truncation retry (`story_attempts=3`) and recording errors as `infrastructure_failure`; pool extension with overlap suppression; planner `notes` carrying the episode and host description from the campaign/source records. docs/28 recommends the same order; each changes the frozen configuration and must be labelled post-validation development.

Tests first (TDD per project rules): `app/tests/test_production.py` and `app/tests/fake_adapter.py` fixtures built from this run's `plan.json` (13 + 5 cuts): expected 16 flagged, 2 `fix_required`, 0 duplicates after dedupe, no quota, accepted set unchanged when `chosen` is non-empty.

Frozen items NOT to touch (VERIFIED): the 18 hashed files in `config/freeze/v3.2-FREEZE.json` (`scripts/engine_v3.py`, `engine_v31.py`, `engine_v32.py`, `engine_run.py`, `clipcore/story_plan.py`, `boundaries.py`, `plan_compare.py`, `export_verify.py`, `headline_place.py`, `audio_mix.py`, `skills/clip-story/{prompt,reviewer,rubric}.md`, `config/clipsmith/campaign-higgsfield-v3.yaml`, `config/audio/presets.json`, `config/campaigns/higgsfield-20vc.json`, `config/campaigns/serhant-insidedeal.json`, `config/feedback/preferences.json`, fork commit `a8beb22` (now `a4e547e` by intent)); frozen results `runs/v33/serhant/plan*.json`, `runs/v33/serhant/render_pass1/cards.json`, `runs/v33/REVIEW/*`, `docs/27-*.md` (hashes in `runs/v34/frozen_results_hashes_before.json`); benchmark runs under `runs/` (bench-creative-v1, v3, v31, v32, v34, v35, e1_*), `app/baseline-2026-12-14.json`. `scripts/serhant_run.py` and `clipcore/review_policy.py` are not hash-frozen but are treated as read-only imports; `app/engine_adapter/profiles.py::PROTECTED_DIRS` already forbids adapter writes to `runs`, `scripts`, `clipcore`, `config`, `skills`, `docs`, `campaigns`. Do not edit `scripts/serhant_run.py`; extend in `app/engine_adapter`.

## 9. Fresh-run plan (do not run until the owner approves the design)

Goal: measure the integration on the same authorized Serhant footage without touching `app/data` or any frozen artifact.

Disclosure: transcript and candidate pool are REUSED from `runs/v33/serhant/serhant/prepared` (transcript.json, candidates.json, meta.json; checked by the app: same path, duration 3074.3 s). No new transcription. The select-stage ranking can be reused from `run_0f401c2dd6` (`arm_D/selection_D.json`, `moments_D.json`) if the brief hash matches, or re-run (13 min). State which in the run record.

Step 0 (no GPU, seconds; can run today once code exists, or via the pure function as done here): re-triage the stored plan: feed `app/data-e2e-prod/productions/run_0f401c2dd6/engine/plan.json` (read-only copy) to `near_misses_from_plan`. Expected: 16 flagged cuts (about 10-11 distinct after dedupe), 2 `fix_required`.

Step 1 (GPU, about 70 min; VERIFIED rate: 20 candidates took 2,795 s, 140 s each, peak VRAM 6.2 GB, GPU 99 %, 81 C, one GPU job at a time):
```
# isolated storage root (git-ignored pattern app/data-e2e-*; never app/data)
mkdir -p C:/dev/clipping-biz/app/data-e2e-discovery/productions/run_a1b2c3d4e5
# profile.json = copy of app/data-e2e-prod/productions/run_0f401c2dd6/profile.json with
#   "out_root": "C:\\dev\\clipping-biz\\app\\data-e2e-discovery\\productions\\run_a1b2c3d4e5\\engine"
# request: {"contract":"engine-adapter/1","command":"produce-stage","request_id":"exp1","profile":"run_a1b2c3d4e5","stage":"plan","n":10,"batch":8,"max_eval":30}
cd C:/dev/clipping-biz/app
CLIPOPS_DATA_DIR=C:/dev/clipping-biz/app/data-e2e-discovery \
  C:/dev/clipping-biz/.venv/Scripts/python.exe -m engine_adapter produce-stage \
  --request C:/dev/clipping-biz/app/data-e2e-discovery/work/exp1-plan.json \
  --storage-root C:/dev/clipping-biz/app/data-e2e-discovery
```
(Copy `arm_D/selection_D.json` and `moments_D.json` into `engine/ep/arm_D/` first for the reuse variant; omit that and add a `"stage":"select"` request first, 786 s, for a fresh vote.) `n = 10` makes the early-stop never trigger so all 30 candidates are evaluated. Output: `.../engine/plan.json` including `near_misses` once step 1 code exists. Ollama needs `gpt-oss:20b` and `qwen3.5:9b`; `num_ctx` is set per request by the engine.

Step 2 (GPU, about 80 s per clip, VERIFIED from diag render 1,615 s for 20): render the capped near-misses and verify them through the app worker on the isolated data dir (`CLIPOPS_DATA_DIR=C:/dev/clipping-biz/app/data-e2e-discovery CLIPOPS_PORT=8790`), reusing the existing Playwright proof pattern in `app/e2e/production-flow.cjs`. Expected cost: about 80 min plus about 8 min for 6 near-misses; $0.

Success criteria (declared in advance): accepted set unchanged when non-empty; flagged near-misses reach Review with flags and are never approved; `fix_required` not rendered; mandatory checks still block; no frozen hash changes (`python scripts/serhant_run.py freeze-check --name freeze_after_discovery.json` writes into `runs/v33/serhant/`, so instead compare the hash list by `sha256sum` outside `runs/`).

## 10. Other defects found

1. `serhant_run.py` L372: `not_evaluated.reason` is always "stopped: enough distinct usable clips were found", wrong when the stop was `max_eval` (VERIFIED, 10 candidates, 0 usable).
2. The app labels engine bounds as "campaign minimum" (`build_cut` strings) while the campaign duration is `unknown`.
3. Truncated planner calls (`OutputTruncated`) are recorded as rejections (cands 5 and 18) and `story_attempts=1` in the app path; docs/28 section 8 shows the failures did not reproduce under identical settings.
4. `app/engine_adapter/produce.py::run_stage` discards near-miss data: only the `rejected` reason string (240 chars) survives in the DB; `plan.json` is the only record.
5. `BRIEF_BASE` omits the frozen brief's "No length is stated ... as long as its story needs" line; the cached selection is therefore not reused for the app's brief (hash differs), and each run pays 13 min of non-deterministic selection.
6. Pool has no overlap suppression (cands 6/7 identical cut); selection order agreement 0.158 (voting is unstable).
7. Stale integration-test row: `run_0f401c2dd6` shows `completed` with a clip that was injected by the test harness, not discovered (the note is in `result_json`); a reader of the DB alone could mistake it for a discovered clip. Also `app/e2e/production-proof.log` ends in FAIL lines from the 0-clip outcome; the second proof json (`production-proof-run2.json`) is the re-fed run.
8. docs/27 section 5 and the near-miss paths still mention `engine_v32`-era timestamp drift (clips ending mid-sentence, D03/D07, docs/28 "Endpoint drift"); the app's post-render `boundary.speech_clipped` is only advisory and `export check` (re-transcription of the exported ending) is not part of the app's verify, so a near-miss with a drifted end could pass the app's checks (INFERRED from `checks.py`; not tested).

## 11. Open unknowns

- UNKNOWN whether the owner would rate the app-run's 16 flagged cuts as good as P01-P08; only P01, P03, P07/S2, S1 overlap with rated material (the owner reviewed v35, not these exact cuts). The reviewer's objections here are `support: unverified`; I did not read each cut against the transcript for this run (docs/28 did for the original run).
- UNKNOWN whether the campaign states a duration (the Google Doc was never read by the system; owner transcription only; docs/28 section 0).
- UNKNOWN effect of richer planner `notes` or the pool extension on yield (not measured).
- UNKNOWN whether the original 20 would reproduce exactly (non-determinism observed).
- The owner brief sections 30-32 and 39 were not available to me; only the sentence quoted in the task.
