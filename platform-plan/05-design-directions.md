# 05 · Visual design directions and design tooling

Three browser-viewable prototypes, each rendering the **Review Studio** and two more screens with real Serhant data:

| Direction | File | Screens |
|---|---|---|
| A · Cutting Room | `platform-plan/prototypes/a-cutting-room.html` | Today · Campaigns · Review |
| B · Dispatch | `platform-plan/prototypes/b-dispatch.html` | Operations · Campaigns · Review |
| C · Contact Sheet | `platform-plan/prototypes/c-contact-sheet.html` | Desk · Briefs · Loupe (Review) |

**Real vs illustrative data:**

- **Real, read from the repo:**
  - Clips, durations, headlines, flags and check results (`runs/v35`)
  - P05 transcript (its `.srt`)
  - P05's two real versions (D10 diagnostic → P05 production)
  - Both campaigns' rules (`campaigns/*/manifest`)
  - Money ($0)
- **Illustrative, labelled in the UI:**
  - The owner comments on P05
  - States other than "awaiting review"/"flagged"
  - The running/queued jobs
  - Three of the five campaigns
- **Media:** played from `runs/v35/REVIEW/clips/`. Posters and the filmstrip were extracted locally to `runs/design-proto/` (git-ignored). Nothing was uploaded.

**Shared principle (all three):**

- **Human decisions are drawn solid; AI output is drawn hollow.**
  - Human: filled, inked, stamped.
  - AI: outlined, dashed, pencil.
- **Authorization is never a colour-only cue.** The approve button always names the version, and the approval stamp says what it does not do: it does not publish.

Fonts are Windows system faces only (Bahnschrift, Segoe UI Variable, Sitka, Segoe Print). No web fonts and no network.

## Direction A: Cutting Room (professional creative studio)

- **Rationale:**
  - The owner's main job is watching and directing edits, so borrow the grammar of a grading suite.
  - The picture is the brightest thing on screen; panels are docked; a timeline carries comments.
- **Visual identity:**
  - Graphite neutrals: `#1C2024` bg, `#23282D` panels, `#363D44` lines, `#E4E7EA` text.
  - One **amber tally** `#E9A23B`, used only for the playhead and "live" states (the running job, the current comment time).
  - Status colours: green approve, amber flag, red fail.
  - AI is a pale steel-blue dashed outline.
- **Typography:** Bahnschrift (DIN-like, variable width) for UI, timecode and labels, with tabular figures. Segoe UI Variable for prose such as comments and transcript.
- **Navigation:**
  - Icon + label rail on the left.
  - Persistent status bar at the bottom showing the GPU job and queue.
  - No separate jobs page.
- **Layout:**
  - Review = queue (232 px) | stage (player as tall as the window allows) | inspector (340 px), with the timeline under the stage.
  - Today = three columns: decisions, production, money.
  - Campaigns = dense table + detail inspector.
- **Density:** high, NLE-like.
- **Review Studio:**
  - Vertical queue with posters and state dots.
  - Filmstrip timeline with comment ranges in solid ink and AI check flags dashed.
  - Version switcher and synced side-by-side compare (real v1 vs v2 of P05 shows the headline-over-face fix).
  - Inspector tabs: Notes (comment → interpreted ops → refusals), Transcript (synced, click to seek), Checks (real), Campaign (rules r2 + unknowns).
  - Keyboard: Space, ←/→ frame, ↑/↓ clip, C, A, R, X, D.
  - Decision block with version-named Approve.
- **Campaign Explorer:**
  - Sortable table: rate/cap, budget-left meter, paid platforms (non-paid struck through), AI fit (hollow), checked date with stale flag.
  - Detail panel splits confirmed requirements / unknowns / AI assessment / your decisions.
