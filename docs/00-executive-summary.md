# 00 — Executive Summary

> Planning package completed 2026-12-11 (Opus 5.5). **Revision 2 (same day): owner decisions D1–D13 resolved;
> project relocated to `C:\dev\clipping-biz` (commit `2a8bd42`).** Implementation proceeds in a Sonnet session per
> [11](11-mvp-implementation-plan.md). Where the sections below conflict with this block, this block wins.

## Revision 2: what changed

- **Two objectives, two verdicts:**
  - *A, commercial:* E3 → G2a/G2b.
  - *B, technical:* E1/E2 → G1-T.
  - A failed clipping test doesn't discard the technology. A combined-outcome table decides retain / repurpose /
    abandon, and any new business needs approval ([09](09-benchmarking-strategy.md)).
- **Local-model benchmark is now required in the PoC:**
  - Arms: random · OpusClip · gpt-oss basic · gpt-oss + skill pack · Sonnet + skill pack · proven moments.
  - All arms pick from one shared pool and are rendered identically.
  - Blind ratings by the owner plus ≥ 1 non-owner rater.
  - The formal bar (CI > 50%) is unchanged and applies to gpt-oss + skills vs random.
  - qwen3.5:9b and gpt-oss are also tested as blind evaluators.
- **Selection, framing, editing, compliance and distribution are measured apart** (E1 / E2b / E2a / checks / E3).
- **Architecture:** generic `clipcore/` (stdlib only) separated from Content Rewards–specific `ops/`; one
  `clip-selection` skill pack (7 gates, 12-dimension rubric).
- **Operations:**
  - 2 edits/day.
  - Owner operating-time targets: 60–75 → 45–60 → 30–45 → 15–30 min/day. The last step needs cutting to the best
    1–2 platforms after G2a.
  - Small measured automation (publication packages, batch runs, reports) is allowed during validation (ADR-020).
- **Budget:** planned ≈ $26–30 (OpusClip $15 monthly + $10 prepaid Anthropic credits with auto-reload off + an
  app-level budget guard); hard cap $50 ([10](10-financial-model.md) §1).
- **Track B:** preparation only (offer, pricing, templates, time estimates); no outreach without approval.

**Superseded below:**
- The 90 min/day figures (§§2, 13).
- "Local benchmark deferred to Phase 3" (§§7, 12, 15).
- The Revision 1 PoC scope and effort (§§12, 13); see [11](11-mvp-implementation-plan.md).
- The decision list (§20); see [13](13-risks-and-open-questions.md) §1.

## The answer in five lines

1. **Paid clipping is a poor income strategy for a new entrant but a cheap, fast experiment.** Advertised rates
   average $1.35 per 1,000 views, but brands actually pay about **$0.65 per 1,000 tracked views**. The median
   clipper earns about **$24 per campaign**. New accounts' typical posts (≈ 500–1,400 views) sit **below** the usual
   ≈ 2,000-view payout minimum. All three platforms now suppress repost-style accounts.
2. **The binding constraint is distribution (paid views per post), not production.** Software can't buy views, so
   the first thing to buy is evidence.
3. **Recommended:** start a market test **within ~3 days** using a commercial tool (OpusClip Starter, $15) and manual
   posting. Run a small (~16 h) PoC in parallel to see whether our own pipeline beats random picks. Decide with
   cohort-based gates at day 14 / 28 / ~45. In parallel, test whether someone will pay a retainer.
4. **Total incremental spend ≈ $26–30 planned, hard cap $50** (Revision 2). Owner operating time targets 60–75 → 15–30 min/day (D11)
   during validation. Expected realized cash in the first 45 days: **≈ $0–200**. The test buys information, not
   income.
5. **Is it worth pursuing? As a 45-day, ≤ $50 experiment: yes. As the income plan as briefed: not on current
   evidence.** At a realistic time budget, only the optimistic scenario clears your $25/h reservation rate.
   Retainer/agency work on the same pipeline looks 2–5× better per hour and deserves equal attention.

