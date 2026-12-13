---
name: clip-boundaries
description: Given a handful of candidate cuts (opening line, ending line, duration) of the same podcast moment, choose the one whose ending leaves a cold viewer with a finished thought, or say none is good enough. Production pack for engine v3; separate from clip-editorial 0.1.0 and the frozen benchmark pack.
license: MIT
metadata:
  version: "0.1.0"
---

# clip-boundaries

Used by `clipcore.boundary_pass`. `clipcore.boundaries` first enumerates the *valid* cuts (endings at a resolved idea,
inside the campaign's duration range, with opening penalties); the model may only choose among them or reject all of
them. It cannot invent a boundary, and its choice is recorded next to the rule-based ranking so a disagreement is
visible in review. The model judges meaning (is the central idea finished? is what follows a new topic, a follow-up, a
new interview question?); it never predicts views.

Human evidence behind the rules (docs/24): the owner rejected otherwise excellent clips for ending mid-thought, in the
middle of a different discussion, or on an awkward spot; he found most clips could be shorter; he approved a longer
emotional story and a clip whose payoff arrived at ~14 s. Preferences are not hard rules: a 45 s story that needs 45 s
stays 45 s.