- **Production monitoring:** stage tracks (done / current / pending) with real stage names; the status bar always shows the GPU slot.
- **Publishing (not prototyped):** a docked package inspector next to the player, with the per-platform MP4, caption, tags and disclosure, plus a "posted" form with the 30-minute submission timer in the status bar.
- **Responsive:** below 1100 px the inspector drops under the stage. Below about 800 px Review becomes a single column, usable on a tablet for watching and approving.
- **Accessibility:**
  - Measured contrast: main text 13.2:1, amber 7.6:1, AI blue 6.9:1. **The tertiary grey `#7D8791` is 4.1:1 on panels, below AA for small text; lighten it before implementation.**
  - Visible focus ring in amber.
  - Reduced motion stops the pulsing indicators.
  - Every state has a text label as well as a dot.
- **Strengths:**
  - Best for long review sessions and dark-room video judgement.
  - Most "professional tool" feel.
  - Timeline comments are first-class.
- **Tradeoffs:**
  - Dark UI is less comfortable for the business screens (tables, money).
  - Highest density means a steeper first look.
  - The timeline needs real per-clip filmstrips, which are generated at import.

## Direction B: Dispatch (modern operations platform)

- **Rationale:** run the business like a dispatch desk. Every piece of work sits in a column owned either by the AI or by you, and review is keyboard triage like a mail client.
- **Visual identity:**
  - Cool white `#F3F5F8` / `#FFFFFF`, ink `#16202B`.
  - **Deep pine `#0F5A46` reserved for human approvals**.
  - Slate-indigo tinted chips for AI.
  - Amber for exceptions.
- **Typography:** Segoe UI Variable Display/Text, tabular figures, sizes 12–18 px. Restrained; the hierarchy comes from weight and column alignment.
- **Navigation:**
  - Horizontal top tabs with counts.
  - Ctrl K jump box.
  - GPU state at top right.
- **Layout:**
  - Operations = money strip + **pipeline board** (Discovered → Joined → Producing → In review → Approved → Published → Paid; each column says who acts) + jobs table + exceptions.
  - Campaigns = comparison grid (rate, cap, budget, min views, engagement, platform chips) + requirement table with the source of each value.
  - Review = triage list | player | **revision work order**.
- **Density:** high in lists, calm in the player.
- **Review Studio:**
  - The queue shows flags counted per row.
  - The work order numbers each comment and shows its operation chip, or a red refusal.
  - Below it sit the checks and campaign fit.
  - Decision bar: Approve vN / Send revisions / Reject / Later, with "records your decision for this exact file (sha256). It does not publish."
- **Campaign Explorer:** strongest for comparing many campaigns, and the requirement table makes provenance explicit.
- **Production monitoring:** jobs table with segmented stage bars; exceptions list routes to the right screen.
- **Publishing (not prototyped):** a calendar week view with slots per account, packages as rows, a submission deadline column.
- **Responsive:** the triage list collapses to a drawer and the work order moves under the player. Top-bar extras hide below 1150 px.
- **Accessibility:** a text label on every chip. Measured: pine vs white 8.2:1. **The tertiary grey `#77838F` is 3.9:1 on white, below AA for small text; darken it.**
- **Strengths:**
  - Clearest picture of the whole business.
  - Best for many campaigns and later for team roles.
  - The work-order framing makes the AI's interpretation reviewable.
- **Tradeoffs:**
  - The player area is smaller.
  - It feels like operations software more than a creative tool.
  - Light chrome around video is harsher in long sessions.

## Direction C: Contact Sheet (editorial command center)

- **Rationale:** treat clips the way a photo editor treats a shoot, as frames on a light table. Treat the transcript as a manuscript you mark up. The clip's headline is the content, so it is set as type.
- **Visual identity:**
  - Cool light-table grey `#E1E4E2`, white frames.
  - **Crimson grease pencil `#B3122E` = the owner's marks** (circled approvals, struck rejects, margin notes).
  - **Graphite = AI notes**, always italic and in pencil grey.