## 1. Independent assessment of the business opportunity ([02](02-market-research.md))
- The market is real but concentrated. Content Rewards hosts ≈ 83% of tracked campaigns and reports $18M+ paid
  out to 600k+ posters, which is about $30 per poster lifetime.
- Podcast campaigns draw ≈ 50–615 clippers and their budgets drain in days.
- Payouts arrive ≈ 12–17 days after submission.
- Rejection grounds include a missing `#ad` disclosure, reused edits and post edits.
- **Platform originality crackdowns** (YouTube Oct 2026, Instagram Apr 2026, TikTok) target exactly the
  clip-account pattern.
- **Challenge to the brief:**
  - The brief's ordering (build a sophisticated pipeline, then sell its output) is backwards for this market.
  - Its local-first default saves cents where quality matters most: a Claude selection pass costs **$0.004–0.16 per
    episode**.

## 2. Recommended validation strategy ([09](09-benchmarking-strategy.md), [10](10-financial-model.md))
- **Phase 0 (days 0–2):**
  - Read 10–20 live briefs.
  - Proceed only if the niche shows ≥ 5 fresh open-join campaigns per week; note whether briefs allow posting one
    edit to all three platforms.
  - Create one account per platform with a consistent niche identity (business/tech/entrepreneurship, **no
    finance**).
- **E3 market test (days 2–45):**
  - Ramp to 2–3 edits/day.
  - ≈ 15% positive-control re-cuts of the creator's proven moments, which separates "bad selection" from "no
    distribution".
  - Rotate editorial transformation features.
  - Log every post in a three-CSV tracker.
- **Gates:**
  - Day 14: early warning.
  - G2a (day 28): on the day-1–14 cohort.
  - G2b (day ~45): realized $/hour against your bands.
  - Above $15/h, each automation item is approved by a **3-month payback rule**.
- **Track B:** 20 podcast pitches plus 5 Presto clients asked. A signed pilot ≥ $250/month justifies the
  pipeline on its own.

## 3. Recommended architecture ([05](05-system-architecture.md), [14](14-architecture-decisions.md))
- Commercial tool now. Clipsmith via a ≤ 4 h spike, then a pinned local fork with thin patches.
- Pipeline stages: FFmpeg + libass rendering; faster-whisper large-v3-turbo fp16 transcription; Sonnet judge;
  deterministic QA; owner review in Clipsmith's local review page.
- Data in tracker CSVs, with a stdlib-only `ops/` package for the A/B page, baseline and gate report.
- No dashboard, no agent framework, no vector DB, no publishing APIs during validation.
- The full SQLite ledger, worker, publishing automation and learning loop are designed but **gated** (Phases 3–4).

## 4. Strongest verified repositories ([03](03-repository-evaluation.md))
| Repo | Verdict | Basis |
|---|---|---|
| **Mocdew/ai-clipper (Clipsmith)**, MIT | **Primary engine, via spike** | Source-inspected: judge pipeline (rubric → pairwise → critic), YuNet speaker tracking, ASS captions, NVENC, QA, campaign config, analytics-export parsing, local review page, 31 test files, light deps. **3 weeks old, one maintainer, never executed by us** |
| hajdu-patrik/clippy | Runner-up | Partly inspected; Ollama-first; license metadata unclear |
| social-media-skills/clipping-agency-skill | Adopt its **content** (hard gates, edge rules) | Read in full |
| Rejected | AlphaNovaClip (committed binaries), SamurAI generator (paid API default), oneclip (third-party account), openshorts/clips-studio (AGPL `ultralytics`), ShortGPT/ClipsAI (stale) | Source/metadata |

All ten of your candidates exist and are MIT. Their verdicts are in doc 03. None was executed.

## 5. Recommended existing skills
- **Superpowers** (installed) for the dev workflow.
- Clipsmith's bundled `ai-clipping` skill: read it, don't install it as a plugin.
- `clipping-agency-skill` rubric text (adapted with attribution).
- `reverse-niche-skill` method (Phase 4, on the official API).
- `remotion-dev/skills` only if Remotion is ever adopted.
- **No new installs recommended now.**

