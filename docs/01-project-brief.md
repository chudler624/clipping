# 01 — Project Brief (working summary)

> Status: **planning phase — no implementation authorized.**
> Source: the owner's full project brief and master execution directive (2026-12-11). This is a condensed working
> summary for future sessions; it does not reproduce the brief. Where planning changed an assumption from the brief,
> the change is marked **[revised]** and justified in the referenced document.

## Mission

Find out, as cheaply as possible, whether a mostly automated pipeline can turn **authorized** long-form video into
short-form clips that earn **realized** money. Paid clipping campaigns (e.g. Whop Content Rewards) are the first
monetization channel to test. Run the pipeline at scale only if the evidence justifies it.

## Two objectives (owner, Revision 2)

- **A, commercial:** can paid clipping produce meaningful supplemental income at acceptable realized profit per
  active hour?
- **B, technical:** can a largely autonomous, local-first AI pipeline identify, evaluate and produce engaging clips
  without the owner's creative expertise?

They are evaluated separately: a failed A does not discard B. Reusable components stay decoupled from Content
Rewards.

## Success metric

**Primary:** net *realized* profit per active human hour. "Realized" means cash actually received, net of all
incremental costs. Pending or approved-but-unpaid earnings do not count until they settle.

**Secondary:** profit per clip / campaign / niche / account · qualified views per clip · approval and rejection
rate · production cost per clip · human minutes per clip · machine minutes per clip · revenue relative to production
resources.

## Milestones (validation targets, not forecasts)

$500/month net → $1,000 → $2,500 → $5,000+. Each step is gated on measured results ([10](10-financial-model.md)).

## Owner's role

Business oversight, campaign approval, quality assurance, exception review, publish approval, strategy. Target:
30–60 active minutes/day once the operation is stable.

The owner has strong software and automation skills (C#/.NET, Python, JS, n8n, Playwright, Claude Code, MCP,
Ollama). The owner has **limited social-media creative judgment**. The system has to supply that judgment through research,
explicit rubrics, structured evaluation and, above all, its own performance data. It must not depend on the owner
to spot good moments.

## Constraints

| Constraint | Value | Note |
|---|---|---|
| PoC development effort | 8–16 h | [revised] Planned at ~15–16 h of build time (≤ 4 h spike + ~12 h incl. validation tooling); ~8 h if the spike fails. See [11](11-mvp-implementation-plan.md) |
| PoC incremental spend | ≤ $50 | Planned ≈ $41–57 incl. OpusClip Starter; stays ≤ $50 if OpusClip is cancelled after month 1 ([10](10-financial-model.md)) |
| AI usage | Local-first **where quality is not sacrificed** | [revised] Clip *selection* is routed by measured quality, not by a local-first rule; see [04](04-skills-and-models.md) |
| Footage | Authorized sources only | Public availability is not permission; see [08](08-compliance-and-security.md) |
| Publishing | Official or explicitly permitted methods; human approval before every publish/submission during validation | No evasion of rate limits, CAPTCHAs or platform enforcement |
| Hardware | One Windows laptop (verified specs in [04](04-skills-and-models.md#hardware-verified)) | Unattended-operation constraints in [08](08-compliance-and-security.md) |

## Questions the proof of concept must answer

1. Can the system independently find moments people actually want to watch?
2. Can it turn those moments into professional videos with minimal human involvement?
3. **[added]** Do clips posted from *our* accounts reach paying view thresholds, and does money actually arrive?
   No amount of engineering answers this one; only a market test does. See [02](02-market-research.md) and
   [09](09-benchmarking-strategy.md).

## Explicitly not in the PoC

A dashboard, automated campaign discovery, automated publishing, multi-agent frameworks, custom ML models, SaaS
architecture or heavy infrastructure.

## Planning-phase boundaries (in force until the owner approves implementation)

Allowed: research, reading public docs and third-party source code, read-only environment inspection, and writing
planning documents.

Not allowed: application implementation, installing dependencies, skills or repos, running unreviewed third-party
scripts, purchases or subscriptions, paid API calls, Higgsfield credits, connecting accounts, publishing, campaign
submissions, remote repos or pushes, global Claude config changes, destructive operations.

Superpowers skills `executing-plans`, `subagent-driven-development`, `using-git-worktrees` and
`finishing-a-development-branch` must not be invoked in this phase.

## Where everything lives

See [CLAUDE.md](../CLAUDE.md) for the document map and session-resume instructions.