- **Typography:**
  - Sitka (Windows' optical-size serif) for headlines and the transcript.
  - Segoe UI Variable for controls.
  - Segoe Print only for the owner's hand marks.
  - Lining numerals forced.
- **Navigation:** quiet text nav (Desk · Briefs · Loupe · Archive · Outbox · Ledger).
- **Layout:**
  - Desk = contact sheet of everything ready + a narrow "waiting on you / darkroom / ledger" column.
  - Briefs = each campaign's own words on the left, our reading beside it with `?` for unknowns, then AI reading vs your call.
  - Loupe = filmstrip | framed player | manuscript.
- **Density:** medium. Content first, chrome last.
- **Review Studio:**
  - **Text-based revision.**
  - Strike a line to cut, bracket a sentence to start there, circle a word to correct it, write in the margin.
  - The graphite margin note says what the system will do ("Sentence boundary at 23.47 s, applies as set_start") or why it cannot ("campaign music rules unknown").
  - Proposed headlines appear as graphite alternatives under the title.
- **Campaign Explorer:** best at showing *what the brief actually says* next to the interpretation, which is the brief's provenance requirement made visual.
- **Production monitoring:** "in the darkroom": a quiet list with tick bars. Deliberately low-key.
- **Publishing (not prototyped):** Outbox: one sheet per platform with the frame, caption set as copy, checklist, and post URL field.
- **Responsive:** the contact sheet reflows naturally. The Loupe stacks the manuscript under the player below 1200 px.
- **Accessibility:** measured crimson on white 6.9:1, graphite 5.5:1. **Meta grey on the light table is 3.1:1, below AA; darken it.** Strike-through also changes text colour. Hand-lettered marks are supplementary, and the same text appears in plain UI type.
- **Strengths:**
  - Most distinctive.
  - Transcript markup is the most natural way to express "start at…", "cut this", "fix this name".
  - It matches the engine's sentence-snapped cutting exactly.
- **Tradeoffs:**
  - Weaker for frame-level visual comments ("headline above his head").
  - The light table is less suited to dark-room judgement.
  - A serif-led UI needs care to stay efficient at scale.

## Recommendation

**A as the base, with C's manuscript as the Review transcript mode, and B's pipeline board as the Today view.**

- **A** gives the player the space and focus the owner's main activity needs.
- **C's** markup turns the three most common revision requests (start here, cut this, fix this word) into direct manipulation, not prose to interpret. That reduces interpretation errors, which is the revision system's biggest risk.
- **B's** board answers "where does everything stand" better than any widget grid.

If the owner prefers a light UI, B can carry A's review layout instead; the components are the same. The decision is the owner's (P4).

## Design skills and tools

| Tool | State here | Verdict | Why |
|---|---|---|---|
| `frontend-design` (Anthropic, Apache-2.0) | Installed (user skills) | **Used, keep** | Markdown guidance only; no code or network. Shaped the plan-then-critique pass for these prototypes |
| `brainstorming`, `writing-plans`, `test-driven-development`, `verification-before-completion`, `systematic-debugging`, `subagent-driven-development` (Superpowers) | Installed (project `.claude/skills`, telemetry disabled) | **Use** | Brainstorming used for this phase; the rest for implementation |
| `playwright-cli` + Playwright 1.65.2 + Chromium | Installed | **Used, keep** | All three prototypes rendered and checked: 0 page errors, video `readyState 4` on every player, compare loads both versions, keyboard nav works, 900 px layout |
| `accessibility`, `web-quality-audit` (addyosmani, MIT) | Installed | **Use** in the build phase | WCAG 2.2 checks on real screens |
| shadcn/ui (MIT, CLI 4.24.x) | Not installed | **Use** at implementation (needs approval as a dependency) | Components copied into the repo; Radix accessibility. Pin the version; official registry only. The shadcn MCP is optional; the CLI is enough |
| UI/UX Pro Max (MIT) | Not installed | **Optional** | Large catalogs that overlap `frontend-design`. If wanted, review `search.py` and vendor at a pinned commit; skip its npm CLI |
| 21st.dev Magic MCP | Not installed | **Avoid** | Remote service with account/API key; prompts leave the machine; pricing unclear |
| Figma MCP | Connected (claude.ai connector) | **Optional** | Useful only if the owner wants to review or edit designs in Figma; seat rate limits apply. The product is code-first |
| Playwright MCP | Not installed | **Avoid** | The CLI covers it with less context and no config change |