## 6. Proposed custom skills ([04](04-skills-and-models.md#custom-skill-packs))
Four portable skill packs (Agent Skills format plus schema, rubric, examples, evals, model config):
`clip-selection`, `campaign-brief`, `clip-packaging`, `performance-review`. In the PoC their text is injected
through Clipsmith's campaign brief. Packaging them as portable packs is deferred to Phase 3.

## 7. Local Ollama model allocation ([04](04-skills-and-models.md))
| Model | Role (hypothesis; benchmark in Phase 3) |
|---|---|
| qwen3.5:9b (only vision model; fits VRAM) | Yes/no gates, rubric scoring, advisory frame QA, bulk caption variants |
| gpt-oss:20b (partial offload) | Offline/fallback judge; optional overnight arm in the PoC A/B |
| qwen3-coder:30b | Coding help only; not a creative judge |
| qwen2.5-coder:7b | Likely retire (32K context, superseded) |

**Required:** set `num_ctx` on every call (the default here is 4096, and longer prompts are truncated silently);
run one model at a time; use `keep_alive: 0` before GPU transcription and rendering.

## 8. Premium model allocation
- **Sonnet 5.5** ($2 / $10 per million tokens, verified): selection judge, critic, hook text, brief extraction, and
  implementation work in Claude Code.
- **Opus 5.5** ($4 / $20): architecture, strategy, adversarial reviews, and the reference judge in the Phase 3
  benchmark.
- **Haiku 5.5** ($0.10 / $0.50): cheap fallback for scoring and extraction.
- Pipeline calls use an **API key with a $25 cap**, not the subscription (its terms target "ordinary, individual
  usage").

## 9. Content intelligence strategy ([06](06-content-intelligence.md))
- The evidence: content features weakly predict views, and prompted LLMs are near chance at picking winners, but
  strong at comprehension.
- So: **LLMs gate and explain; our own outcomes rank.**
- Pipeline: candidates → hard gates → sampled rubric → pairwise both orders → cold-viewer critic → diverse portfolio
  → human review.
- No persona agents and no debate (the evidence shows no gain).
- Narrow, compliant research: the creator's proven moments plus our own results. Competitor outlier scoring (RWLZ
  formula) waits for YouTube Derived-Metrics approval.
- The learning loop (Bayesian hierarchical model, 20% exploration) starts at n ≥ 150, with explicit "what not to
  conclude" guardrails.

## 10. Automated video production strategy ([07](07-video-production.md))
- AI decides *what*; deterministic code decides *how*.
- Scene and face tracklets → smoothed speaker crop / split / blur-fit layouts.
- ASS word captions with OFL fonts; −14 LUFS; x264 CRF 18.
- Five rule-chosen templates (default `clean_podcast`).
- Originality comes from **editorial transformation** (context card, setup→payoff, series framing, per-platform
  variants), not effects.
- Deterministic QA checklist with thresholds; vision QA is advisory only.

## 11. Compliance and authorization strategy ([08](08-compliance-and-security.md))
- Footage only from joined campaigns, with a brief snapshot and hash.
- Every paid clip carries on-screen `#ad · paid promotion` plus a caption starting with `#ad`. Platform toggles are
  used where compatible: TikTok restricts financial-services branded content (verified).
- No duplicates within a platform or across campaigns. Cross-posting only where a brief allows.
- Human approval before every post and submission; manual posting during validation.
- No scraping; stop on rate-limit errors.
- Secrets in Windows Credential Manager; spend caps.

## 12. Proof-of-concept scope ([11](11-mvp-implementation-plan.md))
- Clipsmith spike with pass criteria (its tests, GPU transcription, end-to-end render).
- Sonnet config plus a campaign template carrying our gates.
- Disclosure overlay patch (TDD).
- Blind A/B page and scorer (TDD).
- Random baseline (TDD).
- E1/E2 rating, then G1.
- Validation tooling: tracker loader, gate metrics, weekly report (TDD).
- **Must bar:** pipeline vs random win share with 95% CI > 50% over ≥ 30 decided pairs; QA ≥ 90%; "would post
  as-is" ≥ 70%.

