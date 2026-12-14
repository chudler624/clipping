---
name: clip-story
description: Story-first (ending-first) editorial planning for a podcast moment, plus an independent cold-viewer review of the finished cut. Engine v3.1 production pack; separate from clip-editorial 0.1.0, clip-boundaries 0.1.0 and the frozen benchmark packs.
license: MIT
metadata:
  version: "0.2.0"
---

# clip-story

Two prompts, two different jobs, deliberately run by two different models:

- `prompt.md` (the **planner**, default gpt-oss:20b): reads a stretch of the interview and states the central story,
  **where it concludes first**, then the earliest line a cold viewer needs, the minimum context, and a headline that
  promises only what the cut delivers. It is never told the campaign's minimum duration, so it has no reason to run on.
- `reviewer.md` (the **independent reviewer**, default qwen3.5:9b): sees only the finished cut's transcript and the
  headline, never the planner's plan, and answers four cold-viewer questions. Its objections are vetoes.

`clipcore.story_plan` turns the planner's answer into a cut by rules (snap the conclusion to the nearest natural boundary,
never extend to reach a duration), applies the campaign duration range, and combines the verdicts: a story is accepted
only if the rules and the independent reviewer both find no contradiction. The planner's own claim that a story is complete
does not outvote contrary evidence.

Why (docs/25): V3's planner anchored on the payoff and extended forward to reach the 30 s minimum, so four of five clips
spent 60-90 % of their length after the payoff, and the model that wrote the headline never saw the cut.
