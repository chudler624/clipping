# Content operations platform: discovery, architecture and design (2026-12-14)

Planning and design only. No application code was written, the engine was not changed, and nothing was installed, uploaded,
published, joined or paid for. Cost: $0.

Open the design review page: `C:\dev\clipping-biz\platform-plan\index.html`

## Recommendation in one paragraph

Build a **local-first, single-owner workspace** around the existing engine, centred on the **review → revise → approve** loop.

- **Stack:** React + TypeScript for the UI; one Python (FastAPI) process for the API; one Python worker process for jobs; SQLite.
- **Engine boundary:** the engine is called through a **JSON-in / JSON-out adapter** at the per-clip render seam (`render_one`, about 47 s per clip). It is never imported or rewritten.
- **Revisions:** a closed set of validated edit operations, never free-form agent edits.
- **First release (MVP-0):** loads the real v35 Serhant clips as version 1 and ships Review, revisions, version-bound approvals and manual publishing packages.
  - A publishing package includes the **30-minute submission checklist** that Content Rewards requires.
- **MVP-1:** adds brief import and production launch.

**Before any of that, publish the approved v35 clips by hand.** Revenue is $0 and nothing has been posted, and no app feature tests the business.

## Where I disagree with the brief

1. **Publishing comes first, not after the platform.** Phase 0 is the owner posting by hand now.
2. **No marketplace has a campaign API**, so "comprehensive discovery" is replaced by a fast, provenance-tracking importer that says what it cannot see.
3. **Fewer workspaces.** Explorer and Manager merge, Production Studio lives inside a campaign, and jobs are ambient (status bar + drawer). The result is six workspaces, not nine.
4. **Direct social publishing is low value early.**
   - TikTok cannot post publicly from a private app.
   - Instagram, YouTube and Facebook are feasible later.
   - The submission deadline matters more than API posting.
5. **One backend language (Python)**, despite the owner's C# experience. The engine and its validators are Python, and a .NET API would duplicate the domain model across a process boundary.

## Documents

| # | Document | Covers (brief §27 deliverables) |
|---|---|---|
| — | this file | 1 executive summary, 25 decisions (summary) |
| 01 | [01-engine-assessment.md](01-engine-assessment.md) | 2 repo and engine assessment, reuse matrix, revision capability, integration seam |
| 02 | [02-product-and-workflow.md](02-product-and-workflow.md) | 3 PRD, 4 workflow, 5 UX and IA, 20 MVP acceptance criteria |
| 03 | [03-integrations-and-ai.md](03-integrations-and-ai.md) | 6 marketplaces, 7 social platforms, 8 AI strategy |
| 04 | [04-architecture.md](04-architecture.md) | 9 architecture, 10 alternatives, 11 data model, 12 jobs, 13 revision system, 14 security |
| 05 | [05-design-directions.md](05-design-directions.md) | 15 three directions, 16 prototypes, 17 design tools |
| 06 | [06-roadmap-and-delivery.md](06-roadmap-and-delivery.md) | 18 roadmap, 19 backlog, 21 testing, 22 effort, 23 costs, 24 blockers, 25 decisions, model/effort |

## Prototypes (open in a browser; they play the local v35 clips)

| Direction | File | Screens |
|---|---|---|
| A · Cutting Room (creative studio, dark) | [prototypes/a-cutting-room.html](prototypes/a-cutting-room.html) | `#today`, `#campaigns`, `#review` |
| B · Dispatch (operations, light) | [prototypes/b-dispatch.html](prototypes/b-dispatch.html) | `#ops`, `#camps`, `#review` |
| C · Contact Sheet (editorial, light table) | [prototypes/c-contact-sheet.html](prototypes/c-contact-sheet.html) | `#desk`, `#briefs`, `#loupe` |

**Media and data sources:**

- Clips are read from `runs/v35/REVIEW/clips/`.
- Posters and the filmstrip come from `runs/design-proto/`, which was extracted locally and is git-ignored.
- Shared data is in `prototypes/data.js`. Every record is marked real or illustrative.

**Browser verification (Playwright, Chromium):**

- All 9 screens render with no page errors.
- Every player reaches `readyState 4` with the correct duration.
- Compare loads D10 (26.0 s) next to P05 (39.03 s).
- Keyboard navigation and approval work.
- The layout was checked at 900 px.

## Key numbers

- **Per-clip render:** about 47 s (Clipsmith about 28 s).
- **Fresh discovery on an episode:** 1.5–4 h of GPU.
- **Effort:**
  - MVP-0: about 100–150 agent-assisted hours plus 8–12 owner hours.
  - MVP-1: about 30–45 more agent hours.
- **Operating cost:** about $0–13/month (local plus an optional capped API).

## Decisions needed (details in 06 §8)

| ID | Decision |
|---|---|
| P1 | Scope the development freeze |
| P2 | Architecture A |
| P3 | MVP-0 then MVP-1 |
| P4 | Visual direction (hybrid recommended) |
| P5 | Publish v35 by hand now |
| P6 | AI providers and cap |
| P7 | Caption-override and `keywords` fixes |
| P8 | Revision preview policy |
| P9 | App location |
| P10 | Facebook |
| P11 | Social API timing |
| P12 | Dependency list |