## 13. Estimated development effort
~15–16 h of build (≤ 4 h spike + ~6 h PoC code + ~1 h G1 + ~4 h validation tooling), ~8 h if the spike fails.
Owner time ≈ 70–80 h over 45 days, including daily operations (≈ 35–40 h if the day-14 early stop fires).
Phase 3 automation if approved: 25–40 h.

## 14. Estimated operating costs
- **Validation:** ≈ $41–57 total.
- **Ongoing lean:** ≈ $6–38/month plus the 10% marketplace fee.
- **With Phase 3 automation:** ≈ $12–94/month.
- Electricity is negligible; hardware is sunk.

## 15. Benchmarking methodology ([09](09-benchmarking-strategy.md))
- **E1:** blind A/B, pipeline vs random gated candidates (Must) and vs OpusClip (switch decision), with
  target-audience raters, Wilson CIs, a rater-consistency check and a hook-truthfulness check.
- **E2:** production checks.
- **E3:** live cohorts with a positive control and diagnostics (% non-followers, Shorts-feed share, viewed-vs-swiped).
- The full local-vs-Claude benchmark (T1–T7) is deferred to Phase 3, because it doesn't affect the go/no-go decision.

## 16. Financial scenarios ([10](10-financial-model.md); steady state, realistic 90 min/day)
| Scenario | Net/month | Net $/hour |
|---|---|---|
| Pessimistic (≈ typical clipper) | −$12 | −$0.3 |
| Conservative | $180 | $4 (Stop band) |
| Moderate | $673 | $15 |
| Optimistic | $2,892 | $64 |
| Moderate, stressed (approval 50%, budgets half-drained) | $186 | $4 |
| Moderate, no cross-posting allowed | $191 | $6 |

Break-even for $500/month net ≈ 471k paid views/month, ≈ 2,600 paid views per post at 180 posts/month.

## 17. Key risks and unresolved uncertainties ([13](13-risks-and-open-questions.md))
- New-account distribution below payout minimums.
- Originality suppression of clip accounts. Whether *authorized* clips are exempt is UNKNOWN.
- Budget depletion and competition.
- Payout and clawback reliability.
- Single-marketplace dependence.
- LLM ranking ≈ random.
- Clipsmith immaturity.
- CTranslate2 on Blackwell/Windows.
- Owner time.
- Cross-posting rules in briefs.
- Over-reading small samples.

## 18. Go / no-go criteria (summary)
| Checkpoint | Rule |
|---|---|
| G1 (PoC) | Switch production to the pipeline only if it beats random (CI > 50%) and passes the E2 bars |
| Day 14 | Stop or change niche if < 10% of posts exceed 500 views on every platform **and** the positive control also stalls |
| G2a (day 28) | GO / INVESTIGATE / NO-GO on approved $ (≥ $120 for the 2-week cohort), clearing rate (≥ 30%), approval (≥ 75%), approved $/hour (≥ $10), account health, settlement ≤ 17 days |
| G2b (day ~45) | Realized net $/hour: < $5 stop; $5–15 investigate; ≥ $15 continue, with payback-approved automation; ≥ $25 consider a second niche; > $40 scaling review |

## 19. Phased roadmap ([12](12-roadmap.md))
0. Setup.
1. PoC.
2. Validation (parallel with 1).
3. MVP automation (gated, payback rule).
4. Learning loop and content intelligence (n ≥ 150).
5. Scaling / diversification, including retainer client delivery.

## 20. Decisions requiring your approval ([13](13-risks-and-open-questions.md) §1)
- **D1** Strategy: market test now, PoC in parallel, cohort gates.
- **D2** Track B with targets.
- **D3** Clipsmith ≤ 4 h spike.
- **D4** Spend: OpusClip $15 + API cap $25.
- **D5** Installs for the spike.
- **D6** Move the project out of OneDrive and make the first commit.
- **D7** Niche, accounts and identity, after the brief survey.
- **D8** YouTube API key: deferred.
- **D9** Disclosure standard.
- **D10** Manual posting.
- **D11** Validation intensity (~90 min/day for up to 45 days, with an early stop).
- **D12** Optional paid clipper critique ($50–150).
- **D13** Facts only you know: country, existing accounts, name vs brand.

