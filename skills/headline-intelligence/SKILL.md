---
name: headline-intelligence
description: Write three distinct, truthful on-screen headline options for one short clip from its transcript, with approach, evidence lines, readability and an optional recommendation. Local models only. Project-local; used by app/backend/headlines.py.
license: MIT
metadata:
  version: "0.1.0"
---

# headline-intelligence

**Why it exists.** Owner feedback on 2026-12-14: the single headline per clip was "okay, but doesn't really pull you in" and
"make a better headline" was refused. `clip-editorial` (0.1.0) proposes one grounded headline per candidate moment during
selection; it is not built for on-demand, repeated, multi-option generation during review. This skill covers that job.

**Skill audit (no external skill installed).** Existing project skills reviewed: `clip-selection` (frozen benchmark pack,
unchanged), `clip-boundaries`, `clip-story`, `clip-editorial` (reused: its grounding rules and `clipcore.editorial.ground`
are called directly). Third-party headline or copywriting skills were not installed: they are unreviewed, and none knows
this project's grounding and layout limits.

## Method

1. Find the clip's **payoff line** (what a viewer stays for) and say it in one sentence.
2. Write five candidates with **different approaches** (curiosity, specific_result, story, contrarian, conflict,
   transformation, practical), each citing the transcript lines that state every fact it relies on.
3. The app, not the model, decides: deterministic checks reject any option that
   exceeds 8 words / 56 characters or 3 wrapped lines at 22 characters per line; uses clickbait or false urgency
   ("you won't believe", "watch until the end"); uses an absolute (best, never, everyone) the clip never says; invents a
   quotation; names a number or person the clip does not state; cites no line inside the clip; or repeats the current
   headline or another option (word overlap ≥ 0.6).
4. Three survivors are kept, one per approach where possible. At most one is marked as the model's pick.
   The pick is advice, **not a prediction of views or performance**.

## States

`proposed` → `selected` (owner chose it; nothing rendered) → `rendered` (a new immutable version carries it) → `approved`
(that exact version was approved). Choosing never renders by itself and never approves.

## Limits (be honest with the owner)

- Quality is a judgement, not a measurement. `app/eval/headline-eval-v1.json` is a qualitative sample (8 authorised
  Serhant clips, two local models) for the owner to read, not a score.
- A grounded headline can still be bland. The owner can regenerate with a direction or type their own.
- Face-safe placement is a property of the render preset, not of this skill; a longer headline can wrap to three lines
  and is flagged for it.
- No paid or external model is used. If the local model is unreachable the result says so and **no headline is invented**.

## Files

- `prompt.md`: the system prompt (kept equal to `backend/headlines.py:SYSTEM` by a test).
- `CHANGELOG.md`.
