---
name: clip-editorial
description: For one candidate moment in a podcast, choose the payoff line, the earliest line a cold viewer needs, a grounded on-screen headline and emphasis words. Production pack; separate from the frozen benchmark pack clip-selection 0.2.0.
license: MIT
metadata:
  version: "0.1.0"
---

# clip-editorial

Used by `clipcore.editorial_pass`. The model only *proposes* (sentence numbers, a headline, emphasis words, a 1-10
editorial score); `clipcore.editorial` plans the cut and every proposal is checked against the transcript before use:
indices must be inside the window and in order, headline numbers/names must be stated in the lines, a reason that ties
a name to a number must match a source sentence. A failed check is sent back once; a second failure drops the
candidate.

Rules come from measuring the brand's four reference edits (`runs/reference-edits/higgsfield-20vc/analysis.json`,
summarised in `config/editorial/rules.json`) and from adapted public craft notes (attributed in `prompt.md`).
The editorial score is a judgement of standalone interest for a cold viewer, **not a prediction of views**.