---

## Fastest and least expensive path to validating the business
Approve D1, D4, D6, D7 and D10.
- Spend ~2 hours on the brief survey and account setup.
- Post OpusClip-produced, disclosed clips from day 2–3.
- Log everything in the tracker.
- Look at the day-14 early warning.

This answers the decisive question for ≈ $15–40 and about two weeks of evenings before any custom code matters.

## How the adversarial review changed the plan
An independent Opus review (six personas) rated the first draft "ready with fixes". Changes adopted:
- The market test no longer waits for the PoC.
- Gates moved from day 21 to cohort-based checks, with a positive-control arm and per-post diagnostics.
- Cross-posting rules reconciled.
- Originality handled through editorial transformation features.
- Time budget raised from 45–60 to ~90 min/day (which moves the conservative case into the Stop band).
- A/B bar changed to win share with a CI and non-owner raters.
- The creator-Shorts backtest dropped, because no compliant transcript source exists.
- The Clipsmith approval reduced to a spike.
- The gate/payback contradiction fixed.
- Track B given targets.
- Pitch samples changed to ask-first.

No review finding was rejected outright. Two were partly adopted:
- Exploration slots were deferred, as the review proposed, and the positive control was added to compensate.
- The local-model comparison was kept as an optional zero-code overnight arm instead of dropping it entirely,
  because you asked for local benchmarking.

## Skill utilization report

| Skill | How used | Contribution |
|---|---|---|
| **brainstorming** | **Invoked** (Skill tool) | Framed intent, assumptions and the "distribution is the constraint" reading; the approaches comparison in doc 05; the **builder check** (`builder-check-prompt.md` dispatched to a fresh subagent; 8 questions answered in doc 05 §12) |
| **dispatching-parallel-agents** | **Invoked** | Six independent research workstreams (A, B on Opus; C–F on Sonnet), plus two parallel review agents and three fact-check agents |
| **writing-plans** | **Invoked** | Produced doc 11: header, global constraints, review focus, TDD tasks with interfaces; self-review fixed 3 gaps (undefined types, missing cost loader, missing review step) |
| **verification-before-completion** | **Invoked** at the end of planning | Ran link, consistency and claim checks before declaring completion (see the final message) |
| **requesting-code-review** | **Read directly** (SKILL.md + `code-reviewer.md`) and **adapted** for documents | Stage D adversarial review: severity calibration, "declined to judge", and verdict format applied to architecture instead of a git diff |
| **test-driven-development** | **Read directly** (implementation skill; not invoked during planning) | Plan tasks are test-first with named failing tests, exact thresholds and full-suite runs; config and spike are marked as the skill's allowed exceptions |
| executing-plans, subagent-driven-development, using-git-worktrees, finishing-a-development-branch | **Intentionally not used** | Execution-only; prohibited in the planning phase |
| systematic-debugging | Not used | Nothing to debug |

**Limitations and deviations:**
- *Brainstorming's approval gate:* the skill wants the owner to pick an approach and approve the design before
  `writing-plans`. Your directive scheduled planning before approval, so approach, design and plan are consolidated
  into one approval.
- *Brainstorming's commit step:* the skill would commit the design doc. I didn't commit, because commits wait for
  your request; it's decision D6.
- *Brainstorming's questions:* compressed to "ask only when necessary", per your directive. No questions were
  needed mid-way; all owner questions are in D1–D13.
- *Plan location:* `writing-plans` defaults to `docs/superpowers/plans/`. Your numbered structure took precedence.
- *Plan header:* it names the execution skills as required; doc 11 notes that execution is not yet authorized.
- *Review template:* `requesting-code-review` assumes git SHAs, so it was adapted to a document review.
- *Skill names:* skill text uses `superpowers:` names; plain names were used, as the harness requires.
